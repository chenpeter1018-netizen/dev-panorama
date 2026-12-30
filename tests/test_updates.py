"""The release feed and downloads are fixtures. No requests to GitHub."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.request import Request
from zipfile import ZipFile

from panorama import updates as u
from panorama.store import Store, Problem

TAG = 'D999.10'


def release(tag=TAG, payload=b'zip', **kw):
    name = f'Thoth-Console-{tag}-windows-x64.zip'
    asset = dict(name=name, state='uploaded', size=len(payload), digest='sha256:'+sha256(payload).hexdigest(),
                 browser_download_url=f'{u.WEB}/download/{tag}/{name}')
    return dict(tag_name=tag, assets=[asset], draft=False, prerelease=True, **kw)


def contents(tag):
    files = {k:b'fixture' for k in u.NEEDED}
    files['desktop-build.txt'] = tag.encode()
    files['distribution.json'] = json.dumps({p:sha256(b).hexdigest() for p,b in files.items()}).encode()
    return files


def archive(tag=TAG, extra=None):
    data = BytesIO()
    with ZipFile(data, 'w') as z:
        for n,b in (contents(tag) | (extra or {})).items():
            z.writestr(f'Thoth-Console-{tag}-windows-x64/'+n, b)
    return data.getvalue()


def mock_fetch(payload):
    def send(url, size, output, progress):
        assert url == release()['assets'][0]['browser_download_url']
        output.write(payload)
        progress(len(payload))
        return len(payload), sha256(payload).hexdigest()
    return send


class UpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.app = self.root / '独立应用'
        for name,data in contents(u.BUILD).items():
            file = self.app / name
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_bytes(data)
        self.service = u.Updates(Store(self.root/'local'), lambda: None)

    def test_preview_order_and_empty_feed(self):
        self.assertEqual(u.latest([])['state'],'empty')
        self.assertEqual(u.latest([release('v0.1.0-preview.2'),dict(release(),draft=True)])['state'],'empty')
        self.assertEqual(u.latest([release('D28.2')],'D28.3')['state'],'current')
        self.assertEqual(u.latest([release('D29'),release('D28.10')],'D29')['state'],'current')
        self.assertEqual(u.latest([release('D28.10'),release('D28.9')],'D28.3')['tag'],'D28.10')
        self.assertEqual(u.latest([dict(release(),assets=[])])['state'],'missing')

    def test_reject_inconsistent_or_unverified_package(self):
        for k,v in [('browser_download_url','https://example.com/file'), ('state','open'),
                    ('size',u.MAX_ZIP+1), ('digest',None), ('digest','sha256:abc')]:
            r=release()
            r['assets'][0][k]=v
            with self.assertRaises(Problem):
                u.latest([r])
        handler=u.GitHubRedirect()
        for url in ['http://release-assets.githubusercontent.com/a','https://github.com.example.org',
                    'https://127.0.0.1/a','https://release-assets.githubusercontent.com:8443/a']:
            with self.assertRaisesRegex(Problem,'UPDATE_SOURCE'):
                handler.redirect_request(Request(u.WEB),None,302,'',{},url)

    def test_unsafe_names_and_tampering(self):
        for n in ['../q','a/../q','b\\q','file:stream','C:/q','a//q','.','name.','CON.txt','d/com1',' b/..']:
            self.assertFalse(u.safe_name(n),n)
        for i,extra in enumerate([{'../x':b'bad'}, {'other':b'extra'}, {'panorama/desktop.py':b'changed'},
                                  {'DESKTOP-BUILD.TXT':b'other'}, {'desktop-build.txt':b'D28'}]):
            with self.assertRaises(Problem):
                u.unpack(BytesIO(archive(extra=extra)),self.root/str(i),TAG)
        self.assertFalse((self.root/'x').exists())

    def test_local_only_and_bad_request(self):
        with patch.object(u,'fetch') as network:
            self.assertEqual(self.service.handle({'action':'status'}), {'state':'idle'})
            with self.assertRaisesRegex(Problem,'BAD_COMMAND'):
                self.service.handle({'action':'check','url':'https://example.com'})
            with self.assertRaisesRegex(Problem,'UPDATE_DESKTOP'):
                self.service.handle({'action':'download','ticket':'a'})
            network.assert_not_called()

    def download(self, data, actual=None):
        with patch.object(u,'check',return_value=u.latest([release(payload=data)])), \
             patch.object(u,'fetch',mock_fetch(data if actual is None else actual)):
            item=self.service.handle({'action':'check'})
            self.service.handle({'action':'download','ticket':item['ticket']})
            for _ in range(200):
                state=self.service.handle({'action':'status'})
                if state['state']!='downloading':return state
                time.sleep(.025)
            self.fail("download did not finish")

    @patch.object(u,'DESKTOP',True)
    def test_verify_cancel_ticket_and_data_unchanged(self):
        before=self.service.store.catalog.read_bytes()
        with patch.object(u,'APP',self.app):
            state=self.download(archive())
            self.assertEqual(state['state'],'ready',state)
            with self.assertRaisesRegex(Problem,'UPDATE_EXPIRED'):
                self.service.handle({'action':'install','ticket':'wrong'})
            self.service.handle({'action':'cancel','ticket':state['ticket']})
            self.assertFalse(list(self.root.glob('.thoth-update-*')))
            self.assertEqual(self.service.store.catalog.read_bytes(),before)

    @patch.object(u,'DESKTOP',True)
    def test_corrupt_download_and_mixed_folder(self):
        with patch.object(u,'APP',self.app):
            self.assertEqual(self.download(archive(),b'bad')['error'],'UPDATE_DIGEST')
            (self.app/'notes.txt').write_text('keep')
            self.assertEqual(self.download(archive())['error'],'UPDATE_FOLDER')
            self.assertEqual((self.app/'notes.txt').read_text(),'keep')
            self.assertFalse(list(self.root.glob('.thoth-update-*')))

    @patch.object(u,'DESKTOP',True)
    def test_changed_staging_rejected_before_exit(self):
        with patch.object(u,'APP',self.app):
            state=self.download(archive())
            stage=Path(self.service.pending[0].name)/'next'
            (stage/'Dev Panorama.exe').write_bytes(b'changed')
            with self.assertRaisesRegex(Problem,'UPDATE_PACKAGE'):
                self.service.handle({'action':'install','ticket':state['ticket']})
            self.service.handle({'action':'cancel','ticket':state['ticket']})

