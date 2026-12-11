"""Drive the real native side panel and inspect both its output and the job page."""
import argparse
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from audit_followup_submission import RANGE, EDUCATION
from regression_support import EXT, demo_data, start_server


FORM = """<!doctype html><meta charset=utf-8><title>网申填写复核 · 本地测试</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf2f7;color:#17243d;font:15px/1.45 system-ui,sans-serif}
main{max-width:880px;margin:24px auto;padding:0 22px}header,section{padding:18px 24px;margin:12px 0;border-radius:12px}
header{background:#263866;color:white}h1,h2,p{margin:0}h1{font-size:24px}h2{font-size:18px}
section{background:white;border:1px solid #d6deeb}label{display:block;margin:9px 0 0;font-weight:600}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:0 16px}input:not([type=checkbox]){width:100%;padding:7px 10px;
border:1px solid #bdc9db;border-radius:5px;background:#f8faff;font:inherit}
input:invalid{border-color:#b74441}.ant-picker-range{display:flex;gap:8px}ul{position:absolute;background:white;border:1px solid #bbb}
</style><main><header><h1>校招网申 · 表单复核</h1><p>本地演示使用虚构资料，不连接招聘网站</p></header>
<form><section><h2>基本信息</h2><div class=grid>
<label>性别<input id=gender role=combobox aria-expanded=false aria-controls=choices readonly></label>
<label>民族<input id=ethnicity role=combobox aria-expanded=false aria-controls=choices readonly></label>
<label>期望年薪（万元）<input id=salary></label><label>内推码<input id=code></label>
<label>内推人姓名<input id=referrer></label><label>邮箱<input id=mail type=email required value=abc></label>
</div><ul id=choices role=listbox hidden></ul></section>""" + RANGE + """
<section><h2>申请确认</h2><label><input type=checkbox id=consent required>我已核对上述资料，确认属实</label></section></form></main>
<script>for(const [id,choice] of [['gender','女'],['ethnicity','汉族']]){
 const field=document.getElementById(id), list=document.getElementById('choices');
 field.onclick=()=>{field.setAttribute('aria-expanded','true');list.hidden=false;
  const opt=document.createElement('li');opt.setAttribute('role','option');opt.textContent=choice;list.replaceChildren(opt);
  opt.onclick=()=>{field.value=choice;opt.setAttribute('aria-selected','true');field.setAttribute('aria-expanded','false');list.hidden=true};};
}</script>"""


def capture_panel(page, url, dest):
    session = page.context.new_cdp_session(page)
    target = next(t for t in session.send('Target.getTargets')['targetInfos'] if t['url'] == url)
    sid = session.send('Target.attachToTarget', {'targetId': target['targetId'], 'flatten': False})['sessionId']
    output = []
    def reply(event):
        if event.get('sessionId') == sid:
            message = json.loads(event['message'])
            if message.get('id') == 1:
                output.append(message)
    session.on('Target.receivedMessageFromTarget', reply)
    try:
        session.send('Target.sendMessageToTarget', {'sessionId':sid,'message':json.dumps(
            {'id':1,'method':'Page.captureScreenshot','params':{'format':'png'}})})
        for _ in range(80):
            if output:
                break
            page.wait_for_timeout(50)
        dest.write_bytes(base64.b64decode(output[0]['result']['data']))
    finally:
        session.detach()


