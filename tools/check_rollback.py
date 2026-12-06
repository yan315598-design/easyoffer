"""Test current backup files in a second, empty installation of the historical extension.

Run with Python, Playwright Chromium and Git installed:
    python tools/check_rollback.py
All fixture files and both browser profiles live in a temporary directory.
"""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


def installation(pw, extension, user_data):
    ctx = pw.chromium.launch_persistent_context(user_data, channel='chromium', headless=True,
        args=[f'--disable-extensions-except={extension}', f'--load-extension={extension}'])
    ctx.set_offline(True)
    try:
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
        worker.evaluate('async()=>{await storageReady}')
        page = ctx.pages[0]
        page.goto(worker.url.split('/scripts/')[0]+'/options/options.html#settings-backup')
        expect(page.locator('#exportBackupBtn')).to_be_visible()
        return ctx, worker, page
    except Exception:
        ctx.close()
        raise


def export_ui(page, target):
    page.locator('#exportBackupBtn').click()
    with page.expect_download(timeout=90000) as dl:
        page.get_by_role('button',name='下载 JSON').click()
    dl.value.save_as(target)


def check_rollback(repo, ref):
    passed = 0
    def check(ok, what):
        nonlocal passed
        if not ok:
            raise AssertionError(what)
        passed += 1
        print('PASS',what,flush=True)

    with TemporaryDirectory(prefix='easyoffer-rollback-') as tmp, sync_playwright() as pw:
        temp = Path(tmp)
        release = (repo/'job-autofill-assistant').resolve()
        sha = subprocess.check_output(['git','rev-parse','--verify',ref+'^{commit}'],cwd=repo,text=True).strip()
        archive = temp/'old.zip'
        subprocess.run(['git','archive','--format=zip','-o',str(archive),sha,'job-autofill-assistant'],cwd=repo,check=True)
        with ZipFile(archive) as zipped:
            zipped.extractall(temp/'old')
        small, large = temp/'small.json', temp/'large.json'
        ctx, worker, page = installation(pw,release,temp/'source')
        try:
            print('source',page.evaluate('chrome.runtime.getManifest().version_name'),flush=True)
            pid, row_id = worker.evaluate("""async()=>{
              const {id}=await storageManager.getActiveProfile();
              await storageManager.updateProfile(id,{name:'回退测试',basicInfo:{fullName:'样例同学',email:'rollback@example.test'}});
              await storageManager.saveAttachment(id,'resume',{name:'resume.txt',type:'text/plain',size:3,dataUrl:'data:text/plain;base64,YWJj'});
              const row=await storageManager.addSubmission({company:'示例公司',position:'岗位甲',status:'已投递'});
              return [id,row.id]
            }""")
            export_ui(page,small)
            check(0 < small.stat().st_size < 1024*1024,'small current release download')
            # Five separate synthetic attachments keep each input below the old message size.
            worker.evaluate("""async id=>{
              for(let i=0;i<5;i++){
                const blob=new Blob([new Uint8Array(10*1024*1024).fill(i+1)],{type:'application/octet-stream'});
                const file=await attachmentStore.encode({name:'example-'+i+'.bin',blob});
                await storageManager.saveAttachment(id,'works',file);
              }
            }""",pid)
            export_ui(page,large)
            check(large.stat().st_size > 64*1024*1024,'large current release download')
        finally:
            ctx.close()

        ctx, worker, page = installation(pw,temp/'old'/'job-autofill-assistant',temp/'old-empty')
        try:
            print('target',sha,page.evaluate('chrome.runtime.getManifest().version'),flush=True)
            check(worker.evaluate("""async id=>!(await storageManager.loadAll()).profiles.some(p=>p.id===id)
              && !(await attachmentStore.all()).length && !(await storageManager.getSubmissions()).length""",pid),'independent empty target')
            page.locator('#importBackupFile').set_input_files(small)
            dialog=page.locator('dialog[open]').filter(has_text='预览资料恢复')
            expect(dialog).to_contain_text('新增 1 份简历')
            dialog.get_by_role('button',name='确认导入').click()
            expect(page.locator('#toast')).to_contain_text('恢复完成',timeout=30000)
            snapshot = """async ([pid,rid])=>{
              const all=await storageManager.loadAll(),p=all.profiles.find(x=>x.id===pid);
              const row=(await storageManager.getSubmissions()).find(x=>x.id===rid);
              const file=await storageManager.getAttachment(pid,p.attachments.resume.id);
              return [p.id===all.activeProfileId,p.name,p.basicInfo.fullName,p.basicInfo.email,
                file.name,file.type,file.size,file.dataUrl,row.company,row.position,row.status,p.attachments.works.length]
            }"""
            expected=[True,'回退测试','样例同学','rollback@example.test','resume.txt','text/plain',3,
                      'data:text/plain;base64,YWJj','示例公司','岗位甲','已投递',0]
            check(worker.evaluate(snapshot,[pid,row_id]) == expected,'profile, exact attachment bytes and application record survive rollback')
            page.locator('#importBackupFile').set_input_files(large)
            expect(page.locator('#toast')).to_contain_text('导入失败',timeout=30000)
            error=page.locator('#toast').inner_text()
            print('large file bytes:',large.stat().st_size,'old preview:',error,flush=True)
            check('runtimesendmessage' in error.lower().replace('.','') and 'maximum' in error.lower() and
                  '64mib' in error.lower().replace(' ',''),'old runtime reports its 64 MiB message limit')
            check(page.locator('dialog[open]').count()==0 and worker.evaluate(snapshot,[pid,row_id]) == expected,
                  'rejected preview leaves restored records unchanged')
        finally:
            ctx.close()
    print(f'passed={passed} failed=0')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--ref',default='085ec8d')
    args=parser.parse_args()
    check_rollback(args.repo.resolve(),args.ref)
