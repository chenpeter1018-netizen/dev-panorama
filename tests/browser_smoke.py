"""Optional smoke test: python -B tests/browser_smoke.py (requires Playwright and Chrome)."""
import json
from io import BytesIO
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch
from pathlib import Path

from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_core import make_git

from panorama.server import Server
from panorama.store import Store
from panorama.connect import profile
from panorama.observe import observe


def activate(page, root, submit):
    root.mkdir(exist_ok=True)
    page.wait_for_selector('[data-pick-folder]:visible')
    assert page.locator(submit).is_disabled()
    with patch('panorama.enable.choose_directory',return_value=str(root)), patch('panorama.enable.desktop_shortcut',return_value='created'):
        page.click('[data-pick-folder]:visible')
        page.wait_for_selector('button[data-pick-folder]:enabled')
        page.click(submit)
        page.wait_for_selector('.plSaved, #quick')
        assert (root/'AGENTS.md').is_file()


def check_planning(folder, browser):
    from xml.etree import ElementTree
    store = Store(folder / 'plans')
    root = folder / 'planned-project'
    root.mkdir()
    with Server(store) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page(viewport={'width':1440, 'height':940})
        page.set_default_timeout(7000)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        def act(name):
            page.locator(f'[data-pl="{name}"]').first.click()
        def layout(selector):
            page.wait_for_selector(selector)
            page.wait_for_function("() => Array.from(document.styleSheets).some(s => s.href?.endsWith('planning.css'))")
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (selector, page.viewport_size)
        try:
            page.goto(server.url)
            page.click('.start [data-a=planNew]')
            page.fill('#plIdea','https://example.test/secret')
            act('suggest')
            page.wait_for_selector('#plError:not(:empty)')
            act('sample-0')
            act('suggest')
            page.fill('#plEdit [name=name]', '猫 & 狗')
            page.fill('#plEdit [name=id]', 'booking')
            page.select_option('#plEdit [name=launch]', 'public')
            page.select_option('#plEdit [name=market]', 'cn')
            act('review')
            page.wait_for_selector('#plCount')
            boxes = page.locator('[name=queue]')
            count = boxes.count()
            assert count > 3
            boxes.last.uncheck()
            assert str(count-1) in page.inner_text('#plCount')
            for key in ('card','download'):
                with page.expect_download() as dl:
                    act(key)
                content = dl.value.path().read_text('utf8')
                if key=='card':
                    assert '猫 & 狗' in ''.join(ElementTree.fromstring(content).itertext())
                else:
                    assert '功能清单' in content and '暂缓' in content and '猫 & 狗' in content
            assert not store.projects() and not list(root.iterdir())
            assert page.locator('[data-pl=create]').is_disabled()
            activate(page,root,'[data-pl=create]')
            page.wait_for_selector('.plSaved')
            assert page.url.endswith('#booking/plan')
            state = store.state('booking')
            assert len(state['tasks']) == count-1 and (root/'AGENTS.md').is_file()
            assert 'task' not in state['plan']['tasks'][-1]
            acceptance = state['plan']['tasks'][0]['accept']
            page.reload()
            page.click('.plJob[data-a="task:T-001"]')
            assert acceptance in page.inner_text('dialog')
            page.click('dialog [data-a=close]')
            page.click('[data-a="go:handoff"]')
            page.select_option('#hoTask','T-001')
            page.get_by_text(acceptance, exact=True).first.wait_for()
            for width in [390,820,1440]:
                page.set_viewport_size({'width':width,'height':920})
                for language in ('en','zh-CN'):
                    page.goto(server.url + '/#booking/plan')
                    page.wait_for_selector('.plSaved')
                    if page.locator('html').get_attribute('lang')!=language:
                        page.locator('[data-a=lang]:visible').first.click()
                    layout('.plSaved')
                    page.locator('#plRoot [data-a=planNew]').first.click()
                    layout('#plIdea')
                    act('sample-0')
                    act('suggest')
                    layout('#plEdit')
                    act('review')
                    layout('#plCount')
            page.goto(server.url + '/#booking/plan')
            page.wait_for_selector('.plSaved')
            assert (root/'AGENTS.md').exists() and (root/'README.md').exists()
            assert '立项时的建议架构' in (root/'ARCHITECTURE.md').read_text('utf8')
            assert not errors and len(store.projects())==1, errors
            page.goto(server.url + '/#booking/plan')
            page.reload()
            page.wait_for_selector('.plSaved')
            initial=store.state('booking')
            store.create(dict(id='legacy',name='老项目',vision='一个旧的宠物预约小程序'))
            page.goto(server.url + '/#ghost/plan/edit')
            page.wait_for_url('**/#booking/home')
            assert not page.locator('#plEdit').count()
            for width in [390,820,1440]:
                page.set_viewport_size({'width':width,'height':920})
                for language in ('en','zh-CN'):
                    page.goto(server.url + '/#legacy/plan')
                    page.wait_for_selector('.plExamples')
                    if page.locator('html').get_attribute('lang')!=language:
                        page.locator('[data-a=lang]:visible').first.click()
                    layout('.plExamples')
                    act('changes')
                    layout('.plDelta')
                    assert not page.locator('[data-pl=create],[data-pl=save]').count()
                    page.goto(server.url + '/#booking/plan')
                    page.wait_for_selector('.plSaved')
                    act('revise')
                    layout('.plExtra')
                    page.check('[name=options][value=payment]')
                    act('review')
                    layout('.plDelta')
                    assert page.inner_text('#plAdded')=='1'
                    act('edit')
                    act('exit')
                    page.wait_for_selector('.plSaved')
            assert store.state('booking')==initial
            page.goto(server.url + '/#legacy/plan')
            act('revise')
            act('suggest')
            page.wait_for_selector('#plEdit')
            assert not page.locator('[name=id]').count()
            act('review')
            page.wait_for_selector('.plDelta')
            assert page.inner_text('#plAdded')=='0'
            assert 'plan' not in store.state('legacy')
            act('save')
            page.wait_for_selector('.plSaved')
            assert not store.state('legacy')['tasks'] and len(store.projects())==2
            page.goto(server.url + '/#booking/plan')
            page.wait_for_url('**/#booking/plan')
            page.get_by_text('猫 & 狗',exact=True).first.wait_for()
            act('revise')
            page.check('[name=options][value=payment]')
            page.fill('[name=requirement]','保留草稿')
            act('review')
            page.wait_for_selector('#plError:not(:empty)')
            page.fill('[name=criterion]','改约失败后仍有原预约')
            act('review')
            page.wait_for_selector('.plDelta')
            assert page.inner_text('#plAdded')=='2'
            act('toggle')
            assert int(page.inner_text('#plAdded'))==page.locator('[name=queue]').count()
            act('toggle')
            assert page.inner_text('#plAdded')=='0'
            payment=page.locator('.plJob:has-text("接入 · 支付") input')
            payment.check()
            assert page.inner_text('#plAdded')=='1'
            other=browser.new_page()
            try:
                other.goto(server.url+'/#booking/plan/edit')
                other.fill('[name=vision]','其他窗口已保存的理念')
                other.click('[data-pl=review]')
                other.click('[data-pl=save]')
                other.wait_for_selector('.plSaved')
                act('save')
                page.wait_for_selector('#plError:not(:empty)')
                assert page.input_value('[name=requirement]')=='保留草稿'
                act('review')
                page.wait_for_selector('[data-pl=reset]')
                assert store.state('booking')['plan']['version']==2
                act('reset')
                page.wait_for_selector('.plSaved')
            finally:
                other.close()
            act('revise')
            page.check('[name=options][value=payment]')
            page.fill('[name=requirement]','允许改约')
            page.fill('[name=criterion]','改约失败后仍有原预约')
            act('review')
            page.wait_for_selector('.plDelta')
            page.locator('.plJob:has-text("允许改约") input').uncheck()
            act('save')
            page.wait_for_selector('.plSaved')
            result=store.state('booking')
            assert result['tasks'][:-1]==initial['tasks']
            assert result['tasks'][-1]['title']=='接入 · 支付'
            assert result['plan']['version']==3 and result['project']['vision']=='其他窗口已保存的理念'
            assert '当前方案 · v3' in (root/'ARCHITECTURE.md').read_text('utf8')
            page.select_option('#plHistory','1')
            page.wait_for_selector('[data-pl=latest]')
            assert '其他窗口已保存的理念' not in page.inner_text('main')
            assert not page.locator('[data-pl=save],[data-pl=revise]').count()
            act('latest')
            page.wait_for_selector('.plSaved')
            assert '其他窗口已保存的理念' in page.inner_text('main')
            page.click('[data-a="go:handoff"]')
            page.get_by_text('当前方案 · v3', exact=True).first.wait_for()
            assert not errors and len(store.projects())==2, errors
        except Exception:
            print('Planning errors', errors, page.url, page.inner_text('body')[:600], flush=True)
            raise
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_advisor(folder, browser):
    from base64 import b64encode
    from xml.etree import ElementTree
    from panorama.knowledge import library
    from test_d16 import endpoint, REPLY

    store = Store(folder / 'advisor')
    with Server(store) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(5000)
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        errors = []
        page.on('pageerror',lambda e:errors.append(str(e)))
        def act(name):
            page.locator(f'[data-adv="{name}"]').first.click()
        def art(name):
            page.locator(f'#advArt [data-art="{name}"]').click()
        def export():
            with page.expect_download() as dl:
                art('export')
            raw = dl.value.path().read_text('utf8')
            assert ElementTree.fromstring(raw).tag.endswith('svg')
            return raw
        try:
            page.goto(server.url)
            page.click('.start [data-a=consult]')
            act('demo')
            for width in (390,820,1440):
                page.set_viewport_size({'width':width,'height':940})
                for lang in ('en','zh-CN'):
                    page.wait_for_selector('#advArt svg')
                    if page.locator('html').get_attribute('lang') != lang:
                        page.locator('[data-a=lang]:visible').first.click()
                    page.wait_for_selector('#advArt svg')
                    for mode in ('ui','map'):
                        art(mode)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (lang,mode,width)
            topology = export()
            art('ui')
            art('0')
            screen = export()
            art('1')
            assert screen != topology and screen != export()
            act('exit')
            act('sample.0')
            act('send')
            page.wait_for_selector('#advArt svg')
            act('launch.public')
            act('market.cn')
            act('opt.payment')
            act('refs')
            page.fill('#adUrl','https://example.invalid/reference')
            page.fill('#adNotes','改约后重新开放')
            page.set_input_files('#adFile',Path('design/D04/ridge.png').resolve())
            page.wait_for_selector('#adThumb')
            page.fill('#adColor','#ee1133')
            act('applyRefs')
            page.wait_for_selector('#advArt svg')
            assert '#ee1133' in export()
            act('refs')
            act('clearImage')
            act('close')
            assert '#ee1133' not in export()
            act('tools')
            act('recall')
            assert '预约' in page.input_value('#advMessage')
            act('prompt')
            text = page.input_value('#adPrompt')
            assert '改约后重新开放' in text and 'example.invalid' not in text
            act('copy')
            assert page.evaluate('window.copied') == text
            page.fill('#adRaw','{"suggestions":{"grant":true}}')
            act('import')
            page.wait_for_selector('#adError:not(:empty)')
            assert not store.projects()
            page.fill('#adRaw',REPLY)
            act('import')
            page.wait_for_selector('.adFocus')
            page.click('.adDetails summary')
            page.fill('#adFocus','')
            page.fill('#adAccept','')
            act('fields')
            page.wait_for_selector('.adFocus',state='detached')
            act('tools')
            act('prompt')
            page.wait_for_selector('#adPrompt')
            page.fill('#advMessage','可以改约吗？')
            assert page.locator('#adPrompt').count()==0
            act('prompt')
            page.wait_for_selector('#adPrompt')
            with endpoint() as (port,posts):
                page.fill('#adPort',str(port))
                page.fill('#adModel','test')
                act('model')
                page.wait_for_selector('.adFocus')
                assert len(posts)==1
            act('use')
            page.wait_for_selector('#plEdit')
            page.fill('#plEdit [name=id]','salon')
            page.fill('#plEdit [name=name]','猫 & 狗')
            assert page.input_value('[name=focusTitle]')=='允许改约'
            page.click('[data-pl=review]')
            page.wait_for_selector('#plCount')
            page.click('.plVisual summary')
            page.wait_for_selector('#planImages svg')
            assert not store.projects()
            activate(page,folder/'salon-folder','[data-pl=create]')
            page.wait_for_selector('.plSaved')
            before = store.state('salon')
            assert before['plan']['spec']['focus']['title']=='允许改约'
            assert 'accent' not in before['plan']['spec']
            library(store,dict(action='import',project='salon',path='brief.md',content=b64encode('先确认工作时间'.encode()).decode()))
            page.goto(server.url+'/#salon/advisor')
            page.fill('#advMessage','独立的新项目')
            act('here')
            act('refs')
            page.select_option('#adSources',page.locator('#adSources option[value^="doc."]').first.get_attribute('value'))
            page.wait_for_function("() => document.querySelector('#adNotes')?.value.includes('先确认工作时间')")
            act('close')
            act('new')
            assert page.input_value('#advMessage')=='独立的新项目'
            act('here')
            act('reset')
            act('confirmReset')
            act('new')
            act('here')
            act('refs')
            assert page.input_value('#adNotes')==''
            act('close')
            page.fill('#advMessage','增加登录，理念：随时查看门店空档')
            act('send')
            page.wait_for_selector('#advArt svg')
            act('use')
            page.wait_for_selector('#plEdit')
            assert not page.locator('#plEdit [name=id]').count()
            page.click('[data-pl=review]')
            page.wait_for_selector('#plAdded')
            page.click('[data-pl=save]')
            page.wait_for_selector('.plSaved')
            after = store.state('salon')
            assert after['plan']['version']==2 and after['plan']['spec']['vision']=='随时查看门店空档'
            assert after['tasks'][:len(before['tasks'])]==before['tasks']
            page.goto(server.url+'/#salon/advisor')
            page.wait_for_selector('.adCaution')
            act('reset')
            act('confirmReset')
            page.wait_for_selector('.adGreeting')
            assert not page.locator('.adCaution').count()
            assert len(store.projects())==1 and not errors,errors
        except Exception:
            print('Advisor errors',errors,page.url,page.inner_text('body')[:850],flush=True)
            raise
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_studio(folder, browser):
    from panorama.drafts import drafts
    from test_d16 import REPLY
    store = Store(folder / 'studio')
    with Server(store) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(5500)
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        errors = []
        page.on('pageerror',lambda e:errors.append(str(e)))
        def act(name):
            page.locator(f'[data-adv="{name}"]').first.click()
        def save(name,chat=False):
            act('st.archive')
            page.fill('#stTitle',name)
            if chat:
                page.check('#stChat')
            act('st.save')
            page.wait_for_selector('#stTitle',state='detached')
        def shelf():
            return drafts(store,dict(action='list',host=None,mode='new'))['items']
        try:
            page.goto(server.url+'/#/advisor/compare')
            for width in (390,820,1440):
                page.set_viewport_size({'width':width,'height':940})
                for lang in ('en','zh-CN'):
                    page.wait_for_selector('.stRoute')
                    if page.locator('html').get_attribute('lang') != lang:
                        page.locator('[data-a=lang]:visible').first.click()
                    page.wait_for_selector('html[lang="'+lang+'"] .stRoute')
                    assert page.locator('.stRoute').count()==2
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    act('st.relay')
                    page.wait_for_selector('#stPrompt')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    act('st.coach')
            assert not store.projects() and not shelf()
            act('exit')
            act('sample.0')
            act('st.coach')
            page.fill('#stAudience','周边住户')
            page.fill('#stVision','预约宠物洗护')
            act('st.goals')
            page.wait_for_selector('.stRoute')
            assert '本机模拟' in page.locator('.stRoute').first.inner_text()
            act('st.switch')
            page.wait_for_function("() => document.querySelectorAll('.stRoute')[1]?.innerText.includes('公开发布')")
            act('st.pick1')
            page.fill('#stFocus','允许临时改约')
            page.fill('#stAccept','原时段释放')
            act('st.criteria')
            page.wait_for_selector('[data-adv="st.editor"]')
            save('发布方案')
            act('refs')
            page.fill('#adNotes','仅本机摘录')
            page.fill('#adUrl','https://example.invalid/secret')
            act('close')
            page.fill('#advMessage','优先考虑门店体验')
            act('st.relay')
            page.select_option('#stMethod','superpowers')
            page.wait_for_function("() => document.querySelector('#stPrompt').value.includes('Superpowers')")
            act('st.copy')
            prompt = page.evaluate('window.copied')
            assert '优先考虑门店体验' in prompt and '仅本机摘录' not in prompt and 'example.invalid' not in prompt
            page.fill('#advMessage','考虑顾客体验')
            assert not page.locator('#stPrompt').count()
            act('st.relay')
            act('st.import')
            page.select_option('#adPlatform',label='Claude Code')
            page.fill('#adRaw',REPLY)
            act('import')
            page.wait_for_function("() => document.querySelector('#adChat').innerText.includes('Claude Code')")
            page.fill('#advMessage','提前 2 小时')
            save('允许改约',chat=True)
            assert len(shelf())==2
            page.reload()
            act('st.shelf')
            page.wait_for_selector('#stRight')
            page.select_option('#stRight',index=1)
            page.wait_for_selector('.stDiff')
            assert '允许临时改约' in page.inner_text('.stDiff')
            assert '允许改约' in page.inner_text('.stDiff')
            for width in (390,820,1440):
                page.set_viewport_size({'width':width,'height':940})
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            act('st.open')
            act('st.restore')
            page.wait_for_selector('#stLeft',state='detached')
            page.wait_for_selector('#advArt svg')
            assert page.input_value('#advMessage')=='提前 2 小时'
            assert 'Claude Code' in page.inner_text('#adChat')
            act('refs')
            assert page.input_value('#adNotes')==page.input_value('#adUrl')==''
            act('st.relay')
            assert page.input_value('#stMethod')=='superpowers'
            assert '提前几小时' in page.input_value('#stPrompt')
            act('st.shelf')
            act('st.remove')
            act('st.cancel')
            assert len(shelf())==2
            act('st.remove')
            act('st.erase')
            page.wait_for_function("() => document.querySelector('#stLeft')?.options.length===1")
            act('st.open')
            act('st.restore')
            page.wait_for_selector('#stLeft',state='detached')
            page.wait_for_selector('#advArt svg')
            assert page.input_value('#advMessage')==''
            assert 'Claude Code' not in page.inner_text('#adChat')
            act('st.coach')
            act('st.editor')
            page.wait_for_selector('#plEdit')
            assert page.input_value('[name=focusTitle]')=='允许临时改约'
            assert not store.projects()
            page.fill('[name=id]','workshop')
            page.click('[data-pl=review]')
            activate(page,folder/'workshop-folder','[data-pl=create]')
            page.wait_for_selector('.plSaved')
            before=store.state('workshop')
            page.goto(server.url+'/#workshop/advisor')
            act('st.shelf')
            page.wait_for_selector('[data-adv="st.global"]')
            assert not page.locator('#stLeft').count()
            act('st.global')
            page.wait_for_selector('#stLeft')
            act('here')
            page.fill('#advMessage','增加文件上传')
            act('send')
            page.wait_for_selector('#advArt svg')
            save('修订 A')
            act('st.shelf')
            page.wait_for_selector('#stLeft')
            assert page.locator('#stLeft option').count()==1
            assert store.state('workshop')==before
            assert not errors,errors
        except Exception:
            print('Studio errors',errors,page.url,page.inner_text('body')[:800],flush=True)
            raise
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_capabilities(folder, browser):
    from panorama.capabilities import capabilities
    from panorama.guide import resume
    from test_core import A
    store = Store(folder / 'capcenter')
    pid = 'team'
    for key in (pid, 'solo'):
        store.create(dict(id=key,name=key.title()))

    def directory():
        return capabilities(store,pid)

    def write(op,**data):
        rev=store.state(pid)['rev']
        return store.apply(pid,dict(op=op, data=data, request=f'case-{rev}', expected_rev=rev),
                           token=A if not op.startswith('capability.') else '',web=op.startswith('capability.'))

    with Server(store) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page=browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(5500)
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def act(name):
            page.locator(f'[data-cp="{name}"]').first.click()
        def show(view,project=pid):
            page.goto(server.url+'/#'+project+'/'+view)
            page.wait_for_selector('.cpCard') if view.startswith('capabilities') else page.wait_for_selector('main h1')
        def saved(rev):
            page.wait_for_selector(f'#conn:has-text("r{rev}")')
            page.wait_for_selector('.cpSide')
        try:
            for group in ('roles','skills','plugins'):
                show('capabilities/'+group)
                for width in (390,820,1440):
                    page.set_viewport_size({'width':width,'height':940})
                    for lang in ('en','zh-CN'):
                        if page.locator('html').get_attribute('lang') != lang:
                            page.locator('[data-a=lang]:visible').first.click()
                        page.wait_for_selector('html[lang="'+lang+'"] .cpSide')
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                        assert page.locator('.cpCard').count()==dict(roles=10,skills=8,plugins=6)[group]
            assert not directory()['selected']
            act('toggle:superpowers')
            act('toggle:bmad')
            assert page.locator('[data-cp="apply"]').is_disabled()
            assert '主流程' in page.inner_text('.cpWarning')
            act('toggle:bmad')
            act('tab:role')
            page.fill('#cpQuery','qa')
            act('toggle:qa')
            act('tab:skill')
            act('toggle:dev-panorama')
            assert page.inner_text('.cpMeter strong')=='3'
            before=directory()['rev']
            act('apply')
            saved(before+1)
            assert directory()['selected']==['dev-panorama','qa','superpowers']
            act('copy')
            act('clipboard')
            assert page.evaluate("window.copied.includes('qa') && window.copied.includes('--used')")
            act('close')
            act('detail:dev-panorama')
            act('install:dev-panorama')
            page.select_option('#cp-client','Claude Code')
            page.fill('#cp-note','checked settings')
            act('installed:dev-panorama')
            saved(before+2)
            act('detail:dev-panorama')
            assert 'checked settings' in page.inner_text('#cpDialog')
            act('close')
            act('new')
            page.fill('#cp-name','Local <style>')
            page.fill('#cp-id','local-test')
            page.fill('#cp-details','<img src=x>')
            page.fill('#cp-repo','../bad')
            act('save')
            page.wait_for_selector('.cpAlert:not(:empty)')
            page.fill('#cp-repo','example/project')
            act('save')
            saved(before+3)
            assert not page.locator('[data-entry="local-test"] img').count()
            act('detail:local-test')
            act('retire:local-test')
            act('remove:local-test')
            saved(before+4)
            assert not page.locator('[data-entry="local-test"]').count()
            act('toggle:brainstorming')
            show('capabilities/plugins','solo')
            page.wait_for_selector('[data-entry="bmad"]')
            assert page.inner_text('.cpMeter strong')=='0'
            show('capabilities/skills')
            page.wait_for_selector('[data-entry="brainstorming"]')
            assert page.inner_text('.cpMeter strong')=='4'
            write('session.register',platform='Codex',agent='Reviewer')
            act('apply')
            page.wait_for_selector('.cpError:not(:empty)')
            # Simulate the periodic poll arriving during the first request of a manual refresh.
            page.evaluate("""() => {
                const original = window.fetch;
                const gate = new Promise(resolve => {window.continueList = resolve});
                window.fetch = async (...args) => {
                    if (args[0] === '/api/projects') {
                        window.listPending = true;
                        await gate;
                    }
                    return original(...args);
                };
                window.restoreList = () => {window.fetch=original; window.continueList()};
            }""")
            page.locator('.cpError button').click()
            page.wait_for_function('() => window.listPending')
            page.evaluate("async () => {try {await refresh(true)} finally {window.restoreList()}}")
            saved(before+5)
            assert page.inner_text('.cpMeter strong')=='3'
            write('work.begin',note='test')
            write('context.ack',**resume(store,pid,token=A)['ack_data'])
            report=write('turn.record',used='qa',checks='verified locally',note='QA review')
            show('capabilities/roles')
            act('detail:qa')
            assert 'Reviewer' in page.inner_text('#cpDialog')
            act('review:qa:'+str(report['rev']))
            page.fill('#cp-note','checked output')
            act('pass:qa:'+str(report['rev']))
            saved(report['rev']+1)
            assert '已验证' in page.inner_text('[data-entry="qa"]')
            show('home')
            page.locator('[data-a="guide:start"]').first.click()
            page.wait_for_selector('#guidePrompt')
            assert 'dev-panorama, qa, superpowers' in page.inner_text('#guidePrompt')
            page.keyboard.press('Escape')
            show('handoff')
            page.wait_for_selector('#hoCopy:enabled')
            assert 'dev-panorama, qa, superpowers' in page.text_content('#hoPrompt')
            show('advisor')
            for scope,expected in [('new','local'),('here','superpowers')]:
                page.click(f'[data-adv="{scope}"]')
                page.fill('#advMessage','我想要预约网站')
                page.click('[data-adv="send"]')
                page.click('[data-adv="st.relay"]')
                page.wait_for_selector('#stPrompt')
                assert page.input_value('#stMethod')==expected
                assert page.locator('#stPreferred').count()==int(scope=='here')
            page.select_option('#stMethod','bmad')
            page.wait_for_function("() => document.querySelector('#stPrompt').value.includes('BMAD Method')")
            assert directory()['rev']==report['rev']+1
            assert not errors, errors
        finally:
            page.close()
            server.shutdown()
            thread.join()