def run(out):
    passed = 0
    def check(condition, description):
        nonlocal passed
        assert condition, description
        passed += 1

    server, origin = start_server()
    try:
        with TemporaryDirectory() as folder, sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(folder, channel="chromium", headless=True, no_viewport=True,
                args=["--window-size=1450,1050",f"--disable-extensions-except={EXT}",f"--load-extension={EXT}"])
            try:
                worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
                data = demo_data()
                profile = data['profiles'][0]
                profile['name'] = '本地核对用简历'
                profile['basicInfo'].update(gender='女',ethnicity='汉族',email='fixture@example.test')
                profile['jobIntention'] = dict(expectedSalary='240000',salaryUnit='元',salaryCurrency='人民币',
                    salaryPeriod='年薪',referralCode='DEMO-24')
                profile['education'] = EDUCATION['education']
                worker.evaluate('async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d})}',data)
                ext = worker.url.split('/scripts/')[0]
                job = ctx.pages[0]
                inspector = ctx.new_page()
                inspector.goto(ext+'/options/options.html')
                doc = "chrome.extension.getViews().find(v=>v.location.pathname==='/popup/popup.html')?.document"
                def wait(expr):
                    inspector.wait_for_function(f'()=>{{const d={doc};return d && ({expr})}}',timeout=17500)
                def panel(expr):
                    return inspector.evaluate(f'()=>{{const d={doc}; return ({expr})}}')
                job.bring_to_front()
                job.goto(ext+'/options/options.html')
                job.evaluate("""document.addEventListener('click',()=>chrome.windows.getCurrent(
                  w=>chrome.sidePanel.open({windowId:w.id})),{once:true})""")
                job.mouse.click(4,4)
                wait("d.readyState==='complete'")
                job.route('**/walkthrough',lambda r:r.fulfill(content_type='text/html;charset=utf-8',body=FORM))
                job.goto(origin+'/walkthrough')
                wait("d.querySelector('#pageStatus')?.classList.contains('is-ready')")
                panel("""d.querySelector('[data-sidebar-view="fill"]').click()""")
                panel("d.querySelector('#incrementalFillBtn').click()")
                wait("!d.querySelector('#fillResultCounts').hidden && d.querySelector('#sidebarDetails li')")
                job.wait_for_function("window.rolledBack === true")
                values = job.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('form input')].map(
                  e=>[e.id,e.type==='checkbox'?e.checked:e.value]))""")
                rows = panel("Array.from(d.querySelectorAll('#sidebarDetails li'),e=>e.innerText)")
                counts = panel("d.querySelector('#fillResultCounts').textContent")
                print(json.dumps({'values':values,'counts':counts,'pending':rows},ensure_ascii=False),flush=True)
                check((values['gender'],values['ethnicity'])==('女','汉族'), 'shared list')
                check(values['salary']=='24' and values['code']=='DEMO-24' and not values['referrer'], 'salary/referrer')
                check(values['mail']=='abc' and any('邮箱' in r and '保留' in r for r in rows),'invalid existing value')
                dates = [r for r in rows if '清空' in r or '回读' in r]
                check(not values['start'] and not values['end'] and len(dates)==2,'rolled-back dates')
                check(not values['consent'] and any('必填' in r and '本人' in r for r in rows),'manual confirmation')
                check(any('内推人' in r for r in rows),'unavailable referrer')
                check(not any('民族' in r or '性别' in r for r in rows),'matched list status')
                check('已填入 5' in counts and '需核对 5' in counts, 'counts match actual page')
                if out:
                    out.mkdir(parents=True,exist_ok=True)
                    job.screenshot(path=str(out/'easyoffer-followup-form.png'))
                    panel("d.querySelector('#fillResultCounts').scrollIntoView({block:'start'})")
                    job.wait_for_timeout(120)
                    capture_panel(inspector,ext+'/popup/popup.html',out/'easyoffer-followup-panel.png')
                panel("""Array.from(d.querySelectorAll('#sidebarDetails li')).find(e=>e.textContent.includes('本人确认'))
                  .querySelector('[data-operation="locate"]').click()""")
                expect(job.locator('#consent')).to_be_focused()
                check(not job.locator('#consent').is_checked(),'locate never toggles')
                job.locator('#salary').click()
                panel("""d.querySelector('[data-sidebar-view="quick"]').click()""")
                wait("d.querySelector('#quickCandidates .sidebar-value p')?.textContent==='24'")
                check(panel("d.querySelectorAll('#quickCandidates .sidebar-value').length") == 1, 'safe salary suggestion')
                job.locator('#mail').fill('reviewed@example.test')
                job.locator('#consent').check()
                panel("""d.querySelector('[data-sidebar-view="fill"]').click()""")
                panel("d.querySelector('#incrementalFillBtn').click()")
                wait("!d.querySelector('#fillResultCounts').hidden && d.querySelector('#fillResultCounts').textContent.includes('需核对 3')")
                check(job.locator('#mail').input_value() == 'reviewed@example.test' and job.locator('#consent').is_checked(),
                      'second pass preserves manual corrections')
                check(not panel("d.querySelector('#issueNotice').textContent || Array.from(d.querySelectorAll('#sidebarDetails li')).some(e=>/必填 · (邮箱|我已)/.test(e.textContent))"),
                      'corrected items leave the pending list')
                if out:
                    job.screenshot(path=str(out/'easyoffer-followup-form-reviewed.png'))
                    panel("d.querySelector('#sidebarDetails').scrollIntoView({block:'center'})")
                    job.wait_for_timeout(120)
                    capture_panel(inspector,ext+'/popup/popup.html',out/'easyoffer-followup-panel-reviewed.png')
                shared_form = """<meta charset=utf-8><form><div class="form-item">
                <label for="applicant">姓名</label><input id="applicant">
                <input id="contactPhone" placeholder="请输入手机号码">
                <input id="contactMail" placeholder="请输入联系邮箱">
                <input id="comment" placeholder="备注"></div></form>"""
                job.route('**/shared-labels', lambda route: route.fulfill(
                    content_type='text/html;charset=utf-8', body=shared_form))
                job.goto(origin + '/shared-labels')
                wait("d.querySelector('#pageStatus')?.classList.contains('is-ready')")
                panel("d.querySelector('#incrementalFillBtn').click()")
                expect(job.locator('#contactMail')).to_have_value(profile['basicInfo']['email'])
                wait("d.querySelector('#fillResultCounts').textContent.includes('已填入 3')")
                actual = job.locator('form input').evaluate_all('(fields) => fields.map(field => field.value)')
                check(actual == [profile['basicInfo']['fullName'], profile['basicInfo']['phone'],
                                 profile['basicInfo']['email'], ''], 'each shared-wrapper input keeps its own value')
            finally:
                ctx.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f'passed={passed} failed=0')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots',type=Path)
    run(parser.parse_args().screenshots)
