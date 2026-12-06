"""Black-box tracker/AI checks and a local content-script measurement, with synthetic records only."""
import argparse
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import expect, sync_playwright


def run(repo):
    sys.path.insert(0, str(repo.resolve() / 'test'))
    from regression_support import CHROME_MOCK, EXT, chrome_path, demo_data, read_content_assets, start_server
    from ai_privacy_cancel_regression import MOCK
    checks = []

    def check(name, good, evidence):
        checks.append(bool(good))
        print(('PASS' if good else 'FAIL'), name, evidence, flush=True)

    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        tmp = stack.enter_context(TemporaryDirectory())
        pw = stack.enter_context(sync_playwright())
        ctx = pw.chromium.launch_persistent_context(tmp, channel='chromium', headless=True,
                args=[f'--disable-extensions-except={EXT}', f'--load-extension={EXT}'])
        stack.callback(ctx.close)
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
        base = worker.url.split('/scripts/')[0]
        worker.evaluate(MOCK)
        data = demo_data()
        data['settings'].update(aiEnabled=True, aiSmartFill=True, aiApiKey='fixture-key', aiProvider='deepseek')
        data['profiles'][0]['commonAnswers'] = {'careerGoal':'希望提高分析能力'}
        original = dict(id='synthetic-42',company='示例单位',position='测试岗位',location='北京',
            status='面试中',interviewRound='待二面',nextEventAt='2031-09-19T17:30',confirmed=True,
            notes='会前准备',archived=False,history=[])
        worker.evaluate('async ([data, row])=>{await storageReady;await chrome.storage.local.set({jobAutofillData:data,yanyuSubmissionsV1:[row]})}', [data, original])
        tracker = ctx.pages[0]
        tracker.goto(base+'/options/options.html#tracker')
        fixture = dict(name='partial.csv', mimeType='text/csv',
            buffer='id,company,position,location\r\nsynthetic-42,示例单位,测试岗位,杭州'.encode())
        def import_file(replace):
            tracker.locator('[data-file]').set_input_files(fixture)
            dialog = tracker.locator('dialog[open]').filter(has_text='ID 冲突')
            expect(dialog).to_be_visible()
            if replace:
                dialog.locator('[data-replace]').check()
            dialog.locator('[data-confirm]').click()
            expect(dialog).to_have_count(0)
            return worker.evaluate("async ()=>(await chrome.storage.local.get('yanyuSubmissionsV1')).yanyuSubmissionsV1[0]")
        old = import_file(False)
        check('default skip protects original', all(old.get(k)==v for k,v in original.items()), old['status'])
        new = import_file(True)
        check('explicit location updated', new['location']=='杭州', new['location'])
        keys = ['status','interviewRound','nextEventAt','confirmed','notes']
        check('omitted columns preserved',all(new.get(k)==original[k] for k in keys), {k:new.get(k) for k in keys})

        form = ctx.new_page()
        first = '<title>职位</title><h1 class="job-title">品牌运营专员</h1><div class="company-name">示例甲公司</div>'
        question = '<title>在线申请</title><form><label>请介绍职业规划<textarea id="draft"></textarea></label></form>'
        third = '<h1 class="job-title">渠道分析师</h1><div class="company-name">示例丙公司</div>'
        def route_form(r):
            content = first if r.request.url.endswith('/alpha') else question + (third if r.request.url.endswith('/gamma') else '')
            r.fulfill(body='<!doctype html><meta charset="utf-8">'+content,content_type='text/html;charset=utf-8')
        form.route('**/jobs/*',route_form)
        form.goto(origin+'/jobs/alpha')
        form.wait_for_function("JSON.parse(sessionStorage.getItem('capybaraJobMeta')||'{}').position==='品牌运营专员'")
        check('first job detected',True,'品牌运营专员')
        panel = ctx.new_page()
        def request_draft(path):
            form.goto(origin+'/jobs/'+path)
            panel.goto(base+'/popup/popup.html')
            form.bring_to_front()
            expect(panel.locator('#pageStatus')).to_have_class('page-status is-ready')
            panel.locator('[data-sidebar-view="fill"]').evaluate('b=>b.click()')
            panel.locator('#aiFillBtn').evaluate('b=>b.click()')
            expect(form.locator('#draft')).to_have_value('新草稿，根据岗位方向整理计划。',timeout=15000)
            msgs = worker.evaluate("auditAI.requests.map(req=>req.at(-1).content)")
            return next((line for msg in reversed(msgs) for line in msg.splitlines() if '【应聘岗位】' in line),'')
        prompt = request_draft('beta')
        check('new job without metadata omits previous job in AI prompt',bool(prompt) and '示例甲公司' not in prompt and '品牌运营专员' not in prompt,prompt)
        prompt = request_draft('gamma')
        check('new job with own metadata uses its own company and role','示例丙公司' in prompt and '渠道分析师' in prompt,prompt)

        browser = pw.chromium.launch(executable_path=chrome_path(),headless=True)
        stack.callback(browser.close)
        reader = browser.new_page()
        reader.route('https://fixture.example.test/**',lambda r:r.fulfill(content_type='text/html;charset=utf-8',
            body='<title>阅读笔记</title><main><p id="stamp">阅读</p>'+'<em>示例文字</em>'*1800+'</main>'))
        reader.add_init_script('window.__CAPYBARA_DEMO__={profiles:[],settings:{}};'+CHROME_MOCK)
        reader.goto('https://fixture.example.test/notes')
        reader.evaluate('''()=>{window.passiveMessages=[];const send=chrome.runtime.sendMessage;
            chrome.runtime.sendMessage=(m,...a)=>{passiveMessages.push(m.action);return send.call(chrome.runtime,m,...a)};}''')
        for name in read_content_assets()[1]:
            reader.add_script_tag(path=str(EXT/name))
        reader.wait_for_timeout(3500)
        reader.evaluate("""()=>{const old=cacheJobMetaFromPage;window.metaCalls=0;
          cacheJobMetaFromPage=(...args)=>{window.metaCalls++;return old(...args)} }""")
        reader.wait_for_timeout(1200)
        check('quiet page stays idle after startup',reader.evaluate('metaCalls')==0,reader.evaluate('metaCalls'))
        reader.evaluate('window.metaCalls=0')
        for n in range(4):
            reader.locator('#stamp').evaluate('(el,n)=>el.textContent="阅读 "+n',n)
            reader.wait_for_timeout(750)
        requests=reader.evaluate('passiveMessages')
        check('ordinary page does not load profiles or credentials',not set(requests)&{'getAllProfiles','getActiveProfile','getSettings'},requests)
        calls = reader.evaluate('metaCalls')
        check('ordinary non-job updates avoid job metadata scans',calls==0,calls)
    print(f'passed={sum(checks)} failed={len(checks)-sum(checks)}')
    return int(not all(checks))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=Path, required=True)
    sys.exit(run(parser.parse_args().repo))