def check_team(folder, browser):
    store=Store(folder/'team-qa')
    store.create(dict(id='alpha',name='Alpha'))
    store.create(dict(id='beta',name='Beta'))
    root=folder/'team-root'
    make_git(root)
    store.bind('alpha',root)
    (root/'server.py').write_text("import sqlite3\n")
    def apply(op,**data):
        rev=store.state('alpha')['rev']
        return store.apply('alpha',dict(op=op,expected_rev=rev,request=f'team-{rev}',data=data),web=True)
    apply('task.queue',title='优化订单 SQL 查询 <img> INTERNAL ONLY')
    apply('task.queue',title='修复预约页面错误')
    apply('capability.select',selected=['ecc'])
    apply('capability.install',id='sql-optimization-patterns',client='Claude Code',installed=True,note='private install evidence')
    before=store.state('alpha')
    with Server(store) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page=browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(5500)
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def act(name):
            page.locator(f'[data-cp="{name}"]').first.click()
        def wait(s):
            page.wait_for_selector(s)
        try:
            page.goto(server.url+'/#alpha/tasks')
            page.locator('[data-a="task:T-001"]').first.click()
            page.click('[data-a="taskTeam:T-001"]')
            wait('[data-role="database"]')
            assert page.url.endswith('/capabilities/team/T-001')
            page.reload()
            wait('#tmTask')
            assert page.input_value('#tmTask')=='T-001'
            for width in (390,820,1440):
                page.set_viewport_size({'width':width,'height':920})
                for lang in ('en','zh-CN'):
                    if page.locator('html').get_attribute('lang')!=lang:
                        page.locator('[data-a=lang]:visible').first.click()
                    wait('html[lang="'+lang+'"] #tm')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    assert not page.locator('#tm img').count()
                    act('teamPrompt')
                    wait('#cpPrompt')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    assert 'INTERNAL ONLY' not in page.input_value('#cpPrompt')
                    act('close')
            act('scan')
            wait('.tmTags:has-text("SQLite")')
            page.select_option('#tmClient','Claude Code')
            wait('.tmSkill:has-text("已登记安装")')
            act('teamPrompt')
            act('clipboard')
            page.wait_for_function("() => window.copied?.includes('sql-optimization-patterns')")
            text=page.evaluate('window.copied')
            assert 'Claude Code' in text and 'T-001' in text
            assert not any(k in text for k in ['private install evidence','INTERNAL ONLY','--used',str(root)])
            act('close')
            page.select_option('#tmClient','DeepSeek Harness')
            wait('.tmSkill:has-text("暂不加入配置")')
            assert 'Claude Code' not in page.inner_text('.tmSkill')
            act('detail:sql-optimization-patterns')
            assert 'DeepSeek Harness · 待确认' in page.inner_text('#tmEvidence')
            assert '全项目记录 · 所有工具' in page.inner_text('#cpDialog')
            act('close')
            act('suggest')
            wait('.cpMeter strong:has-text("3")')
            assert store.state('alpha')==before
            act('apply')
            wait('.cpSide:has-text("已同步")')
            assert store.state('alpha')['capabilities']==['database','ecc','qa']
            assert all(q['status']=='queued' for q in store.state('alpha')['tasks'])
            assert page.input_value('#tmClient')=='DeepSeek Harness'
            page.select_option('#tmTask','T-002')
            wait('[data-skill="systematic-debugging"]')
            assert page.input_value('#tmTask')=='T-002'
            page.select_option('#tmTask','')
            wait('[data-role="product"]')
            page.goto(server.url+'/#beta/capabilities/team/T-001')
            wait('#conn:has-text("r1")')
            wait('#tm')
            assert page.input_value('#tmTask')==''
            assert page.input_value('#tmClient')=='Codex'
            assert page.inner_text('.cpMeter strong')=='0'
            other=folder/'beta-root'
            make_git(other)
            store.bind('beta',other)
            def beta(op,token='',**data):
                rev=store.state('beta')['rev']
                return store.apply('beta',dict(op=op,expected_rev=rev,request=f'alias-{rev}',data=data),web=not token,token=token)
            token='b'*64
            sid=beta('session.register',token,platform='dsh',agent='Fixture')['session']
            task=beta('task.queue',title='工具交接')['task']
            beta('task.grant',session=sid,task=task,scope='src')
            beta('run.claim',token,task=task)
            page.goto(server.url+'/#beta/capabilities/team/T-001')
            wait('[data-role="integrator"]')
            assert page.input_value('#tmClient')=='DeepSeek Harness'
            page.goto(server.url+'/#alpha/capabilities/team/T-001')
            wait('[data-role="database"]')
            act('teamPrompt')
            wait('#cpPrompt')
            apply('task.queue',title='later change')
            act('clipboard')
            wait('.cpAlert:not(:empty)')
            assert page.evaluate('window.copied')==text
            assert not errors,errors
        finally:
            page.close()
            server.shutdown()
            thread.join()



