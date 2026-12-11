"""Audit sidebar selection and row identity against a synthetic Chromium form."""
import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import expect, sync_playwright


FORM = '''<!doctype html><meta charset="utf-8"><form>
<label><span id="who">姓名</span><input id="person"></label>
<label>电子邮箱<input id="mail" type="email"></label>
<section data-profile-section="projects"><h2>项目经历</h2>
<div class="record-row"><label>项目名称<input id="project" value="模拟甲项目"></label>
<label>项目职责<textarea id="duty"></textarea></label>
<label>项目成果<textarea id="achievement"></textarea></label></div></section></form>'''


def run(repo):
    sys.path.insert(0, str(repo.resolve()/'test'))
    from regression_support import EXT, demo_data, start_server, CHROME_MOCK, read_content_assets
    checks = []
    def check(name, ok, actual):
        checks.append(bool(ok))
        print('PASS' if ok else 'FAIL', name, json.dumps(actual,ensure_ascii=False),flush=True)
    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        pw = stack.enter_context(sync_playwright())
        tmp = stack.enter_context(TemporaryDirectory())
        ctx = pw.chromium.launch_persistent_context(tmp,channel='chromium',headless=True,
            args=[f'--disable-extensions-except={EXT}',f'--load-extension={EXT}'])
        stack.callback(ctx.close)
        worker=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
        data=demo_data()
        data['settings']['aiEnabled']=False
        profile=data['profiles'][0]
        profile['basicInfo'].update(fullName='本人示例甲',email='audit@example.test',emergencyContact='他人示例乙')
        profile['projects']=[dict(id='p1',name='模拟甲项目',responsibilities='甲项目职责',achievements='甲项目成果')]
        worker.evaluate("async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d})}",data)
        job=ctx.pages[0]
        job.route('**/cross-fixture',lambda r:r.fulfill(content_type='text/html;charset=utf-8',body=FORM))
        url=origin+'/cross-fixture'
        job.goto(url)
        panel=ctx.new_page()
        panel.goto(worker.url.split('/scripts/')[0]+'/popup/popup.html')
        job.bring_to_front()
        target=panel.locator('#quickTarget strong')
        notice=panel.locator('#quickNotice')
        candidates=panel.locator('#quickCandidates')
        expect(panel.locator('#pageStatus')).to_have_class('page-status is-ready')
        click=lambda loc:loc.evaluate('el=>el.click()')
        click(panel.locator('[data-sidebar-view="quick"]'))
        def select(inp,label):
            job.locator(inp).click()
            expect(target).to_contain_text('· '+label)
        def write(label):
            click(candidates.get_by_role('button',name='填入'+label,exact=True).first)
        select('#person','姓名')
        write('姓名')
        expect(job.locator('#person')).to_have_value('本人示例甲')
        # The value is already visible. Click the next field before the earlier result arrives.
        job.locator('#mail').click()
        job.wait_for_timeout(1050)
        focus=job.evaluate('document.activeElement.id')
        sidebar_target=target.inner_text()
        panel.locator('#quickSearch').evaluate("el=>{el.value='电子邮箱';el.dispatchEvent(new Event('input',{bubbles:true}))}")
        click(panel.locator('#quickResults').get_by_role('button',name='填入电子邮箱',exact=True).first)
        expect(panel.locator('#quickBrowseNotice')).to_contain_text('已将', timeout=12000)
        actual=[job.locator('#person').input_value(),job.locator('#mail').input_value()]
        check('new trusted click during first write routes next explicit selection to correct field',
              actual==['本人示例甲','audit@example.test'],dict(focus=focus,panel=sidebar_target,final=actual,
              notice=panel.locator('#quickBrowseNotice').inner_text()))
        select('#mail','电子邮箱')
        write('电子邮箱')
        expect(notice).to_contain_text('已将', timeout=12000)
        check('new click after task settles is accepted',job.locator('#mail').input_value()=='audit@example.test',target.inner_text())
        def rename(label):
            job.locator('#who').evaluate('(el,label)=>el.textContent=label',label)
        for changed in ['现居住城市','紧急联系人姓名']:
            rename('姓名')
            job.locator('#person').evaluate("el=>el.value=''")
            select('#person','姓名')
            rename(changed)
            write('姓名')
            if changed=='现居住城市':
                expect(target).to_have_text('先选一个网页字段')
            else:
                expect(notice).not_to_be_empty()
            check('changed target label must reject prior person '+changed,not job.locator('#person').input_value(),
                  [job.locator('#person').input_value(),notice.inner_text()])
            select('#mail','电子邮箱')
        project=job.locator('#project')
        duty=job.locator('#duty')
        achievement=job.locator('#achievement')
        def reset_row():
            job.evaluate("()=>{project.value='模拟甲项目';duty.value='';achievement.value=''}")
            select('#mail','电子邮箱')
            select('#duty','项目职责')
        preview=candidates.get_by_role('button',name='预览整条')
        dialog=panel.locator('#quickEntryPreview')
        def do_row(modify):
            reset_row()
            click(preview)
            expect(dialog).to_be_visible()
            if modify:
                # A framework updates the existing row in place while the user reads the preview.
                project.evaluate("el=>{el.value='模拟乙项目';el.dispatchEvent(new Event('input',{bubbles:true}))}")
            click(dialog.locator('[value="write"]'))
            expect(notice).not_to_be_empty()
            return project.input_value(),duty.input_value(),achievement.input_value(),notice.inner_text()
        normal=do_row(False)
        check('unchanged row may receive approved content',normal[1:3]==('甲项目职责','甲项目成果'),normal)
        changed=do_row(True)
        check('row identity changed after preview must block write',changed[:3]==('模拟乙项目','',''),changed)
        # Independently challenge the region collector with a surviving stable ID outside the selection.
        sandbox=ctx.new_page()
        sandbox.route('https://fixture.example.test/**',lambda r:r.fulfill(content_type='text/html;charset=utf-8',
            body='<form style="padding:20px"><section id="first"><h2>甲项目</h2><label>项目职责<textarea id="a" name="duty"></textarea></label></section><section id="second" style="margin-top:180px"><h2>乙项目</h2><label>项目职责<textarea id="b" name="duty"></textarea></label></section></form>'))
        sandbox.add_init_script("window.__CAPYBARA_DEMO__={profiles:[],settings:{}};"+CHROME_MOCK)
        sandbox.goto('https://fixture.example.test/region')
        for file in read_content_assets()[1]:
            sandbox.add_script_tag(path=str(EXT/file))
        observed=sandbox.evaluate("""async()=>{const a=document.getElementById('a'),b=document.getElementById('b');
            const refs=collectRegionFields(a.getBoundingClientRect()).refs;const ids=refs.map(f=>f.id);
            const initial=resolveSmartFillField(refs[0])?.id;
            // Keep B outside the original bounds as well as outside the selected row identity.
            document.querySelector('#first').style.visibility='hidden';a.remove();
            const substitute=resolveSmartFillField(refs[0])?.id;
            const result=await runRegionFill(refs,0,'projects',{name:'模拟甲项目',responsibilities:'只属于甲'});
            return {ids,initial,substitute,b:b.value,filled:result?.filled};}""")
        check('region initial collector and stable original point to row A',observed['ids']==['a'] and observed['initial']=='a',observed)
        check('separate stable ID cannot become fallback after selected row removed',not observed.get('substitute') and not observed['b'],observed)
        # Cross-check tracker import. Keep the slash-date row and a space-separated ISO-like control.
        tracker=ctx.new_page()
        tracker.goto(worker.url.split('/scripts/')[0]+'/options/options.html#tracker')
        csv=('id,company,position,date,nextEventAt\r\nqa-iso,合成甲,实习,2031-09-05,2031-09-19 15:30'
             '\r\nqa-slash,合成乙,实习,2031/9/5,2031/9/19 15:30')
        tracker.locator('[data-file]').set_input_files(dict(name='regional.csv',mimeType='text/csv',buffer=csv.encode()))
        dlg=tracker.locator('dialog[open]')
        body=dlg.inner_text()
        expect(dlg).to_contain_text('2 条新记录')
        click(dlg.locator('[data-confirm]'))
        expect(dlg).to_have_count(0)
        key='qa-slash'
        def saved(id):
            return worker.evaluate("async id=>{const r=(await chrome.storage.local.get('yanyuSubmissionsV1')).yanyuSubmissionsV1.find(r=>r.id===id);return [r.date,r.nextEventAt]}",id)
        orig=saved(key)
        tracker.locator('[name=from]').fill('2031-09-05');tracker.locator('[name=to]').fill('2031-09-05')
        visible=tracker.locator('.tracker-results [data-edit]').evaluate_all('els=>els.map(el=>el.dataset.edit)')
        check('equivalent imported dates both match same calendar-day filter',{'qa-slash','qa-iso'}<=set(visible),visible)
        tracker.locator('[name=from]').fill('');tracker.locator('[name=to]').fill('')
        def show(id):
            click(tracker.locator('.tracker-results [data-edit="'+id+'"]').first)
            expect(dlg).to_be_visible()
            return [dlg.locator('[name='+n+']').input_value() for n in ['date','nextEventAt']]
        shown=show(key)
        click(dlg.locator('[data-close]'))
        expect(dlg).to_have_count(0)
        check('closing drawer without saving preserves source dates',saved(key)==orig,{'stored':orig,'shown':shown})
        for id in ('qa-iso','qa-slash'):
            shown=show(id)
            dlg.locator('[name=notes]').fill('仅编辑备注')
            click(dlg.locator('[type=submit]'))
            expect(dlg).to_have_count(0)
            after=saved(id)
            check(id+' note edit preserves actual calendar values',after==['2031-09-05','2031-09-19T15:30'],
                  {'preview':body,'shown':shown,'storedAfter':after})
    print(f'passed={sum(checks)} failed={len(checks)-sum(checks)}')
    return int(not all(checks))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,required=True)
    sys.exit(run(p.parse_args().repo))
