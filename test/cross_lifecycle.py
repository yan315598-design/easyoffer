"""Audit stale profile selection across the open sidebar and an open resume editor."""
import argparse
from copy import deepcopy
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright, expect


def run(repo):
    sys.path.insert(0,str(repo.resolve()/'test'))
    from regression_support import EXT, demo_data
    data=demo_data()
    b=data['profiles'][0]
    b.update(id='b',name='测试乙简历')
    b['basicInfo']['fullName']='合成乙'
    a=deepcopy(b)
    a.update(id='a',name='测试甲简历')
    a['basicInfo']['fullName']='合成甲'
    data.update(profiles=[a,b],activeProfileId='b')
    data['settings']['aiEnabled']=False
    checks=[]
    def check(label,good,observed):
        print('PASS' if good else 'FAIL',label,observed,flush=True)
        checks.append(bool(good))
    with TemporaryDirectory() as tmp,sync_playwright() as pw:
        ctx=pw.chromium.launch_persistent_context(tmp,channel='chromium',headless=True,args=[
            f'--disable-extensions-except={EXT}',f'--load-extension={EXT}'])
        try:
            worker=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
            worker.evaluate('async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d})}',data)
            base=worker.url.split('/scripts/')[0]
            editor=ctx.pages[0]
            editor.goto(base+'/options/options.html#view-basic')
            expect(editor.locator('#railProfileName')).to_have_text('测试乙简历')
            form=ctx.new_page()
            form.route('https://example.test/**',lambda route:route.fulfill(content_type='text/html;charset=utf-8',
                body='<label>姓名<input type="text" id="who" autocomplete="name"></label>'))
            form.goto('https://example.test/lifecycle-form')
            panel=ctx.new_page()
            panel.goto(base+'/popup/popup.html')
            form.bring_to_front()
            expect(panel.locator('#selectedProfileName')).to_have_text('测试乙简历')
            def click(loc):loc.evaluate('b=>b.click()')
            def choose(name):
                click(panel.locator('#profileDropdownBtn'))
                click(panel.locator('#profileDropdownMenu button').filter(has_text=name))
            choose('测试甲简历')
            expect(panel.locator('#selectedProfileName')).to_have_text('测试甲简历')
            panel.wait_for_timeout(400)
            check('valid profile change persisted',worker.evaluate("async()=>(await chrome.storage.local.get('jobAutofillData')).jobAutofillData.activeProfileId")=='a','a')
            click(editor.locator('#deleteProfileBtn'))
            click(editor.locator('.btn-modal-confirm'))
            editor.wait_for_function("async()=>(await chrome.storage.local.get('jobAutofillData')).jobAutofillData.profiles.length===1")
            panel.wait_for_timeout(600)
            stale=panel.locator('#profileDropdownMenu button').filter(has_text='测试乙简历').count()
            check('removed inactive profile leaves the sidebar menu',stale==0,stale)
            if stale:
                choose('测试乙简历')
            panel.wait_for_timeout(400)
            active=worker.evaluate("async()=>(await chrome.storage.local.get('jobAutofillData')).jobAutofillData.activeProfileId")
            shown=panel.locator('#selectedProfileName').text_content()
            check('sidebar and saved active profile agree',shown=='测试甲简历' and active=='a',[active,shown])
            form.bring_to_front()
            expect(panel.locator('#pageStatus')).to_have_class('page-status is-ready')
            click(panel.locator('#incrementalFillBtn'))
            expect(form.locator('#who')).not_to_have_value('',timeout=8000)
            actual=form.locator('#who').input_value()
            check('only the surviving resume can fill the web form',actual=='合成甲',actual)
        finally:
            ctx.close()
    print(f'passed={sum(checks)} failed={len(checks)-sum(checks)}')
    return not all(checks)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--repo',required=True,type=Path)
    sys.exit(run(p.parse_args().repo))
