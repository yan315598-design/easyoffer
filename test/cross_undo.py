"""Local-only selected region, undo and focused-field tests using synthetic inputs."""
import argparse
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def audit(repo):
    sys.path.insert(0, str(repo.resolve() / 'test'))
    from regression_support import CHROME_MOCK, chrome_path, read_content_assets
    _, scripts, styles = read_content_assets()
    ext = repo / 'job-autofill-assistant'
    profile = {'name': '测试版', 'id':'p', 'basicInfo':{'fullName':'林示例','email':'lin@example.test'},
               'projects':[{'id':'alpha','name':'甲示例项目','role':'甲项目经理'}]}
    src = 'window.__CAPYBARA_DEMO__='+json.dumps({'activeProfileId':'p','profiles':[profile],'settings':{}})+';'+CHROME_MOCK
    src += ';window.handlers=[];chrome.runtime.onMessage.addListener=f=>handlers.push(f);'
    checks = []
    def record(name, ok, obs):
        checks.append(bool(ok))
        print('PASS' if ok else 'FAIL',name,json.dumps(obs,ensure_ascii=False),flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=chrome_path(),headless=True)
        ctx=browser.new_context(viewport={'width':1200,'height':800})
        page=ctx.new_page()
        page.add_init_script(src)
        html=''
        page.route('https://app.example.test/**',lambda r:r.fulfill(content_type='text/html;charset=utf-8',body=html))
        def open_page(slug, body):
            nonlocal html
            html='<meta charset=utf-8><style>article {width:580px;display:flex;align-items:center;gap:20px;padding:18px} input{height:28px} </style>'+body
            page.goto('https://app.example.test/'+slug)
            for s in styles: page.add_style_tag(path=ext/s)
            for s in scripts: page.add_script_tag(path=ext/s)
            page.wait_for_function("contentMainState.initDone")
            # This fixture invokes the same task API as an explicit sidebar action.
            # Merely opening an ordinary document must not preload the user's résumé.
            page.evaluate("""async()=>{currentActiveProfile=(await runtimeSend(
                {action:'getActiveProfile',forFilling:true},3000)).profile;}""")
        sample='<form><label>姓名<input id="who"></label><label>邮箱<input id="email" type="email"></label></form>'
        def run_undo(scenario):
            open_page('undo-'+scenario,sample)
            page.evaluate('''async ()=>{const r=await fillForm(currentActiveProfile,{mode:'incremental'});window.auditRun=lastFillUndo.id;}''')
            if scenario=='manual':
                page.locator('#who').fill('本人更新')
            if scenario=='deferred':
                page.locator('#who').evaluate("""el=>el.addEventListener('input',()=>{if(el.value==='')setTimeout(()=>el.value='林示例',60)})""")
            resp=page.evaluate('undoFillText(auditRun)')
            page.wait_for_timeout(300)
            value=page.locator('#who').input_value()
            other=page.locator('#email').input_value()
            if scenario=='manual':
                ok=value=='本人更新' and other=='' and resp['restored']==1 and resp['changed']==1 and resp['rejected']==0
            elif scenario=='deferred':
                ok=resp['restored']==(int(value=='')+int(other=='')) and resp['changed']==0 and resp['rejected']==1
            else: ok=value==other=='' and resp['restored']==2
            record('undo '+scenario,ok,[resp,value,other])
        for scenario in ('stable','manual','deferred'):run_undo(scenario)

        def check_late_result(manual):
            open_page('late-panel-'+str(manual),sample)
            page.evaluate("""()=>{contentMainState.sidePanelPorts.add({postMessage(){}});
                startSidePanelFill({requestId:'audit-late',url:location.href,profile:currentActiveProfile,mode:'incremental'});}""")
            page.wait_for_function("contentMainState.panelRun?.completion && !activeFillTask")
            if manual:
                page.locator('#who').fill('用户更新')
            else:
                page.locator('#who').evaluate("el=>el.value=''")
            page.wait_for_timeout(1500)
            seen=page.evaluate("""()=>({value:who.value,email:email.value, result:contentMainState.panelRun.completion})""")
            result=seen['result']
            ok=(seen['value']=='用户更新' and result['filledCount']==2) if manual else (
                seen['value']=='' and result['filledCount']==1 and result['reviewCount']==1 and
                any(item['reason']=='value_reset' for item in result['results']))
            record('late result preserves manual edit' if manual else 'late framework rollback updates panel',
                ok and seen['email']=='lin@example.test',[seen['value'],result['filledCount'],result['reviewCount']])
        check_late_result(False)
        check_late_result(True)

        cards='<form><section><h2>项目经历</h2>'+''.join(
            '<article id="row'+ix+'"><strong>'+ix+'项目</strong><label>担任角色<input name="role" id="role'+ix+'"></label></article>'
            for ix in ('A','B'))+'</section></form>'
        def try_region(case):
            open_page('region-'+case,cards)
            page.evaluate("startRegionFillFlow()")
            rect=page.locator('#roleA').bounding_box()
            page.mouse.move(rect['x']-2,rect['y']-2)
            page.mouse.down()
            page.mouse.move(rect['x']+rect['width']+2,rect['y']+rect['height']+2,steps=6)
            page.mouse.up()
            page.wait_for_function("regionFillState?.phase==='panel' && regionFillState.refs.length===1")
            initial=page.evaluate("regionFillState.refs.map(ref=>ref.el.id)")
            if case=='deleted':page.locator('#rowA').evaluate('row=>row.remove()')
            if case=='moved':page.locator('#rowA').evaluate("row=>row.style.marginTop='180px'")
            if case=='late-reset':
                page.locator('#roleA').evaluate("el=>el.addEventListener('input',()=>setTimeout(()=>el.value='',350))")
            # Same category and confirmation handlers as the dock UI.
            page.locator('[data-yy-region-cat="projects"]').click()
            page.locator('[data-yy-region-entry][data-cat="projects"]').first.click()
            page.locator('[data-yy-region-view-apply]').click()
            page.wait_for_function("!regionFillRunning && regionFillState===null")
            page.wait_for_timeout(650)
            obs=page.evaluate("""()=>({a:document.querySelector('#roleA')?.value??null,b:document.querySelector('#roleB').value,
                done:document.querySelector('#job-autofill-notification')?.textContent})""")
            stamp='选区填入完成：1/1'
            summary=obs.get('done') or ''
            ok = (obs['a']=='甲项目经理' and obs['b']=='' and stamp in summary) if case=='stable' else (obs['b']=='') if case=='deleted' else (obs['a']==obs['b']=='' and summary!='' and stamp not in summary)
            record('selected region '+case,ok,[initial,obs['a'],obs['b'],summary.split('选区填入完成：')[-1][:80]])
        for case in ('stable','deleted','moved','late-reset'):try_region(case)

        def quick_click(kind, fast, connected):
            open_page('quick-'+kind+str(fast),'<label>姓名<input id="who"></label><label>邮箱'+('<textarea id="other"></textarea>' if kind=='textarea' else '<input id="other" type="email">')+'</label>')
            if connected:
                page.evaluate("contentMainState.sidePanelPorts.add({postMessage(){}})")
            page.evaluate("other.addEventListener('pointerdown',e=>{window.kindWhenClicked=activeFillTask?.kind||'idle'})")
            page.locator('#who').click()
            page.evaluate("""()=>{const r={action:'sidePanelFillField',url:location.href,targetId:getFillTarget().id,value:'林示例'};
                window.reply=null; for (const f of handlers)f(r,{},ans=>window.reply=ans);}""")
            if fast:
                page.wait_for_function("activeFillTask?.kind==='quick-field'")
            else:
                page.wait_for_function("reply && !activeFillTask?.running")
            page.locator('#other').click()
            page.wait_for_function("reply && !activeFillTask?.running")
            seen=page.evaluate("({active:document.activeElement?.id,target:getFillTarget()?.el?.id,kindWhenClicked})")
            assert seen['kindWhenClicked']==('quick-field' if fast else 'idle'), seen
            record('quick second focus '+kind+' '+('during' if fast else 'after')+(' connected' if connected else ' disconnected'),seen['active']=='other' and seen['target']=='other',seen)
        quick_click('email',False,True)
        quick_click('email',True,False)
        quick_click('email',True,True)
        quick_click('textarea',True,True)
        browser.close()
    print(f'passed={sum(checks)} failed={len(checks)-sum(checks)}')
    return all(checks)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',required=True,type=Path)
    sys.exit(0 if audit(parser.parse_args().repo.resolve()) else 1)
