"""Offline browser checks of partial resume parsing, provider selection, and spreadsheet dates."""
import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import expect, sync_playwright


def run(repo):
    sys.path.insert(0, str(repo.resolve() / 'test'))
    from regression_support import EXT, demo_data
    verdicts = []
    def check(label, condition, actual):
        verdicts.append(bool(condition))
        print('PASS' if condition else 'FAIL', label, actual, flush=True)
    data = demo_data()
    data['settings'].update(aiEnabled=True, aiProvider='deepseek', aiApiUrl='', aiApiKey='synthetic-offline-provider-key', aiModel='fixture-model')
    profile = data['profiles'][0]
    profile.update(projects=[dict(id='one',name='库存系统',responsibilities='人工核定职责'),
                             dict(id='two',name='渠道报表',responsibilities='维护报表')])
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        ctx=pw.chromium.launch_persistent_context(tmp,channel='chromium',headless=True,
                args=[f'--disable-extensions-except={EXT}',f'--load-extension={EXT}'])
        try:
            wk=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
            wk.evaluate("async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d,yanyuSubmissionsV1:[]})}",data)
            base=wk.url.split('/scripts/')[0]+'/options/options.html'
            p=ctx.pages[0]
            p.add_init_script("""window.fetch=async()=>new Response(JSON.stringify({data:[{id:'fixture-model'}]}));""")
            p.goto(base+'#section-parser')
            expect(p.locator('#railProfileName')).to_have_text(profile['name'])
            def projects():
                return wk.evaluate("async()=>(await chrome.storage.local.get('jobAutofillData')).jobAutofillData.profiles[0].projects.map(p=>[p.id,p.name,p.responsibilities])")
            check('both source projects exist',len(projects())==2,projects())
            p.evaluate("""()=>{resumeParser.chat=async()=>JSON.stringify({projects:[{name:'库存系统',description:'更新后的背景'}]});}""")
            p.locator('#resumeText').fill('项目经历：库存系统。仅补充库存系统项目的背景描述。')
            before=projects()
            p.locator('#parseTextBtn').click()
            preview=p.locator('dialog.resume-parse-review[open]')
            expect(preview).to_contain_text('更新后的背景')
            check('preview does not change stored projects', projects()==before,projects())
            preview.locator('[data-apply-parsed]').click()
            p.wait_for_function("""async()=> (await chrome.storage.local.get('jobAutofillData')).jobAutofillData.profiles[0].projects.some(p=>p.description==='更新后的背景')""")
            after=projects()
            check("original project IDs preserved", [p[0] for p in after]==["one","two"],after)
            check('returned background applied',any(x[1]=='库存系统' for x in after),after)
            check('manual facts and omitted projects survive partial parse',
                  any(x[1]=='渠道报表' for x in after) and any(x[1]=='库存系统' and x[2]=='人工核定职责' for x in after),after)
            p.evaluate('''()=>{resumeParser.chat=async()=>JSON.stringify({projects:[{name:'库存系统',responsibilities:'模型建议职责'}]})}''')
            p.locator('#parseTextBtn').click()
            conflict=p.locator('dialog.resume-parse-review[open]')
            row=conflict.locator('label').filter(has_text='模型建议职责')
            expect(row).to_contain_text('人工核定职责')
            check('conflicting manual content defaults to keep',not row.locator('input').is_checked(),row.inner_text())
            conflict.locator('[data-apply-parsed]').click()
            expect(conflict).to_have_count(0)
            check('unselected conflict leaves stored value intact',projects()==after,projects())
            p.locator('#parseTextBtn').click()
            conflict.locator('label').filter(has_text='模型建议职责').locator('input').check()
            conflict.locator('[data-apply-parsed]').click()
            p.wait_for_function('''async()=>(await chrome.storage.local.get('jobAutofillData')).jobAutofillData.profiles[0].projects[0].responsibilities==='模型建议职责' ''')
            check('only explicitly selected field changed',projects()==[['one','库存系统','模型建议职责'],after[1]],projects())
            p.evaluate("location.hash='#settings'")
            expect(p.locator('#page-settings')).to_be_visible()
            p.evaluate("""()=>{window.listProbes=[];let original=document.querySelector('#aiApiKey').value;
              resumeParser.listModels=async s=>{listProbes.push({provider:s.aiProvider,sameCredential:!!original && original===s.aiApiKey});return ['fixture-model'];};}""")
            p.locator('#refreshModelsBtn').click()
            p.wait_for_function("listProbes.some(x=>x.provider==='deepseek')")
            check('same-provider manual refresh has its own credential',p.evaluate("listProbes.some(x=>x.provider==='deepseek' && x.sameCredential)"),'deepseek')
            provider=p.locator('#aiProvider')
            box=p.locator('#aiProvider + .apple-custom-select-box')
            trigger=box.locator('button')
            initial=provider.input_value()
            trigger.focus()
            p.keyboard.press('Enter')
            p.keyboard.press('ArrowDown')
            p.keyboard.press('Enter')
            check('provider choice works from the keyboard',provider.input_value()!=initial,provider.input_value())
            if 'is-open' not in (box.get_attribute('class') or ''):
                trigger.click()
            box.locator('.apple-custom-select-option').get_by_text('OpenAI',exact=False).first.click()
            check('pointer can select a provider',provider.input_value()=='openai',provider.input_value())
            p.wait_for_function("async()=>(await chrome.storage.local.get('jobAutofillData')).jobAutofillData.settings.aiProvider==='openai'")
            p.wait_for_timeout(450)
            probes=p.evaluate("listProbes.filter(x=>x.provider==='openai')")
            check('switching provider does not reuse old credential',not any(x['sameCredential'] for x in probes),probes)
            p.evaluate("location.hash='#tracker'")
            csv=('id,company,position,date,nextEventAt\r\niso,标准示例,公开岗位,2031-09-05,2031-09-19T15:30'
                 '\r\nsheet,表格示例,公开岗位,2031/9/5,2031/9/19 15:30')
            p.locator('[data-file]').set_input_files(dict(name='dates.csv',mimeType='text/csv',buffer=csv.encode()))
            dialog=p.locator('dialog[open]')
            expect(dialog).to_contain_text('2 条新记录')
            dialog.locator('[data-confirm]').click()
            expect(dialog).to_have_count(0)
            for key in ('iso','sheet'):
                p.locator('.tracker-results [data-edit="'+key+'"]').first.click()
                expect(dialog).to_be_visible()
                shown=[dialog.locator('[name='+k+']').input_value() for k in ('date','nextEventAt')]
                dialog.locator('[name=notes]').fill('仅更新备注')
                dialog.locator('[type=submit]').click()
                expect(dialog).to_have_count(0)
                saved=wk.evaluate("async id=>{const r=(await chrome.storage.local.get('yanyuSubmissionsV1')).yanyuSubmissionsV1.find(r=>r.id===id);return [r.date,r.nextEventAt]}",key)
                check(key+' dates survive note-only edit after import',
                    shown==['2031-09-05','2031-09-19T15:30'] and saved==shown,{'shown':shown,'saved':saved})
        finally:
            ctx.close()
    print(f'passed={sum(verdicts)} failed={len(verdicts)-sum(verdicts)}')
    return not all(verdicts)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,required=True)
    sys.exit(run(parser.parse_args().repo))
