"""Check restore transport and independence of application history and resume storage.

Runs only in an isolated temporary Chromium profile. No requests to external services.
"""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright, expect


def run(repo):
    sys.path.insert(0,str(repo.resolve() / 'test'))
    from regression_support import EXT
    results = []
    def check(label, ok, evidence):
        print(('PASS' if ok else 'FAIL'),label,json.dumps(evidence,ensure_ascii=False),flush=True)
        results.append(bool(ok))
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        ctx=pw.chromium.launch_persistent_context(tmp,channel='chromium',headless=True,
            args=[f'--disable-extensions-except={EXT}',f'--load-extension={EXT}'])
        try:
            ctx.set_offline(True)
            sw=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
            root=sw.url.split('/scripts/')[0]
            sw.evaluate('async()=>{await storageReady}')
            pid=sw.evaluate('async()=>(await storageManager.getActiveProfile()).id')
            page=ctx.pages[0]
            page.goto(root+'/options/options.html#settings-backup')
            expect(page.locator('#railProfileName')).to_have_text('默认资料')
            # Use two built-in provider identities. This is a configuration-only check,
            # with no model calls, no custom network endpoint and only a dummy credential.
            def restore_config(provider):
                backup=sw.evaluate("""async p=>{
                   await storageManager.updateSettings({aiProvider:p,aiEnabled:false,aiModel:'example-model',aiApiUrl:'',aiApiKey:'fixture-from-backup'});
                   const backup=await storageManager.exportData();
                   await storageManager.updateSettings({aiProvider:'deepseek',aiApiKey:'local-dummy-only'});
                   return backup}""",provider)
                assert 'aiApiKey' not in json.loads(backup)['settings']
                page.reload()
                expect(page.locator('#railProfileName')).to_have_text('默认资料')
                page.locator('#importBackupFile').set_input_files({
                    'name':'配置备份.json','mimeType':'application/json','buffer':backup.encode()})
                dialog=page.locator('dialog[open]').filter(has_text='预览资料恢复')
                dialog.get_by_label('恢复备份中的设置').check()
                dialog.get_by_role('button',name='确认导入').click()
                expect(page.locator('#toast')).to_contain_text('恢复完成')
                return sw.evaluate("""async()=>{const s=await storageManager.getSettings();
                    return {provider:s.aiProvider,retainedOld:s.aiApiKey==='local-dummy-only'}}""")
            same=restore_config('deepseek')
            check('same provider keeps its own local credential',same['provider']=='deepseek' and same['retainedOld'],same)
            cross=restore_config('openai')
            check('provider change from key-free backup never rebinds the other provider credential',
                  cross['provider']=='openai' and not cross['retainedOld'],cross)

            # Seed the same canonical collection written by a CSV import. Its values are ordinary,
            # independent application notes. Use deterministic ASCII to avoid encoding-size ambiguity.
            def seed(count):
                return sw.evaluate("""async n=>{const rows=Array.from({length:n},(_,i)=>({
                  id:'r'+i,company:'测试公司'+i,position:'产品实习',status:'已投递',
                  confirmed:true,archived:false,history:[],notes:('申请备注'+i+' ').padEnd(8200,'s')}));
                  await chrome.storage.local.set({yanyuSubmissionsV1:rows});
                  return chrome.storage.local.getBytesInUse('yanyuSubmissionsV1')}""",count)
            def persist(city):
                return page.evaluate("""async ([profileId,city])=>{const res=await chrome.runtime.sendMessage({
                  action:'updateProfile',profileId,updates:{basicInfo:{currentCity:city}}});
                  return {success:res.success,city:(await chrome.storage.local.get('jobAutofillData'))
                    .jobAutofillData.profiles.find(p=>p.id===profileId).basicInfo.currentCity,error:res.error||''}}""",[pid,city])
            amount=seed(8)
            baseline=persist('城市甲')
            check('small tracker allows edit',baseline['success'] and baseline['city']=='城市甲',baseline)
            amount=seed(690)
            sizes=sw.evaluate("""async()=>({shown:(await storageManager.getStorageInfo()).bytes,
                canonical:await chrome.storage.local.getBytesInUse('yanyuSubmissionsV1'),
                total:await chrome.storage.local.getBytesInUse(['jobAutofillData','yanyuSubmissionsV1']),
                quota:chrome.storage.local.QUOTA_BYTES})""")
            check('storage figure includes application history',sizes['shown']>=sizes['total'],sizes)
            assert sizes['total']<sizes['quota']
            large=persist('城市乙')
            check('single city edit works while canonical data fits quota',large['success'] and large['city']=='城市乙',large)
            # Return to small collection for the independent attachment tests.
            seed(1)
            assert persist('城市丙')['success']

            attach="""async ([id,n,bytes])=>{const s='A'.repeat(Math.ceil(bytes/3)*4);
              const file={name:'合成作品'+n+'.bin',size:s.length*3/4,type:'application/octet-stream',
                 dataUrl:'data:application/octet-stream;base64,'+s};
              const r=await chrome.runtime.sendMessage({action:'saveAttachment',profileId:id,kind:'works',file});
              return {ok:r.success,err:r.error||''}}"""
            def capture():
                return sw.evaluate("""async()=>{const json=await storageManager.exportData();
                  const dir=await navigator.storage.getDirectory(); const filename=await backupDirectory.write(dir,json);
                  return {filename,size:(await(await dir.getFileHandle(filename)).getFile()).size}}""")
            page.evaluate("window.showDirectoryPicker=()=>navigator.storage.getDirectory()")
            def preview(filename):
                page.get_by_role('button',name='从目录恢复').click()
                chooser=page.locator('dialog[open]').filter(has_text='选择本地快照')
                # Real directory picker replaced only by a temporary browser-private directory.
                # The rest (including reading the chosen File and sending it for preview) is production UI.
                for checkbox in chooser.get_by_role('checkbox').all():
                    checkbox.uncheck()
                chooser.get_by_label(filename,exact=True).check()
                chooser.get_by_role('button',name='预览',exact=True).click()
                page.wait_for_function("""()=>Array.from(document.querySelectorAll('dialog[open]'))
                   .some(d=>d.textContent.includes('预览资料恢复')) ||
                   document.querySelector('#toast')?.textContent.includes('导入失败')""")
                dialog=page.locator('dialog[open]').filter(has_text='预览资料恢复')
                if dialog.count():
                    msg=dialog.inner_text()
                    dialog.get_by_role('button',name='取消').click()
                    return {'ok':True,'message':msg[:160]}
                return {'ok':False,'error':page.locator('#toast').inner_text()}
            assert page.evaluate(attach,[pid,0,3072])['ok']
            small=capture(); small_res=preview(small['filename'])
            check('actual small snapshot can be previewed',small_res.get('ok') and '1 个附件' in small_res.get('message',''),small_res)
            for i in range(5):
                assert page.evaluate(attach,[pid,i+1,10*1024*1024])['ok']
            big=capture(); big_res=preview(big['filename'])
            check('actual multi-attachment snapshot can be previewed',big_res.get('ok') and '6 个附件' in big_res.get('message',''),
                {'fileBytes':big['size'],**big_res})
        finally:
            ctx.close()
    print('passed=%d failed=%d'%(sum(results),len(results)-sum(results)),flush=True)
    return int(not all(results))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--repo',type=Path,required=True)
    raise SystemExit(run(ap.parse_args().repo))