def check_workflow(folder,browser):
    store=Store(folder/'workflow-qa')
    store.create(dict(id='alpha', name='Alpha'))
    def apply(op,**data):
        rev=store.state('alpha')['rev']
        return store.apply('alpha',dict(op=op,expected_rev=rev,request=f'wf-{rev}',data=data),web=True)
    apply('task.queue',title='优化订单 SQL 查询 <img> internal')
    before=store.state('alpha')
    with Server(store) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page=browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(6000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def act(name):
            page.locator('[data-wf="'+name+'"]').first.click()
        def wait(name):
            page.wait_for_selector('[data-wf="'+name+'"]')
        def layouts():
            for width in (390,820,1440):
                page.set_viewport_size({'width':width,'height':960})
                for lang in ('en','zh-CN'):
                    if page.locator('html').get_attribute('lang')!=lang:
                        page.locator('[data-a=lang]:visible').first.click()
                    page.wait_for_selector('html[lang="'+lang+'"] .wfStep')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (width,lang)
        try:
            page.goto(server.url+'/#alpha/capabilities/team/T-001')
            page.click('[data-cp="flow"]')
            wait('pick:2')
            assert page.url.endswith('/workflow/T-001')
            assert page.locator('.wfStep').count()==3
            act('pick:1')
            assert "数据库" in page.locator(".wfAssignment").inner_text()
            page.select_option('#wfSource','')
            wait('pick:6')
            assert page.locator('.wfStep').count()==7
            layouts()
            act("edit")
            act("add")
            assert page.locator('.wfStep').count()==8
            act("save")
            assert page.locator(".wfError").first.inner_text()
            act("remove")
            act("pick:2")
            page.fill('[data-wfk="title"]','移动端原型 <img>')
            page.select_option('[data-wfk="client"]','Claude Code')
            act("up")
            layouts()
            assert page.input_value('[data-wfk="title"]')=='移动端原型 <img>'
            assert page.input_value('[data-wfk="client"]')=='Claude Code'
            act('save')
            page.wait_for_selector('#wfDialog[open]')
            assert not page.locator('#wf img').count()
            assert store.state('alpha')['rev']==before['rev']
            act("confirmSave")
            wait("bind")
            assert store.state('alpha')['workflow']['steps'][1]['client']=='Claude Code'
            assert len(store.state('alpha')['tasks'])==1
            act("bind")
            page.select_option('#wfExisting','T-001')
            act('confirmBind')
            wait('detach')
            assert len(store.state('alpha')['tasks'])==1
            act('guide')
            page.wait_for_selector('#guideCopy:enabled')
            assert 'resume T-001' in page.text_content('#guidePrompt') and 'readiness T-001' in page.text_content('#guidePrompt')
            page.keyboard.press('Escape')
            act('pause')
            page.fill('#wfNote','等待确认')
            act('confirmPause')
            wait('resume')
            assert not page.locator('[data-wf="edit"]').count()
            assert not page.locator('[data-a="task.finish:T-001"]').count()
            act('resume')
            wait('detach')
            act('detach')
            act('confirmDetach')
            wait('bind')
            act('bind')
            assert page.input_value("#wfExisting")==""
            act('confirmBind')
            wait('detach')
            act('edit')
            assert not page.locator('[data-wfk=title]').count()
            act('pick:1')
            assert page.locator('[data-wf=up]').is_disabled()
            act('cancel')
            wait('detach')
            page.click('[data-a="task.finish:T-002"]')
            page.fill('dialog[open] [name=note]','用户手动通过')
            page.click('dialog[open] button[type=submit]')
            wait('bind')
            assert '移动端原型' in page.locator('.wfPanel h2').inner_text()
            assert store.state('alpha')['workflow']['index']==1
            assert len(store.state('alpha')['tasks'])==2
            assert not errors,errors
        finally:
            page.close()
            server.shutdown()
            thread.join()



def check_readiness(folder,browser):
    from panorama.enable import enable
    store=Store(folder/"rd-local")
    root=folder/"rd-root"
    make_git(root)
    pid="check"
    store.create(dict(id=pid,name="Handoff"))
    enable(store,root,pid,desktop=False,launch=False)
    def apply(op,token="",**data):
        rev=store.state(pid)["rev"]
        return store.apply(pid,dict(op=op,data=data,request="fixture"+str(rev),expected_rev=rev),token=token,web=not token)
    a=apply("session.register","a"*48,platform="Codex",agent="Initial worker")["session"]
    b=apply("session.register","b"*48,platform="claude",agent="Receiver")["session"]
    tid=apply("task.queue",title="预约网站 · 验证取消订单的重复点击保护")["task"]
    apply("task.grant",session=a,scope="src",task=tid)
    run=apply("run.claim","a"*48,task=tid)["run"]
    cp=apply("run.interrupt","a"*48,task=tid,run=run,note="private details",checks="verified",next="test")["checkpoint"]
    apply("task.grant",session=b,scope="src",task=tid,previous=run,checkpoint=cp)
    with Server(store) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page=browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(8000)
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        wait=page.wait_for_selector
        try:
            page.goto(server.url+'/#check/handoff/T-001')
            wait('[data-outcome=review]')
            assert page.locator(".rdRow").count()==7
            assert page.input_value("#rdSession")==""
            page.select_option("#rdSession",b)
            wait('[data-outcome=ready]')
            for width in (390,820,1440):
                page.set_viewport_size({'width':width,'height':960})
                for lang in ('en','zh-CN'):
                    if page.locator('html').get_attribute('lang')!=lang:
                        page.locator('[data-a=lang]:visible').first.click()
                    wait('html[lang="'+lang+'"] [data-outcome=ready]')
                    assert page.input_value("#rdSession")==b
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(width,lang)
            page.check("#hoInclude")
            assert "private details" in page.text_content("#hoPrompt")
            page.select_option("#hoMethod","mcp")
            wait('#hoCopy:enabled')
            prompt=page.text_content("#hoPrompt")
            assert "panorama_brief" in prompt and "private details" not in prompt and ".panorama/project.py" not in prompt and b not in prompt
            page.select_option("#hoHost","Codex")
            wait('[data-outcome=review]')
            assert not page.input_value("#rdSession")
            page.select_option("#rdSession",a)
            wait('[data-level=stop][data-check=access]')
            page.select_option("#hoMethod","cli")
            page.select_option("#hoHost","Claude Code")
            wait('#rdSession:enabled')
            page.select_option("#rdSession",b)
            wait('[data-outcome=ready]')
            assert 'readiness T-001 --client "Claude Code"' in page.text_content("#hoPrompt")
            newest=apply("session.register","z"*48,platform="Claude Code",agent="New session")["session"]
            page.click('#hoCopy')
            page.locator('#rdSession option[value="'+newest+'"]').wait_for(state="attached")
            assert not page.evaluate("window.copied")
            before=store.state(pid)
            path=root/'AGENTS.md'
            path.write_text("New instruction\n"+path.read_text("utf8"),"utf8")
            page.click("#hoCopy")
            wait('#hoStatus:has-text("已刷新资料")')
            assert not page.evaluate("window.copied")
            wait('[data-outcome=ready]')
            (root/'src/a.txt').write_text('changed')
            page.click("#hoCopy")
            wait('[data-check=workspace][data-level=stop]')
            assert not page.evaluate("window.copied")
            entry=root/'.panorama/project.py'
            entry.write_text("raise RuntimeError('wrong entry')","utf8")
            page.click('#hoCopy')
            wait('[data-check=project][data-level=stop]')
            assert page.is_disabled('#hoCopy') and page.text_content('#hoPrompt')==''
            page.click('[data-a=hoAdvanced]')
            wait('#guideState:has-text("本机入口待核对")')
            assert page.is_disabled('#guideCopy')
            page.keyboard.press("Escape")
            assert before==store.state(pid)
            for bad in ('#unknown/handoff/T-001','#check/handoff/T-999'):
                page.goto(server.url+'/'+bad)
                page.wait_for_url('**/#check/home')
                assert not page.locator("#hoPrompt").count()
            assert not errors,errors
        finally:
            page.close()
            server.shutdown()
            thread.join()



def check_data_center(folder, browser):
    store = Store(folder / "data-new")
    old = Store(folder / "data-old")
    old.create(dict(id="studio", name="Luma Studio <test>"))
    dest = folder / "exports"
    dest.mkdir()
    with Server(store) as server, patch("panorama.storage.desktop_shortcut", return_value="different"):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page(locale="zh-CN")
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        def action(name):
            page.click(f'[data-dc="{name}"]')
        def layout(selector):
            page.wait_for_selector(selector)
            page.wait_for_function("() => Array.from(document.styleSheets).some(s => s.href?.endsWith('data.css'))")
            for width in (390, 820, 1440):
                page.set_viewport_size(dict(width=width, height=900))
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width,selector)
        def restore(target):
            assert page.is_disabled('[data-dc="restore"]')
            assert page.input_value("#dcTarget") == target
            page.check("#dcAgree")
            action("restore")
            page.click(f'.dcSuccess [data-a="switch:{target}"]')
            page.wait_for_url(server.url + "/#" + target + "/home")
        try:
            page.goto(server.url)
            page.click("[data-a=dataHome]")
            layout("#dc")
            with patch("panorama.storage.choose_directory", return_value=old.home):
                action("older")
                page.wait_for_selector("#dcSource")
            action("select")
            layout("#dcAgree")
            restore("studio")
            page.click('[data-a="go:data"]:visible')
            layout(".dcMain")
            assert not page.locator(".dcMain test").count()
            with patch("panorama.storage.choose_directory", return_value=dest):
                action("backup")
                page.wait_for_selector(".dcSuccess")
            page.locator("[data-a=lang]:visible").first.click()
            page.wait_for_selector("#dc h1:has-text('Data & upgrades')")
            with patch("panorama.storage.choose_backup", return_value=next(dest.glob("*.dpbackup"))):
                action("open")
                layout("#dcTarget")
            restore("studio-copy")
            assert store.state("studio-copy")["rev"] == 3
            assert store.state("studio")["rev"] == 2 and old.state("studio")["rev"] == 1
            assert not errors, errors
        except Exception:
            print("Data page", page.url, errors, page.inner_text("main")[:520])
            raise
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_first_run(folder, browser):
    store = Store(folder/'empty-app')
    with Server(store) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page = browser.new_page(locale='zh-CN')
        page.set_default_timeout(10000)
        errors, posts, external = [], [], []
        page.on('pageerror',lambda e: errors.append(str(e)))
        def watch(req):
            if req.method != "GET":
                posts.append(req.url)
            if not req.url.startswith((server.url+"/","file:","data:")):
                external.append(req.url)
        page.on('request',watch)
        def check_layout(selector):
            page.wait_for_selector(selector)
            for width in (375,820,1440):
                page.set_viewport_size(dict(width=width,height=880))
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(selector,width)
        def action(name):
            page.click('[data-tour="'+name+'"]')
        def language():
            if page.url.startswith('file:'):
                action("language")
            else:
                page.locator('[data-a=lang]:visible').first.click()
        def tour():
            check_layout('#dtIdea')
            page.fill('#dtIdea','  ')
            assert page.locator('[data-tour=capture]').is_disabled()
            idea='Calendar <svg onload=alert(1)> "x" & 日历'
            page.fill('#dtIdea',idea)
            language()
            assert page.input_value('#dtIdea')==idea
            action('capture')
            assert page.inner_text('.dtIdea')==idea and not page.locator('.dtIdea svg').count()
            action('list0')
            assert page.inner_text('.dtCurrent')==idea
            action('queue')
            action('list1')
            assert page.inner_text('.dtCurrent')==idea and 'Codex' not in page.inner_text('.dtLog')
            action('begin')
            assert "Codex" in page.inner_text('.dtBrief')
            action('submit')
            action('return')
            assert 'Owner feedback' in page.inner_text('.dtBrief')
            action('submit')
            action('accept')
            action('list2')
            assert page.inner_text('.dtCurrent')==idea
            assert 'DeepSeek Harness' in page.inner_text('.dtLog')
            assert page.locator('.dtSteps .dtDone').count()==4
            check_layout('.dtCurrent')
            language()
            action('reset')
            assert page.input_value('#dtIdea')!=idea
        try:
            page.goto((Path(__file__).resolve().parents[1]/'START-HERE.html').as_uri())
            tour()
            action("setup")
            assert 'start-D28.cmd' in page.inner_text('.dtSetup')
            action("sample")
            assert not posts and not external
            page.goto(server.url)
            for _ in range(2):
                check_layout('.dpStart')
                language()
            page.click('.dpStart [data-a="tour"]')
            tour()
            page.click('[data-a="exitTour"]')
            page.wait_for_selector('.dpStart')
            assert store.projects()==[]
            store.create(dict(id='private',name='Project X'))
            page.goto(server.url+'/#private/home')
            page.wait_for_selector('h1:has-text("Project X")')
            before=store.state('private')
            page.click('[data-a="tour"]')
            page.wait_for_selector('#dtIdea')
            assert 'Project X' not in page.inner_text('body')
            action('capture')
            action('queue')
            page.click('[data-a=exitTour]')
            page.wait_for_selector('h1:has-text("Project X")')
            assert before==store.state("private")
            assert not errors and not external and not posts,(errors,external,posts)
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_task_report(folder, browser):
    from test_d24 import seed_report, make_git
    from panorama.task_report import generate, markdown
    store = Store(folder/'task-home')
    root = folder/'task-repo'
    make_git(root)
    store.create(dict(id='studio',name='Studio'),root)
    checkpoint = seed_report(store,'studio')
    with Server(store) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page = browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(13000)
        errors, downloads = [], []
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('download',lambda d:downloads.append(d.suggested_filename))
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        def action(op):
            page.click('[data-rp="'+op+'"]')
        def close():
            page.click('dialog [data-a="close"]')
        try:
            page.goto(server.url+'/#studio/tasks')
            page.locator('[data-a="task:T-001"]').first.click()
            page.click('dialog [data-a="taskReport:T-001"]')
            for lang in ('zh','en'):
                html='zh-CN' if lang=='zh' else 'en'
                page.wait_for_selector('html[lang="'+html+'"] #rp.taskReport[data-phase="review"]')
                assert page.url.endswith('/receipts/T-001/report')
                doc = generate(store,'studio','T-001',lang)
                page.locator('.rpStage summary').first.click()
                assert page.locator('.rpStage[open]').count()==1
                for width in (390,820,1440):
                    page.set_viewport_size({'width':width,'height':960})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(lang,width)
                action('details')
                page.wait_for_selector('#trPrivate')
                local = page.inner_text('#trPrivate')
                assert '手机端英文日期过长' in local and '中英文各验证' in local and 'Mobile UX' in local,local
                close()
                action('preview-json')
                page.wait_for_selector('#rpRaw')
                assert json.loads(page.input_value('#rpRaw')) == doc
                close()
                action('copy')
                page.wait_for_function('(text)=>window.copied===text',arg=markdown(doc))
                for kind in ('md','json'):
                    with page.expect_download() as result:
                        action(kind)
                    item=result.value
                    assert item.suggested_filename=='dev-panorama-task-'+lang+'.'+kind
                    text=Path(item.path()).read_text('utf8')
                    assert 'Mobile UX' not in text and 'T-001' not in text and '中英文各验证' not in text
                    assert (json.loads(text)==doc if kind=='json' else text==markdown(doc))
                if lang=='zh':
                    page.locator('[data-a="lang"]:visible').first.click()
            rev=store.state('studio')['rev']
            store.apply('studio',dict(op='task.accept',request='owner-review',expected_rev=rev,
                                      data=dict(task='T-001',checkpoint=checkpoint)),web=True)
            action('json')
            page.wait_for_selector('#rp[data-phase="accepted"]')
            assert 'Nothing was exported' in page.inner_text('.rpNotice')
            assert len(downloads)==4
            action('back')
            page.wait_for_url('**/#studio/receipts/T-001')
            page.goto(server.url+'/#studio/receipts/T-999/report')
            page.wait_for_url('**/#studio/home')
            assert not errors,errors
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_relay_report(folder, browser):
    from panorama.relay import report, handle
    from panorama.relay_report import generate, markdown
    store=Store(folder/'report-home')
    with patch('panorama.relay.tempfile.gettempdir',return_value=str(folder)), Server(store) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        page=browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(16000)
        errors,downloads=[],[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('download',lambda d:downloads.append(d.suggested_filename))
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        def action(key):
            page.click('[data-rp="'+key+'"]')
        def lab(key):
            page.click('[data-rl="'+key+'"]')
        def visible(phase):
            page.wait_for_selector('#rp[data-phase="'+phase+'"]')
        def inspect(phase):
            for lang in ('zh-CN','en'):
                page.wait_for_selector('html[lang="'+lang+'"] #rp[data-phase="'+phase+'"]')
                for width in (390,820,1440):
                    page.set_viewport_size({'width':width,'height':960})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(lang,width,phase)
                page.locator('[data-a="lang"]:visible').first.click()
            visible(phase)
        def download(kind,doc):
            with page.expect_download() as result:
                action(kind)
            item=result.value
            assert item.suggested_filename.endswith('-'+doc['language']+'.'+kind)
            content=Path(item.path()).read_text('utf8')
            if kind=='md':
                assert content==markdown(doc)
            else:
                assert json.loads(content)==doc
            return content
        try:
            page.goto(server.url+'/#/relay')
            lab('sample')
            inspect('review')
            assert '示例数据' in page.inner_text('#rp')
            complete=generate(None,'zh',example='complete')
            action('preview-md')
            page.wait_for_selector('#rpRaw')
            assert page.input_value('#rpRaw')==markdown(complete)
            page.click('dialog [data-a="close"]')
            action('copy')
            page.wait_for_function('()=>window.copied?.includes("Thoth Console")')
            assert page.evaluate('window.copied')==markdown(complete)
            download('md',complete)
            action('gap')
            inspect('blocked')
            assert '接力标记' in page.inner_text('.rpStage[open]')
            page.locator('[data-a="lang"]:visible').first.click()
            visible('blocked')
            download('json',generate(None,'en',example='gap'))
            page.locator('[data-a="lang"]:visible').first.click()
            visible('blocked')
            action('back')
            page.wait_for_selector('#rlA')
            assert not report(store)['cases'] and not store.projects()
            lab('create')
            lab('confirm')
            page.wait_for_selector('[data-phase=join]')
            c=report(store)['case']
            key=c['id']
            lab('report')
            inspect('join')
            assert key not in page.url and key not in page.inner_text('#rp')
            page.reload()
            visible('join')
            case_doc=generate(store,'zh',key=key)
            content=download('json',case_doc)
            assert key not in content and str(folder) not in content
            action('preview-json')
            page.wait_for_selector('#rpRaw')
            assert json.loads(page.input_value('#rpRaw'))==case_doc
            page.click('dialog [data-a="close"]')
            # Another case becoming latest must not change the selected case.
            handle(store,dict(action='create',first='OpenCode',second='Claude Code',latest=key,request='newer'))
            (Path(c['folder'])/'src/draft.txt').write_bytes(b'PRIVATE-RAW-DRAFT')
            action('md')
            visible('blocked')
            assert '未导出' in page.inner_text('.rpNotice') and len(downloads)==3
            after=generate(store,'zh',key=key)
            assert 'PRIVATE-RAW-DRAFT' not in download('md',after)
            action('back')
            page.wait_for_selector('#rl[data-phase=blocked]')
            assert page.input_value('#rlCases')==key
            assert not store.projects()
            assert not errors,errors
        finally:
            page.close()
            server.shutdown()
            thread.join()



def check_relay(folder, browser):
    from panorama.relay import location, report
    store = Store(folder/'relay-home')
    with patch('panorama.relay.tempfile.gettempdir', return_value=str(folder)), Server(store) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page(viewport={'width':1440,'height':960})
        page.set_default_timeout(14000)
        errors = []
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        def click(key):
            page.click('[data-rl="'+key+'"]')
        def show(stage):
            page.wait_for_selector('[data-phase="'+stage+'"]')
        def layouts(stage):
            for lang in ('zh-CN','en'):
                page.wait_for_selector('html[lang="'+lang+'"] [data-phase="'+stage+'"]')
                for width in (390,820,1440):
                    page.set_viewport_size({'width':width,'height':960})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(stage,lang,width)
                page.locator('[data-a="lang"]:visible').first.click()
            show(stage)
        def copy(key,expected):
            page.evaluate('window.copied=""')
            click(key)
            page.wait_for_function('expected=>window.copied.includes(expected)',arg=expected)
            return page.evaluate('window.copied')
        try:
            page.goto(server.url)
            page.click('main [data-a="relay"]')
            layouts('setup')
            click('simulate')
            page.wait_for_selector('#rlResult:has-text("模拟完成")', timeout=30000)
            assert '两个测试会话' in page.inner_text('#rlResult')
            assert report(store)['case'] is None
            page.select_option('#rlA','Claude Code')
            assert 'Claude Code' in page.inner_text('.rlStep:last-child')
            page.select_option('#rlA','Codex')
            click('create')
            page.click('dialog [data-a="close"]')
            assert report(store)['case'] is None
            click('create')
            click('confirm')
            layouts('join')
            c = report(store)['case']
            key = c['id']
            lab = Store(location(key)/'memory')
            assert copy('path',key)==c['folder']
            prompt = copy('prompt','begin --platform "Codex" --no-open')
            assert 'run.claim' not in prompt and key in prompt and 'DP-' not in prompt
            def write(op,**data):
                rev=lab.state(key)['rev']
                return lab.apply(key,dict(op=op,data=data,request='qa'+str(rev),expected_rev=rev),token='x'*50)
            sid=write('session.register',platform='Codex',agent='fixture')['session']
            click('refresh')
            show('authorize')
            assert page.is_disabled('[data-rl="grant"]')
            page.select_option('#rlSession',label=sid)
            click('grant')
            assert sid in page.inner_text('dialog')
            click('confirm')
            show('granted')
            click('revoke')
            click('confirm')
            show('authorize')
            page.select_option('#rlSession',label=sid)
            click('grant')
            click('confirm')
            show('granted')
            marker=report(store)['case']['marker']
            prompt=copy('prompt',marker)
            assert sid in prompt and 'run.claim' in prompt and 'run.interrupt' in prompt
            assert lab.state(key)['tasks'][0]['status']=='queued'
            draft=Path(c['folder'])/'src/draft.txt'
            draft.write_bytes(b'changed')
            page.evaluate('window.copied=""')
            click('prompt')
            show('blocked')
            assert not page.evaluate('window.copied') and not page.locator('[data-rl="prompt"]').count()
            click('new')
            show('setup')
            click('cancel')
            show('blocked')
            assert not store.projects()
            store.create(dict(id='origin',name='Origin'))
            before=store.state('origin')
            click('back')
            page.wait_for_url('**/#origin/home')
            page.goto(server.url+'/#origin/handoff')
            page.click('main [data-a="relay"]')
            show('blocked')
            click('back')
            page.wait_for_url('**/#origin/home')
            assert before==store.state('origin')
            assert not errors,errors
        finally:
            page.close()
            server.shutdown()
            thread.join()



def check(folder):
    home = folder / 'home'
    root = folder / 'git'
    make_git(root)
    (root/'src/main.py').write_text('from .support import review\n\ndef start(): return review()\n')
    (root/'src/support.py').write_text('def review(): return True\n')
    (root/'tests').mkdir()
    (root/'tests/test_review.py').write_text('from src.support import review\n')
    store = Store(home)
    def cli(*args, profile='fixture'):
        cmd = [sys.executable, '-B', '-m', 'panorama', '--home', str(home), '-p', 'demo',
               '-s', profile, *args]
        result = subprocess.run(cmd, capture_output=True)
        assert result.returncode == 0, (result.stdout, result.stderr)
        return json.loads(result.stdout)
    def call(op, *args, profile='fixture'):
        rev = str(store.state('demo')['rev'])
        return cli('call', op, '--rev', rev, '--request', 'qa-'+rev, *args, profile=profile)
    with Server(store) as server, sync_playwright() as pw:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = pw.chromium.launch(channel='chrome', headless=True)
        from check_d28 import check_d28
        check_d28(folder, browser)
        check_data_center(folder, browser)
        check_first_run(folder, browser)
        check_task_report(folder, browser)
        check_relay_report(folder, browser)
        check_relay(folder, browser)
        check_readiness(folder, browser)
        check_workflow(folder, browser)
        check_team(folder, browser)
        check_capabilities(folder, browser)
        check_studio(folder, browser)
        check_advisor(folder, browser)
        check_planning(folder, browser)
        page = browser.new_page(viewport={'width':1440, 'height':940})
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>window.copied=v}})")
        page.set_default_timeout(5500)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type=='error' and 'status of 409' not in m.text else None)
        def wait(sel):
            page.locator(sel).first.wait_for()
        def click(action):
            prefix = 'dialog ' if page.locator('dialog[open]').count() else ''
            page.locator(f'{prefix}[data-a="{action}"]:visible').first.click()
        def fill(name, value):
            page.locator(f'[name="{name}"]:visible').first.fill(value)
        def submit():
            page.locator('form[data-op] button[type=submit]:visible').first.click()
        def sync():
            click('reload')
            wait(f'#conn:has-text("r{store.state("demo")["rev"]}")')
        def saved():
            page.locator('dialog').wait_for(state='hidden')
            sync()
        def grant(session):
            click('task:T-001')
            click('task.grant:T-001')
            page.select_option('dialog select', session)
            if page.locator('dialog [name=scope]').count():
                fill('scope','src')
            submit()
            saved()
        try:
            page.goto(server.url)
            click('guide:start')
            page.click('#guideCopy')
            assert 'enable --root .' in page.evaluate('window.copied')
            click('close')
            click('example')
            wait('dialog [data-case="2"]')
            page.locator('[data-case="1"]').click()
            wait('.casePoint:has-text("src/en.json")')
            click('close')
            assert store.projects()==[]
            # Legacy records without a folder still support binding via the CLI.
            store.create(dict(id='demo',name='测试项目',vision='让预约更简单。'))
            page.reload()
            wait('#quick')
            fill('title','通知服务 <svg onload=alert(1)>')
            page.click('[value="idea.capture"]')
            wait('[data-a^="queue:I-"]')
            page.locator('[data-a^="queue:I-"]').first.click()
            wait('[data-a="task:T-001"]')
            fill('title','Second task')
            page.click('[value="task.queue"]')
            wait('[data-a="task:T-002"]')
            click('go:tasks')
            click('up:T-002')
            wait('#conn:has-text("r5")')
            assert store.state('demo')['tasks'][0]['id']=='T-002'
            page.reload()
            wait('[data-a="task:T-001"]')
            cli('bind', '--root', str(root))
            a=cli('register','--platform','Codex','--agent','A')['session']
            b=cli('register','--platform','Fixture B','--agent','B',profile='next')['session']
            sync()
            grant(a)
            assert cli('preflight','T-001')['can_claim']
            claim=call('run.claim','--task','T-001')
            run=claim['run']
            proof=cli('brief','T-001')['ack_data']['proof']
            call('context.ack','--task','T-001','--run',run,'--rules','AGENTS.md','--proof',proof)
            token=profile(store,'demo','fixture')
            gap=observe(store,'demo',token,'T-001',run,'codex','qa1',BytesIO(b'{"type":"turn.started"}\n'))
            click('go:home')
            wait('.gapBox')
            sync()
            click('go:receipts')
            wait('#rcCenter .rcIssues')
            page.select_option('#rcScope','T-001')
            wait('.rcRun:has-text("AGENTS.md")')
            assert page.url.endswith('/receipts/T-001')
            assert '未收到正常结束信号' in page.inner_text('.rcIssues')
            start_state=store.state('demo')
            page.click('#rcCheck')
            page.wait_for_selector('#rcResult:has-text("模拟交接通过")',timeout=18000)
            assert start_state==store.state('demo')
            click('go:handoff')
            wait('#hoTask')
            assert page.input_value('#hoTask')==''
            page.select_option('#hoTask','T-001')
            wait('#hoCenter h2:has-text("T-001")')
            wait('.hoGate:has-text("仍持有")')
            assert page.url.endswith('/handoff/T-001')
            page.select_option('#hoHost','DeepSeek Harness')
            page.click('#hoCopy')
            wait('#hoStatus:has-text("DeepSeek Harness")')
            assert 'handoff T-001' in page.evaluate('window.copied')
            assert 'svg' not in page.evaluate('window.copied')
            click('hoAdvanced')
            assert page.input_value('#guideTask')=='T-001'
            page.select_option('#guideHost','DeepSeek Harness')
            wait('#guideState:has-text("Codex")')
            page.click('#guideCopy')
            page.wait_for_function("() => window.copied===document.querySelector('#guidePrompt').textContent")
            copied=page.evaluate('window.copied')
            assert 'resume T-001' in copied and 'DeepSeek Harness' in copied and 'svg' not in copied
            page.select_option('#guideMethod','mcp')
            page.click('#guideCopy')
            page.wait_for_function("() => window.copied===document.querySelector('#guidePrompt').textContent")
            copied=page.evaluate('window.copied')
            assert 'panorama_task' in copied and str(home) not in copied
            page.click('[data-mode=finish]')
            assert 'panorama_interrupt' in page.inner_text('#guidePrompt')
            click('close')
            click('go:home')
            click('resolve:'+str(gap['anchor']))
            fill('note','已核对，保留执行权限。')
            submit()
            saved()
            assert not store.state('demo')['reminders']
            click('go:connect')
            wait('#snippet:has-text("mcp_servers.panorama")')
            assert '--write' not in page.inner_text('#snippet')
            start_rev=store.state('demo')['rev']
            click('selfCheck')
            wait('#localCheck b')
            assert 'panorama_queue' in page.text_content('#localCheck')
            assert 'panorama_queue' in page.text_content('#verifyPrompt')
            page.check('[name=includeMemory]')
            click('selfCheck')
            wait('#localCheck b')
            assert 'panorama_handoff' in page.text_content('#localCheck')
            assert '--handoff' in page.text_content('#snippet')
            page.uncheck('[name=includeMemory]')
            for width in (390, 2504, 1440):
                page.set_viewport_size(dict(width=width, height=960))
                for name in ("includeMap", "includeMemory"):
                    assert page.locator(f'#configForm [name={name}]').bounding_box()['width'] == 16
                assert page.locator('#memoryConsent').bounding_box()['height'] < 90
            page.check('[name=includeMap]')
            click('selfCheck')
            wait('#localCheck b')
            assert 'panorama_locate' in page.text_content('#localCheck')
            page.click('[data-host=dsh]')
            wait('#snippet:has-text("dsh-mcp-client")')
            page.select_option('#configForm [name=access]','write')
            assert page.locator('[data-a=copyConfig]').is_disabled()
            page.select_option('#configForm [name=scope]','T-001')
            assert page.locator('#memoryConsent').is_hidden() and not page.is_checked('[name=includeMemory]')
            fill('profile','fixture')
            page.click('#configForm button[type=submit]')
            wait('#snippet:has-text("--write")')
            wait('#scopeHint:has-text("'+a+'")')
            click('selfCheck')
            wait('#localCheck b')
            assert 'panorama_claim' in page.text_content('#localCheck')
            assert 'panorama_task' in page.text_content('#verifyPrompt')
            assert store.state('demo')['rev']==start_rev
            page.click('[data-host=json]')
            cfg=json.loads(page.inner_text('#snippet'))
            assert cfg['mcpServers']['panorama']['args'][-3:]==['--task','T-001','--write']
            assert token not in page.inner_text('body')
            page.select_option('#configForm [name=access]','read')
            assert '--write' not in page.inner_text('#snippet')
            click('go:tasks')
            wait('[data-a="task:T-001"]')
            click('task:T-001')
            click('mapTask:T-001')
            page.click('.mapBlank [data-map=refresh]')
            wait('#sourcePath:has-text("src/main.py")')
            assert page.url.endswith('#demo/map/T-001')
            page.reload()
            wait('#sourcePath:has-text("src/main.py")')
            page.locator('.mapNode[data-file="src/support.py"]').click()
            wait('#sourcePath:has-text("src/support.py")')
            wait('.checkCard:has-text("test_review.py")')
            page.click('[data-map=modules]')
            wait('.mapNode[data-module]')
            page.fill('#mapQuery','does_not_exist')
            wait('#mapDetail .empty')
            assert page.locator('.quickRoute').count()==0
            page.fill('#mapQuery','review')
            wait('.symbolLine.hit:has-text("review")')
            (root/'src/support.py').write_text('def revision(): return 2\n')
            page.reload()
            wait('.mapBlank')
            assert page.locator('#sourceTree').count()==0
            page.click('.mapBlank [data-map=refresh]')
            wait('#sourcePath')
            page.fill('#mapQuery','revision')
            wait('.symbolLine.hit:has-text("revision")')
            assert store.state('demo')['rev']==start_rev
            click('go:tasks')
            wait('[data-a="task:T-001"]')
            cp=call('run.interrupt','--task','T-001','--run',run,'--note','已实现','--checks','OK','--next','验收')
            sync()
            (root/'src/note.txt').write_text('user draft')
            click('task:T-001')
            click('task.grant:T-001')
            wait('#inspection:has-text("src/note.txt")')
            assert page.locator('dialog [type=submit]').is_disabled()
            click('task:T-001')
            click('task.recheck:T-001')
            wait('#inspection:has-text("src/note.txt")')
            fill('note','已复核')
            fill('checks','保留草稿')
            fill('next','验收')
            (root/'src/note.txt').write_text('newer draft')
            submit()
            wait('dialog .alert:has-text("再次变化")')
            click('inspect:T-001')
            wait('dialog form[data-reviewed]')
            submit()
            saved()
            cp=cli('context','T-001')['task']
            grant(b)
            context = cli('context','T-001',profile='next')
            assert context['checkpoints'][0]['next']=='验收'
            claim=call('run.claim','--task','T-001','--previous',run,'--checkpoint',cp['checkpoint'],profile='next')
            sync()
            click('task:T-001')
            click('transfer:T-001')
            wait('#hoCenter h2:has-text("T-001")')
            wait('.hoBody summary:has-text("历史检查点")')
            assert 'Fixture B' in page.inner_text('.hoFlow')
            click('go:tasks')
            click('task:T-001')
            page.locator('dialog .handoffs:not(.promptHelp) summary').click()
            wait('dialog details:has-text("保留草稿")')
            click('close')
            call('run.submit','--task','T-001','--run',claim['run'],'--note','完成','--checks','测试通过',profile='next')
            sync()
            click('task:T-001')
            click('task.accept:T-001')
            submit()
            saved()
            wait('main:has-text("已完成")')
            click('task:T-001')
            click('receipts:T-001')
            wait('.rcTitle:has-text("用户已验收")')
            assert page.locator('.rcRun').count()==2
            assert '跨工具接手' in page.locator('.rcRun').first.inner_text()
            assert '自报' not in page.locator('.rcRun').first.inner_text()
            click('go:resources')
            click('resource')
            fill('name','Reference')
            fill('location','https://example.org/?unsafe')
            submit()
            wait('dialog .alert:not(:empty)')
            fill('location','https://example.org/')
            submit()
            saved()
            wait('a[href="https://example.org/"]')
            click('filter:prod')
            assert page.locator('a[href="https://example.org/"]').count()==0
            click('go:home')
            wait('#quick')
            fill('title', 'draft')
            call('turn.record','--note','外部更新',profile='next')
            page.click('[value="task.queue"]')
            wait('#notice:has-text("更新")')
            sync()
            assert page.locator('#quick').input_value()=='draft'
            assert len(store.state('demo')['tasks'])==2
            click('go:library')
            wait('#kbQuery')
            notes=folder/'notes'
            notes.mkdir()
            (notes/'entry.md').write_text('Test concept <svg onload=alert(1)>')
            page.set_input_files('#kbTree',notes)
            wait('#kbBody pre')
            assert page.locator('#kbBody svg').count()==0
            page.fill('#kbQuery','concept')
            wait('.kbDoc small:has-text("concept")')
            page.select_option('#kbTask','T-001')
            page.click('#kbSave')
            wait('#kbSaved:not(:empty)')
            page.click('#kbGraph')
            wait('#nodeInfo:has-text("notes/entry.md")')
            assert page.locator('[data-to="task:T-001"]').count()==1
            first=page.evaluate("document.querySelector('#orbit').toDataURL()")
            page.click('[data-zoom="plus"]')
            assert first!=page.evaluate("document.querySelector('#orbit').toDataURL()")
            page.click('#openNode')
            wait('#kbBody pre')
            click('go:docs')
            wait('#docArticle')
            page.click('[data-tab="1"]')
            page.click('#docCopy')
            assert 'ARCHITECTURE.md' in page.evaluate('window.copied')
            page.click('#docRaw')
            wait('#docText')
            page.select_option('#docMode','both')
            wait('#docLang')
            page.click('#docSave')
            wait('#docFeedback:not(:empty)')
            assert (root/'ARCHITECTURE.zh-CN.md').exists()
            assert (root/'README.md').exists()
            page.click('#docPause')
            wait('#docFeedback:has-text("暂停")')
            click('go:doctor')
            wait('#dpDoctor')
            assert page.locator('[data-host=Codex] .dpTrace .lit').count()==1
            click('clientRules:claude')
            assert page.input_value('#guideHost')=='Claude Code'
            click('close')
            click('go:versions')
            wait('#vrTitle')
            wait('.vrEvent:has-text("Codex")')
            assert page.locator('.vrEvent:has-text("T-001")').count()>0
            assert not page.locator('.vrEvent:has-text("T-002")').count()
            page.click('#vrSave')
            page.fill('#vrName','D01')
            page.fill('#vrLabel','Baseline <svg onload=alert(1)>')
            page.click('#vrConfirm')
            wait('#vrTitle:has-text("D01")')
            assert not page.locator('#vrTitle svg').count()
            (root/'src/local.py').write_text('import sqlite3\nsqlite3.connect("db")')
            page.click('[data-version=""]')
            wait('#vrFiles:has-text("src/local.py")')
            wait('.vrDelta:has-text("SQLite")')
            page.click('#vrSave')
            assert page.input_value('#vrName')=='D02'
            page.fill('#vrLabel','SQLite')
            page.fill('#vrChecks','smoke result')
            (root/'src/local.py').write_text('import sqlite3\nsqlite3.connect("db")\n# newer version')
            page.click('#vrConfirm')
            wait('dialog .alert:has-text("已保留输入")')
            assert page.input_value('#vrChecks')=='smoke result'
            page.click('#vrConfirm')
            wait('#vrTitle:has-text("D02")')
            wait('.vrProof:has-text("smoke result")')
            page.click('#vrCopy')
            assert 'D01 → D02' in page.evaluate('window.copied')
            assert 'smoke result' in page.evaluate('window.copied')
            page.click('[data-version=""]')
            wait('#vrTitle:has-text("当前工作区")')
            page.select_option('#vrBase','D01')
            wait('[data-file="src/local.py"]')
            (root/'panorama-map.json').write_text(json.dumps({'version':1,'modules':[
                {'id':'check','name':'验证模块','en':'Testing flow','files':['src/local.py','src/support.py'],'focus':'revision'}
            ]}))
            cli('index')
            page.click('[data-file="src/local.py"]')
            wait('#sourcePath:has-text("src/local.py")')
            for label in ('验证模块','Testing flow'):
                page.fill('#mapQuery',label)
                wait('#sourcePath:has-text("src/support.py")')
                wait('.symbolLine.hit:has-text("revision")')
            cli('versions','save','--name','D03','--title','Map')
            click('go:handoff')
            wait('#hoModule')
            page.select_option('#hoModule','check')
            wait('.hoSource small:has-text("revision")')
            page.check('#hoInclude')
            assert 'D03' in page.inner_text('#hoPrompt')
            assert 'handoff --module check' in page.inner_text('#hoPrompt')
            rev=store.state('demo')['rev']
            cli('versions','save','--name','D04','--title','New milestone')
            page.click('#hoCopy')
            wait('#hoStatus:has-text("已刷新资料")')
            assert not page.is_checked('#hoInclude')
            assert store.state('demo')['rev']==rev
            page.check('#hoInclude')
            page.click('#hoCopy')
            wait('#hoStatus:has-text("已复制")')
            assert 'D04' in page.evaluate('window.copied')
            page.select_option('#hoMethod','mcp')
            assert not page.is_visible('#hoInclude')
            page.click('#hoCopy')
            wait('#hoStatus:has-text("已复制")')
            copied=page.evaluate('window.copied')
            assert 'panorama_handoff' in copied and 'D04' not in copied and str(home) not in copied
            page.click('.hoSource[data-ho-file="src/support.py"]')
            wait('#sourcePath:has-text("src/support.py")')
            for width in [390,820,1440]:
                page.set_viewport_size({'width':width,'height':915})
                for language in ['zh-CN','en']:
                    if page.locator('html').get_attribute('lang')!=language:
                        click('lang')
                    for view in ('tasks','team','log','projects','resources','connect','map','library','graph','docs','doctor','versions','handoff','receipts','home'):
                        page.goto(server.url+'/#demo/'+view)
                        page.locator(f'nav .sel[data-a="go:{view}"]').wait_for(state='attached')
                        if view=='map':
                            wait('#sourcePath')
                        if view=='library':
                            wait('#kbBody pre')
                        if view=='graph':
                            wait('#orbit')
                        if view=='docs':
                            wait('#docArticle')
                        if view=='versions':
                            wait('#vrTitle:has-text("D04")')
                        if view=='handoff':
                            wait('#hoCopy')
                        if view=='receipts':
                            wait('#rcScope')
                            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(view,width,language)
                            page.select_option('#rcScope','T-001')
                            wait('.rcRun')
                        if view=='doctor':
                            wait('#dpDoctor')
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(view,width,language)
                    page.goto(server.url+'/#demo/team')
                    page.locator('main [data-a="example"]').click()
                    page.locator('[data-case="2"]').click()
                    wait('.casePoint:has-text("Codex")')
                    assert page.evaluate("document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth")
                    click('close')
            click('new')
            fill('name','Another')
            fill('id','empty')
            activate(page,folder/'another-folder','dialog form[data-op=new] button[type=submit]')
            wait('h1:has-text("Another")')
            assert page.locator('#quick').input_value()==''
            assert store.state('empty')['tasks']==[]
            click('go:receipts')
            wait('#rcScope')
            assert page.locator('#rcScope option').count()==1
            assert 'T-001' not in page.inner_text('#rcCenter')
            click('go:handoff')
            wait('#hoTask')
            assert 'D04' not in page.inner_text('main')
            click('hoAdvanced')
            page.click('#guideCopy')
            page.wait_for_function("() => window.copied===document.querySelector('#guidePrompt').textContent")
            assert 'resume' in page.evaluate('window.copied')
            assert '接手' in page.inner_text('#guideCopy') or 'takeover' in page.inner_text('#guideCopy')
            click('close')
            click('go:versions')
            wait('#knowledgeHost h1')
            assert 'src/local.py' not in page.inner_text('main')
            click('go:map')
            wait('#sourceMap')
            assert 'src/support.py' not in page.inner_text('main')
            with patch('panorama.enable.choose_directory',return_value=str(notes)),patch('panorama.enable.desktop_shortcut',return_value='created'):
                click('new')
                page.click('dialog .dpExisting summary')
                click('enable:folder')
                wait('dialog [data-a="guide:start"]')
                click('guide:start')
                page.click('[data-mode=rules]')
                page.click('#guideInstall')
                wait('#guideReceipt:not([hidden])')
                assert (notes/'.codex/hooks.json').exists()
                assert (notes/'README.md').exists() and (notes/'ARCHITECTURE.md').exists()
            assert not errors, errors
            print('PASS Chrome: data migration, offline sample, first run, task collaboration reports, redacted reports, isolated relay, readiness, workflow, team suggestions, capabilities, studio, advisor, revisions, planning, receipts, rehearsal, handoff center, versions, docs, health, setup, hooks, guides, library, graph, CLI, reminders, MCP, source map, drift, review, handoff and acceptance. 18 projects, 285 layouts, 6 replays')
        except Exception:
            print('Page errors:', errors)
            print(page.locator('body').inner_text()[:800])
            raise
        finally:
            browser.close()
            server.shutdown()
            thread.join()


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
