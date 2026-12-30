"""Custom delivery, model output boundaries, isolated records, usage and reports."""
import json
from pathlib import Path
from unittest.mock import patch
import os

from test_core import Base, A
from test_d14 import request
from test_d16 import query, endpoint
from panorama import advisor, backup, planning, progress, metrics, records, steward
from panorama.store import Store, Problem
from panorama.enable import FolderChoices
from panorama.receipts import receipts
from panorama.revisions import compare


class Workspace(Base):
    def test_delayed_desktop_binding_is_complete(self):
        from panorama.server import Server

        root=self.home.parent/'desktop project'
        root.mkdir()
        with Server(None) as server:
            server.attach_store(self.store)
            self.assertIs(server.storage.store, self.store)
            self.assertIs(server.folders.store, self.store)
            with self.assertRaises(Problem):
                server.attach_store(self.store)
            with patch('panorama.enable.choose_directory',return_value=root):
                choice=server.folders.select()
            draft=planning.proposal(dict(idea='桌面语音助手',id='desktop',name='语音工具',lang='zh'))
            spec=draft['plan']['spec']
            plan=planning.confirmed_plan(dict(spec=spec,expected=draft['expected'],queue=[0]))
            with patch('panorama.enable.desktop_shortcut',return_value='created'):
                result=server.folders.create(choice['token'], spec, plan)
            self.assertEqual(result['project'],'desktop')
            self.assertEqual(self.store.state('desktop')['tasks'][0]['status'],'queued')
            self.assertTrue((root/'AGENTS.md').is_file())

    def test_reference_metadata(self):
        url='https://github.com/example/voice'
        self.assertEqual([i['location'] for i in planning.reference_links([url,url])],[url])
        for entry in ['http://localhost', 'https://127.0.0.1', 'https://test.internal',
                      'https://user@test.example', url+'?token=x', url+'#private', url+'/../a']:
            with self.assertRaises(Problem):
                planning.reference_links([entry])

    def test_custom_tasks(self):
        first = request([], id='voice', customOptions=['  语音唤醒 ', '操作确认'], customLaunch='家庭试用')
        first['queue'] = [i for i,j in enumerate(planning.proposal(first['spec'])['plan']['tasks']) if '语音唤醒' in j['title']]
        planning.confirm(self.store,first)
        spec = dict(first['spec'],customOptions=['语音唤醒','停止指令'])
        out = compare(self.store,'voice',dict(spec=spec,base=1,extra={}))
        self.assertEqual(out['fields'],['customOptions'])
        self.assertEqual([j['task'] for j in out['plan']['tasks'] if 'task' in j],['T-001'])
        self.assertEqual(len(out['suggested']),1)
        for value in [['A','a'], ['x']*13, [''], 'text', ['https://example.org'],['密码：示例口令']]:
            with self.assertRaises(Problem):
                planning.proposal(dict(spec,customOptions=value))

    def test_new_folder_required_before_any_writes(self):
        root=self.home.parent/'new'
        root.mkdir()
        options=FolderChoices(self.store,19000)
        data=dict(id='sample',name='Sample')
        for token in [None,'', str(root)]:
            with self.assertRaises(Problem):
                options.create(token,data)
        with patch('panorama.enable.choose_directory',return_value=root):
            choice=options.select()
        self.assertEqual(list(root.iterdir()),[])
        with patch('panorama.enable.desktop_shortcut',return_value='created'):
            self.assertTrue(options.create(choice['token'],data)['baseline'])
        with self.assertRaises(Problem):
            options.create(choice['token'],dict(id='next',name='Next'))
        self.assertIn('--tokens',(root/'AGENTS.md').read_text('utf8'))
        (root/'main.py').write_text('a = 1\n\nb = 2\n')
        before=self.store.state('sample')['rev']
        facts=progress.handle(self.store,dict(project='sample',action='view',lang='zh'))['facts']
        self.assertIn('main.py',facts['changes']['files']['added']['paths'])
        source=metrics.overview(self.store,'sample')['source']
        self.assertEqual(source['totals']['lines'],3)
        self.assertEqual(source['totals']['nonblank'],2)
        self.assertEqual(self.store.state('sample')['rev'],before)

    def test_usage_is_not_inferred(self):
        self.register(A,'Codex')
        self.apply('turn.record',A,note='one',tokens='123',model='deepseek-v3')
        self.apply('turn.record',A,note='two')
        with self.assertRaises(Problem):
            self.apply('turn.record',A,note='three',tokens='-10')
        out=metrics.overview(self.store,'test')
        self.assertEqual(out['active'],1)
        groups={r['model']:r for r in out['usage']}
        self.assertEqual(groups['deepseek-v3']['tokens'],123)
        self.assertEqual(groups['deepseek-v3']['platform'],'Codex')
        self.assertEqual(groups['']['reported'],0)
        self.assertTrue(any(w.get('summary') and w['summary'].get('model')=='deepseek-v3'
                            for w in receipts(self.store,'test')['turns']))

    def test_status_is_read_only_and_report_has_no_raw_notes(self):
        self.apply('task.queue',title='Internal test')
        data=dict(project='test',lang='en')
        before=self.state()
        view=progress.handle(self.store,dict(data,action='view'))
        self.assertNotIn('Internal test',view['html'])
        ask=dict(data,question='Where are we?',action='prompt')
        preview=progress.handle(self.store,ask)
        with endpoint(raw=b'{"choices":[{"message":{"content":"queued"}}]}') as (port,calls):
            reply=progress.handle(self.store,dict(ask,action='model',port=port,model='demo',reviewed=preview['reviewed']))
            self.assertEqual(reply['answer'],'queued')
            self.assertEqual(len(calls),1)
        self.assertFalse((self.home/'reports').exists())
        with self.assertRaises(Problem):
            progress.handle(self.store,dict(ask,action='save',expected=view['expected']))
        filename=progress.handle(self.store,dict(data,action='save',expected=view['expected']))['file']
        self.assertEqual(Path(filename).parent,self.home/'reports/project-test')
        self.assertEqual(Path(filename).read_text('utf8'),view['html'])
        self.assertEqual(self.state(),before)
        self.apply('task.queue',title='stale')
        with self.assertRaises(Problem):
            progress.handle(self.store,dict(data,action='save',expected=view['expected']))

    def test_steward_cannot_execute_or_write(self):
        before=self.state()
        data=dict(project='test',lang='zh',message='让 OpenCode 接手',today='2026-12-28')
        result=steward.suggest(self.store,dict(data,action='prompt'))
        opts=dict(data,action='import',reviewed=result['reviewed'])
        for row in [dict(kind='task.grant'),dict(kind='task',title='one',command='x'),dict(kind='resource',name='x',url='https://site.test/?key=bad')]:
            with self.assertRaises(Problem):
                steward.suggest(self.store,dict(opts,reply=json.dumps([row])))
        out=steward.suggest(self.store,dict(opts,reply='[{"kind":"task","title":"界面","tool":"OpenCode"}]'))
        self.assertIn('OpenCode',out['suggestions'][0]['data']['title'])
        self.assertEqual(self.state(),before)

    def test_private_tables_roundtrip(self):
        costs=dict(kind='costs',project='test')
        empty=records.handle(self.store,dict(costs,action='list'))
        row=dict(title='Subscription',amount='0.10',category='AI',currency='USD',vendor='Example',url='',
                 date='2026-10-02',invoiced='yes',note='')
        cmd=dict(costs,action='save',expected=empty['expected'],id='',data=row)
        for amount in ('1e3','0.005','-1','NaN'):
            with self.assertRaises(Problem):
                records.handle(self.store,dict(cmd,data=dict(row,amount=amount)))
        records.handle(self.store,cmd)
        with self.assertRaises(Problem):
            records.handle(self.store,cmd)
        with self.assertRaises(Problem):
            records.handle(Store(self.home,readonly=True),cmd)
        for path in ('../x.md','docs/../bad.md','docs/.env','docs/password.txt'):
            with self.assertRaises(Problem):
                records.handle(self.store,dict(kind='modules',project='test',path=path,action='file'))
        notes=dict(kind='modules',project='test')
        value=records.handle(self.store,dict(notes,action='list'))
        key=''
        for content in ['first','second']:
            doc=dict(module='user',title='login',content=content,type='topic',source='')
            value=records.handle(self.store,dict(notes,action='save',id=key,data=doc,expected=value['expected']))
            key=value['items'][0]['id']
        self.assertEqual([i['version'] for i in value['items']],[2,1])
        file=self.home.parent/'backup.dpbackup'
        info=backup.export(self.store,'test',file)
        backup.restore(self.store,backup.file_records(file),'copy',info['fingerprint'])
        self.assertEqual(records.handle(self.store,dict(costs,action='list',project='copy'))['items'][0]['amount'],'0.10')

    @patch.dict(os.environ,{'ANTHROPIC_API_KEY':'test-only'})
    @patch('panorama.advisor.HTTPSConnection')
    def test_claude_text_only(self, conn):
        response=conn.return_value.getresponse.return_value.__enter__.return_value
        response.status=200
        response.read.return_value=b'{"content":[{"type":"text","text":"answer"}]}'
        self.assertEqual(advisor.claude('claude-example','hello'),'answer')
        self.assertEqual(conn.call_args.args[0],'api.anthropic.com')
        body=json.loads(conn.return_value.request.call_args.kwargs['body'])
        self.assertNotIn('tools',body)
        self.assertNotIn('test-only',str(body))
        raw=advisor.conversation(self.store,query('prompt',wizard=True))
        with self.assertRaises(Problem):
            advisor.conversation(self.store,query('import',wizard=True,reviewed=raw['reviewed'],reply='{"suggestions":{}}'))
