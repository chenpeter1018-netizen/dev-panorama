"""D28 owner workflow. All writes are temporary and all model responses are fixtures."""
import json
import threading
from pathlib import Path
from unittest.mock import patch

from panorama.server import Server
from panorama.store import Store

VOICE = dict(name="声控助手", kind="app", launch="prototype", market="unsure", audience="需要免手操作的电脑用户",
             vision="说出想做的事，先听确认再让电脑操作。", flow=["说出想打开的软件","核对识别结果","确认后打开","听取结果"],
             options=["ai"],customKind="Windows 桌面助手",customOptions=["语音唤醒","操作前二次确认","口令取消"])
REPLY = json.dumps(dict(reply="我理解你想用语音控制电脑。建议先实现打开应用，执行前让你确认，避免识别错误。",
                         question="首版要支持离线识别吗？",suggestions=VOICE),ensure_ascii=False)


def check_d28(folder,browser,shots=None):
    root=folder/'voice-demo'
    root.mkdir()
    store=Store(folder/'owner')
    errors=[]
    # Match the Windows launch order: reserve the port before opening the catalog.
    with Server(None) as server:
        server.attach_store(store)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        page=browser.new_page(viewport=dict(width=1500,height=1100),locale='zh-CN')
        page.add_init_script("""
          window.spoken=[];
          window.SpeechRecognition = class {
            start() {
              this.onstart();
              this.onresult({results:[[{transcript:'帮我记下模型充值 20 元，网站空间 80 元和网站网址 https://example.org'}]]});
              this.onend();
            }
          };
          Object.defineProperty(window,'speechSynthesis',{value:{
            speak(s){window.spoken.push(s.text);s.onend()},cancel(){}
          }});
          window.SpeechSynthesisUtterance = class {constructor(text){this.text=text}};
        """)
        page.set_default_timeout(10000)
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on('console',lambda m: print('console',m.text[:110]) if shots and m.type=='error' else None)
        def wait(sel): page.wait_for_selector(sel)
        def click(sel): page.locator(sel).first.click()
        def shot(name):
            if shots:
                page.screenshot(path=shots/(name+'.png'),full_page=True)
        def go(view,sel):
            page.goto(server.url+'/#voice/'+view)
            wait(sel)
        try:
            page.goto(server.url)
            repo='https://github.com/chenpeter1018-netizen/dev-panorama'
            github=page.locator('header a.dpGitHub')
            assert github.get_attribute('href')==repo
            assert github.get_attribute('target')=='_blank'
            assert {'noopener','noreferrer'}<=set(github.get_attribute('rel').split())
            assert github.inner_text()=='GitHub'
            click('header [data-a=theme]')
            # No update request on page load. Simulate only the release feed and package.
            from test_updates import archive, contents, mock_fetch, release, u
            from contextlib import ExitStack
            test_app = folder/'windows'
            for name, file in contents(u.BUILD).items():
                dest = test_app / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(file)
            with ExitStack() as mocks:
                mocks.enter_context(patch('panorama.server.DESKTOP', True))
                mocks.enter_context(patch.object(u,'DESKTOP',True))
                mocks.enter_context(patch.object(u,'APP',test_app))
                mocks.enter_context(patch.object(server.updates,'on_exit',lambda:None))
                feed=mocks.enter_context(patch.object(u,'check',return_value={'state':'empty'}))
                page.goto(server.url+'/#/data')
                wait('#dcUpdate [data-dc=check]')
                feed.assert_not_called()
                click('#dcUpdate [data-dc=check]')
                wait('#dcUpdate p:has-text("还没有发布")')
                payload=archive()
                feed.return_value=u.latest([release(payload=payload, body='<b>Test notes</b>')])
                mocks.enter_context(patch.object(u,'fetch',mock_fetch(payload)))
                click('#dcUpdate [data-dc=check]')
                wait('#dcUpdate [data-dc=download]')
                assert not page.locator('.dcNotes b').count()
                shot('updates')
                click('#dcUpdate [data-dc=download]')
                wait('#dcUpdate [data-dc=install]')
                page.once('dialog',lambda d:d.dismiss())
                click('#dcUpdate [data-dc=install]')
                assert server.updates.info['state']=='ready'
                for width in [390,820,1440]:
                    page.set_viewport_size(dict(width=width,height=970))
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                click('header [data-a=lang]')
                wait('#dcUpdate [data-dc=install]:has-text("Restart")')
                click('#dcUpdate [data-dc=cancel]')
                wait('#dcUpdate [data-dc=check]')
                click('header [data-a=lang]')
                page.set_viewport_size(dict(width=1500,height=1100))
            page.goto(server.url)
            click('header [data-a=models]')
            wait('#dpSave')
            page.check('#dpMicPref')
            page.check('#dpSpeakPref')
            shot('settings')
            click('#dpSave')
            click('.start [data-a=planNew]')
            page.fill('#plIdea','桌面助手 https://example.org/?session=abc')
            click('[data-pl=suggest]')
            wait('#plError:not(:empty)')
            refs=['https://github.com/example/voice','https://github.com/example/desktop']
            page.fill('#plIdea','一个可以用语音控制电脑的桌面助手\n参考\n'+'\n'.join(refs))
            # Check a real new tab without contacting GitHub or leaving the draft.
            page.context.route(repo,lambda route: route.fulfill(status=200,body='GitHub'))
            with page.context.expect_page() as opened:
                github.click()
            tab=opened.value
            tab.wait_for_url(repo)
            assert tab.evaluate('!window.opener && !document.referrer')
            tab.close()
            page.context.unroute(repo)
            assert refs[0] in page.input_value('#plIdea')
            click('[data-pl=suggest]')
            wait('#plEdit')
            assert all(url in page.inner_text('#plReferences') for url in refs)
            click('[data-pl=idea]')
            wait('#plIdea')
            assert refs[0] in page.input_value('#plIdea')
            click('[data-pl=assist]')
            wait('#dpPrompt')
            assert '语音控制电脑' in page.input_value('#dpPrompt')
            assert 'github.com' not in page.input_value('#dpPrompt')
            page.fill('#dpRaw',REPLY)
            click('#dpImport')
            wait('#plEdit')
            page.fill('[name=id]','voice')
            assert '语音唤醒' in page.input_value('[name=customOptions]')
            for k,v in [('customLaunch','先让家人试用'),('customMarket','中文用户')]:
                click('[data-detail='+k+']')
                page.fill('#'+k,v)
            shot('planning')
            click('[data-pl=review]')
            wait('#plCount')
            assert '操作前二次确认' in page.inner_text('#plRoot')
            assert page.locator('[data-pl=create]').is_disabled()
            with patch('panorama.enable.choose_directory',return_value=''):
                click('[data-pick-folder]')
                wait('#plError:not(:empty)')
                assert not store.projects() and not list(root.iterdir())
            with patch('panorama.enable.choose_directory',return_value=str(root)),patch('panorama.enable.desktop_shortcut',return_value='created'):
                click('[data-pick-folder]')
                wait('[data-pl=create]:enabled')
                assert not store.projects() and not list(root.iterdir())
                click('[data-pl=create]')
                wait('.plSaved')
            assert (root/'AGENTS.md').exists() and (root/'README.md').exists()
            assert store.state('voice')['plan']['spec']['customLaunch']=='先让家人试用'
            assert {item['location'] for item in store.state('voice')['resources']}==set(refs)
            assert 'github.com' not in str(store.state('voice')['plan'])
            (root/'main.py').write_text("print('hello')\n")
            (root/'docs').mkdir()
            (root/'docs'/'voice.md').write_text('hello',encoding='utf8')
            go('connect','#memoryConsent')
            page.check('[name=includeMemory]')
            shot('connect-light')
            go('costs','#dpRecords')
            click('[data-rec=new]')
            for k,v in dict(title='模型充值',amount='19.90',vendor='演示平台').items():
                page.fill('#dpEditRecord [name='+k+']',v)
            click('#dpEditRecord button[type=submit]')
            wait('.dpRecord')
            shot('costs')
            go('modules','[data-rec="file:0"]')
            click('[data-rec="file:0"]')
            click('[data-rec=copy]')
            page.fill('[name=content]','personal copy')
            click('#dpEditRecord button[type=submit]')
            wait('.dpContent:visible')
            assert (root/'docs'/'voice.md').read_text()=='hello'
            go('metrics','.dpBar')
            shot('metrics')
            go('progress','#dpAsk')
            assert 'main.py' in page.inner_text('#knowledgeHost')
            before=store.state('voice')['rev']
            click('#dpAsk')
            wait('#dpPrompt')
            assert '模型充值' not in page.input_value('#dpPrompt')
            page.fill('#dpRaw','语音助手已建档，尚未开工。\n```js\nconst code = 123\n```\nhttps://example.org\n下一步先确认演示流程。')
            click('#dpImport')
            wait('.dpReply')
            assert page.evaluate("window.spoken")==['语音助手已建档，尚未开工。 下一步先确认演示流程。']
            click('#dpTakeover')
            wait('#guideHost')
            assert page.input_value('#guideHost')=='OpenCode'
            click('dialog [data-a=close]')
            click('#dpReport')
            wait('#dpReportPath:not(:empty)')
            assert list(store.home.glob('reports/*/*.html'))
            assert before==store.state('voice')['rev']
            assert "main.py" in page.inner_text("#knowledgeHost")
            page.fill("#dpQuestion","帮我记录界面想法，让 OpenCode 接手")
            click("#dpNote")
            wait("#dpRaw")
            page.fill("#dpRaw",'[{"kind":"idea","title":"桌面悬浮窗"},{"kind":"task","title":"实现悬浮窗","tool":"OpenCode"}]')
            click("#dpImport")
            wait("[data-save-row]")
            assert before==store.state("voice")["rev"]
            click('[data-save-row="0"]')
            page.wait_for_selector('[data-save-row="0"]',state="detached")
            click('[data-save-row="1"]')
            page.wait_for_selector('[data-save-row="1"]',state="detached")
            assert store.state("voice")["rev"]==before+2
            assert "OpenCode" in store.state("voice")["tasks"][-1]["title"]
            assert not store.state("voice")["runs"]
            click("#dpMic")
            assert page.input_value("#dpQuestion").startswith("帮我记下模型充值")
            assert not page.locator("dialog[open]").count()
            page.press("#dpQuestion","Enter")
            wait("#dpRaw")
            assert '模型充值' in page.input_value('#dpPrompt')
            assert '语音助手已建档' not in page.input_value('#dpPrompt')
            page.fill('#dpRaw', json.dumps([
                dict(kind='cost',title='购买模型额度',category='AI',date='2026-12-28',amount='20',currency='CNY'),
                dict(kind='cost',title='购买网站空间',category='网站',date='2026-12-28',amount='80',currency='CNY'),
                dict(kind='resource',name='网站',url='https://example.org')
            ]))
            click("#dpImport")
            wait("[data-save-row]")
            from panorama.records import handle
            def costs():
                return handle(store,dict(kind='costs',project='voice',action='list'))['items']
            assert len(costs())==1 and len(store.state('voice')['resources'])==2
            for i in range(3):
                sel=f'[data-save-row="{i}"]'
                click(sel)
                page.wait_for_selector(sel,state='detached')
            assert {item['amount'] for item in costs()}=={'19.90','20','80'}
            assert store.state('voice')['resources'][0]['location']=='https://example.org'
            assert page.evaluate("""async () => (await import('/keeper.js')).spokenSummary('进度正常。\\n```js\\nconst a = 1;\\n```\\n请复核。')""")=="进度正常。 请复核。"
            shot("progress")
            go('home','#quick')
            shot('home')
            go('advisor','#advMessage')
            shot('advisor')
            for lang in ['zh-CN','en']:
                if page.locator('html').get_attribute('lang')!=lang:
                    click('header [data-a=lang]')
                for view,sel in [('connect','#configForm'),('progress','#dpAsk'),('metrics','.dpBar'),('costs','#dpRecords'),('modules','#dpRecords'),('advisor','#advMessage')]:
                    go(view,sel)
                    for w in [390,820,1440]:
                        page.set_viewport_size(dict(width=w,height=970))
                        assert github.is_visible() and github.locator('svg').is_visible()
                        assert ('仓库' if lang=='zh-CN' else 'repository') in github.get_attribute('aria-label')
                        assert github.locator('span').is_visible()==(w==1440)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(view,w,lang)
            assert not errors,errors
        except Exception:
            print('D28',errors,page.url,page.inner_text("body")[-780:],flush=True)
            shot('error')
            raise
        finally:
            page.close()
            server.shutdown()
