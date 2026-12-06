"""Offline end-to-end backup download, empty-install recovery, integrity and conflict checks."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def run(repo):
    ext = (repo / 'job-autofill-assistant').resolve()
    passed = 0
    def check(value):
        nonlocal passed
        assert value
        passed += 1

    with TemporaryDirectory() as temp, sync_playwright() as pw:
        base = Path(temp)
        def open_profile(name):
            ctx = pw.chromium.launch_persistent_context(base/name, channel='chromium', headless=True,
                args=[f'--disable-extensions-except={ext}', f'--load-extension={ext}'])
            ctx.set_offline(True)
            worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
            worker.evaluate('async()=>{await storageReady}')
            page = ctx.pages[0]
            page.goto(worker.url.split('/scripts/')[0] + '/options/options.html#settings-backup')
            expect(page.locator('#exportBackupBtn')).to_be_visible()
            return ctx, worker, page

        hashes = """async id=>{
          const p=(await storageManager.loadAll(false)).profiles.find(p=>p.id===id);
          return Promise.all(p.attachments.works.map(async ref=>{
            const file=await attachmentStore.get(ref.id);
            const bytes=await file.blob.arrayBuffer();
            return [ref.name,ref.type,ref.size,Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).join('.')];
          }))
        }"""
        src, sw, page = open_profile('source')
        try:
            pid = sw.evaluate("""async()=>{
              const p=await storageManager.getActiveProfile();
              for(let i=0;i<5;i++){
                const bytes=new Uint8Array(10*1024*1024).fill(65+i);
                bytes[0]=i;bytes[bytes.length-1]=255-i;
                const encoded=await attachmentStore.encode({name:'example-'+i+'.bin',blob:new Blob([bytes],{type:'application/octet-stream'})});
                await storageManager.saveAttachment(p.id,'works',encoded);
              }
              await storageManager.addSubmission({company:'测试公司',position:'测试岗位'});
              return p.id
            }""")
            expected = sw.evaluate(hashes, pid)
            page.locator('#exportBackupBtn').click()
            with page.expect_download(timeout=90000) as download:
                page.get_by_role('button',name='下载 JSON').click()
            filename = base/'complete.json'
            download.value.save_as(filename)
            check(filename.stat().st_size > 64*1024*1024)
        finally:
            src.close()

        dst, sw, page = open_profile('fresh')
        try:
            check(sw.evaluate("async()=>!(await attachmentStore.all()).length && !(await storageManager.getSubmissions()).length"))
            page.locator('#importBackupFile').set_input_files(filename)
            preview = page.locator('dialog[open]').filter(has_text='预览资料恢复')
            expect(preview).to_contain_text('5 个附件', timeout=90000)
            preview.get_by_role('button',name='确认导入').click()
            expect(page.locator('#toast')).to_contain_text('恢复完成',timeout=90000)
            check(sw.evaluate(hashes, pid) == expected)
            check(sw.evaluate("async()=>{const r=await storageManager.getSubmissions();const d=await chrome.storage.local.get('jobAutofillData');return r.length===1&&r[0].position==='测试岗位'&&!Object.hasOwn(d.jobAutofillData,'submissions')}"))
            check(sw.evaluate("async()=>!(await backupDirectory.access('readonly',s=>s.getAllKeys())).some(k=>String(k).startsWith('transfer:'))"))

            # An invalid later attachment must leave the entire existing profile intact.
            corrupt = {'profiles':[{'id':pid,'name':'损坏备份','attachments':{'works':[{
                'id':'bad','name':'bad.bin','type':'application/octet-stream','size':2}]}}],
                'settings':{},'attachmentContents':{'bad':{'name':'bad.bin','type':'application/octet-stream',
                'size':2,'dataUrl':'data:application/octet-stream;base64,QQ=='}}}
            result=page.evaluate("data=>sendMessage({action:'importData',data,options:{updateIds:[JSON.parse(data).profiles[0].id]}})",json.dumps(corrupt))
            check(not result['success'] and sw.evaluate(hashes,pid)==expected)
            item=corrupt['attachmentContents']['bad']
            item.update(dataUrl='data:application/octet-stream;base64,QUI=',sha256='0'*64)
            result=page.evaluate("data=>sendMessage({action:'previewBackup',data})",json.dumps(corrupt))
            check(not result['success'] and '内容校验' in result['error'])

            # Legacy inline resumes are real attachment files immediately after restore.
            legacy={'version':'1.0.0','profiles':[{'id':'old','name':'旧简历','basicInfo':{'phone':'10000'},
                'resumeFile':'data:text/plain;base64,YWJj','resumeFileName':'old.txt'}]}
            check(page.evaluate("data=>sendMessage({action:'importData',data})",json.dumps(legacy))['success'])
            partial={'profiles':[{'id':'old','basicInfo':{'email':'editor@example.test'}}]}
            check(page.evaluate("data=>sendMessage({action:'importData',data,options:{updateIds:['old']}})",json.dumps(partial))['success'])
            check(sw.evaluate("""async()=>{
              const p=(await storageManager.loadAll(false)).profiles.find(p=>p.id==='old');
              return p.basicInfo.phone==='10000' && p.basicInfo.email==='editor@example.test'
              && !p.resumeFile && (await storageManager.getAttachment('old',p.attachments.resume.id)).dataUrl==='data:text/plain;base64,YWJj'
            }"""))
            # Editing a stale scalar must preserve the first writer and report the conflict.
            edit = """async(args)=>sendMessage({action:'updateProfile',profileId:'old',
                changes:[{path:['basicInfo','phone'],before:'10000',value:args}]})"""
            check(page.evaluate(edit,'10001')['success'] and not page.evaluate(edit,'10002')['success']
                  and sw.evaluate("async()=>(await storageManager.loadAll(false)).profiles.find(p=>p.id==='old').basicInfo.phone")== '10001')
            check(not page.evaluate("()=>sendMessage({action:'setActiveProfile',profileId:'missing'})")['success'])
            sw.evaluate("""async()=>{
              await storageManager.updateProfile('old',{projects:[{id:'shared-entry',name:'初始项目'}]});
              await storageManager.setActiveProfile('old');
            }""")
            def project_editor():
                tab=dst.new_page()
                tab.goto(sw.url.split('/scripts/')[0]+'/options/options.html#section-projects')
                edit=tab.locator('#profileOverview [data-entry-id="shared-entry"] [data-edit-entry]').first
                edit.click()
                return tab
            a,b=project_editor(),project_editor()
            try:
                a.locator('.entry-draft .proj-name').fill('已保存的项目名')
                b.locator('.entry-draft .proj-name').fill('第二页的草稿')
                a.locator('[data-save-entry]').click()
                expect(a.locator('#toast')).to_contain_text('本条经历已保存')
                b.locator('[data-save-entry]').click()
                expect(b.locator('#toast')).to_contain_text('其他页面修改')
                check(b.locator('.entry-draft .proj-name').input_value()=='第二页的草稿' and
                      sw.evaluate("async()=>(await storageManager.getActiveProfile()).projects[0].name")=='已保存的项目名')
                check(a.evaluate("""()=>profileBaseline.stored.projects[0].name==='已保存的项目名'
                  && profileBaseline.form.projects[0].name==='已保存的项目名'"""))
                b.locator('[data-cancel-entry]').click()
            finally:
                a.close()
                b.close()

            # Changing only the endpoint also invalidates any old credential.
            result=sw.evaluate("""async()=>{
              await storageManager.updateSettings({aiProvider:'openai',aiApiUrl:'https://one.example.test/v1',aiApiKey:'dummy-old'});
              const backup=JSON.stringify({profiles:[{id:'old'}],settings:{aiProvider:'openai',aiApiUrl:'https://two.example.test/v1',aiApiKey:'dummy-backup'}});
              let blocked=false;try{await storageManager.importData(backup,{restoreApiKey:true})}catch{blocked=true}
              const unchanged=(await storageManager.getSettings()).aiApiKey==='dummy-old';
              await storageManager.importData(backup,{restoreSettings:true});
              return blocked && unchanged && !(await storageManager.getSettings()).aiApiKey;
            }""")
            check(result)
            check(sw.evaluate("""async()=>{
              await storageManager.updateSettings({aiProvider:'openai',aiApiUrl:'https://one.example.test/v1',aiApiKey:'fixture-local'});
              await storageManager.updateSettings({aiApiUrl:'https://two.example.test/v1',aiApiKey:'fixture-local'});
              return !(await storageManager.getSettings()).aiApiKey
            }"""))
            check(sw.evaluate("""async()=>{
              const d=await(await navigator.storage.getDirectory()).getDirectoryHandle('retention',{create:true});
              await d.getFileHandle('user-file.json',{create:true});
              for(let i=0;i<7;i++)await d.getFileHandle('easyoffer-2026-11-20T00-00-0'+i+'-000Z-aaaaaaaa.json',{create:true});
              await backupDirectory.setRetention(d,5);
              const n=await backupDirectory.trim(d,await backupDirectory.retention(d));
              const files=await backupDirectory.list(d);
              return n===2 && files.length===5 && files.at(-1).name.includes('02-000Z') && (await d.getFileHandle('user-file.json')).kind==='file'
            }"""))
            check(sw.evaluate("""async()=>{
              const d=(await chrome.storage.local.get('jobAutofillData')).jobAutofillData;
              await chrome.storage.local.remove('yanyuSubmissionsV1');
              await chrome.storage.local.set({jobAutofillData:{...d,submissions:[{id:'legacy-row'}]}});
              const save=storageManager.saveAll;
              storageManager.saveAll=async()=>{throw Error('simulated interrupted write')};
              try{await storageManager.initialize()}finally{storageManager.saveAll=save}
              const preserved=(await storageManager.getSubmissions())[0]?.id==='legacy-row';
              await storageManager.initialize();
              await storageManager.initialize();
              const first=await chrome.storage.local.get(['jobAutofillData','yanyuSubmissionsV1']);
              await chrome.storage.local.set({jobAutofillData:{...d,submissions:[{id:'stale-row'}]},yanyuSubmissionsV1:[]});
              await storageManager.initialize();
              const second=await chrome.storage.local.get(['jobAutofillData','yanyuSubmissionsV1']);
              return preserved && first.yanyuSubmissionsV1[0].id==='legacy-row' && !Object.hasOwn(first.jobAutofillData,'submissions') &&
                second.yanyuSubmissionsV1.length===0 && !Object.hasOwn(second.jobAutofillData,'submissions')
            }"""))
        finally:
            dst.close()
    print(f'passed={passed} failed=0')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1])
    run(parser.parse_args().repo)
