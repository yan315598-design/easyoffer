"""Audit multi-editor saves and attachments in an isolated real Chromium profile."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from playwright.sync_api import expect, sync_playwright


def audit(repo):
    extension = (repo / "job-autofill-assistant").resolve()
    assert (extension / "manifest.json").is_file(), extension
    results = []

    def check(name, desired, actual):
        passed = actual == desired
        results.append(passed)
        print(name, "PASS" if passed else "FAIL", json.dumps(actual, ensure_ascii=False), flush=True)

    with TemporaryDirectory(prefix="easyoffer-data-audit-") as tmp, sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            tmp, channel="chromium", headless=True,
            args=[f"--load-extension={extension}", f"--disable-extensions-except={extension}"])
        try:
            worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
            origin = worker.url.split("/scripts/")[0]
            worker.evaluate("""async()=>{
              await storageReady;
              const data=await storageManager.loadAll(), first=data.profiles[0];
              first.id='audit-primary'; first.name='主测试简历';
              first.basicInfo.fullName='测试姓名';first.basicInfo.email='before@example.test';
              first.basicInfo.phone='13800000000';
              data.activeProfileId=first.id;
              data.profiles.push({...storageManager.getEmptyProfile(),id:'audit-spare',name:'备用测试简历'});
              await storageManager.saveAll(data);
            }""")

            def page_at(anchor):
                page = ctx.new_page()
                page.goto(origin + "/options/options.html#" + anchor)
                page.wait_for_function("currentProfile?.id==='audit-primary'")
                return page

            a, b = page_at("section-basic"), page_at("section-basic")
            def basic():
                return worker.evaluate("""async()=>{const d=await storageManager.loadAll();
                  const v=d.profiles.find(p=>p.id==='audit-primary').basicInfo;return [v.email,v.phone]}""")
            def persisted_field(page, key, value):
                index={"email":0,"phone":1}[key]
                deadline=monotonic()+7
                while basic()[index] != value:
                    if monotonic() >= deadline:
                        raise AssertionError(f"field did not persist: {key}")
                    page.wait_for_timeout(80)

            expect(a.locator("#email")).to_have_value("before@example.test")
            expect(b.locator("#email")).to_have_value("before@example.test")
            a.locator("#email").fill("new@example.test")
            persisted_field(a,"email","new@example.test")
            check("first independent save",["new@example.test","13800000000"],basic())
            b.locator("#phone").fill("13900000000")
            persisted_field(b,"phone","13900000000")
            check("another editor saves phone without reverting email",["new@example.test","13900000000"],basic())

            def message(page, data):
                return page.evaluate("x=>chrome.runtime.sendMessage(x)",data)
            def upload(page,kind,name,replace=None):
                return message(page,dict(action="saveAttachment",kind=kind,profileId="audit-primary",replaceId=replace,
                    file=dict(name=name,type="text/plain",size=4,dataUrl="data:text/plain;base64,VGVzdA==")))
            old=upload(a,"resume","old.txt")["attachments"]["resume"]
            old_work=upload(a,"works","old-work.txt")["attachments"]["works"][0]
            oldview=page_at("section-parser")
            delete=oldview.get_by_role("button",name="删除 old.txt",exact=True)
            expect(delete).to_be_visible()
            new=upload(a,"resume","new.txt",old["id"])["attachments"]["resume"]
            new_work=upload(a,"works","new-work.txt",old_work["id"])["attachments"]["works"][0]
            check("new attachment readable before stale delete",True,
                  message(a,dict(action="getAttachment",profileId="audit-primary",id=new["id"]))["success"])
            stale_work=oldview.get_by_role("button",name="删除 old-work.txt",exact=True)
            expect(stale_work).to_be_visible()
            delete.click()
            expect(delete).to_have_count(0)
            read=message(a,dict(action="getAttachment",profileId="audit-primary",id=new["id"]))
            blob_exists=worker.evaluate("async id=>Boolean(await attachmentStore.get(id))",new["id"])
            check("stale delete protects replacement reference and stored file",[True,True],[read["success"],blob_exists])
            message(a,dict(action="deleteAttachment",profileId="audit-primary",kind="works",id=old_work["id"]))
            check("stale works ID protects a replacement",True,
                  message(a,dict(action="getAttachment",profileId="audit-primary",id=new_work["id"]))["success"])

            stale=page_at("section-basic")
            expect(stale.locator("#email")).to_be_visible()
            deleted=message(a,dict(action="deleteProfile",profileId="audit-primary"))
            assert deleted["success"]
            stale.locator("#email").fill("stale@example.test")
            stale.locator("#saveBtn").click()
            expect(stale.locator("#toast")).to_be_visible()
            toast=stale.locator("#toast").inner_text()
            missing=worker.evaluate("async()=>(await storageManager.loadAll()).profiles.every(p=>p.id!=='audit-primary')")
            assert missing
            check("saving a removed resume must not announce success",False,"已保存" in toast)
            print("removed-profile notification",toast)

            # Directory handle belongs to this disposable extension profile only.
            worker.evaluate("""async()=>{
              const root=await navigator.storage.getDirectory();
              const dir=await root.getDirectoryHandle('audit-backup',{create:true});
              await backupDirectory.set(dir);
              await storageManager.saveAttachment('audit-spare','resume',{
                name:'fixture.bin',type:'application/octet-stream',size:262144,
                dataUrl:'data:application/octet-stream;base64,'+btoa('x'.repeat(262144))
              });
            }""")
            def snapshots():
                return worker.evaluate("""async()=>{const dir=await backupDirectory.get(), rows=[];
                  for await(const f of dir.values()) {
                    if(f.kind!=='file' || !backupDirectory.isSnapshot(f.name)) continue;
                    let blob;
                    try {blob=await f.getFile();} catch(error) {if(error.name==='NotFoundError') continue;throw error;}
                    if(!blob.size) continue;
                    const text=await blob.text(); let obj;
                    try {obj=JSON.parse(text)} catch {continue}
                    rows.push([blob.size,Object.values(obj.attachmentContents)[0]?.size]);
                  }
                  return rows}""")
            def wait_n(n):
                deadline=monotonic()+8
                while len(snapshots()) < n:
                    if monotonic() >= deadline: raise AssertionError("automatic snapshot missing")
                    a.wait_for_timeout(80)
            wait_n(1)
            for i in (1,2):
                resp=message(a,dict(action="updateProfile",profileId="audit-spare",updates={"basicInfo":{"city":f"示例城市{i}"}}))
                assert resp["success"]
                wait_n(i+1)
            rows=snapshots()
            check("all three edits produced complete attachment snapshots",True,len(rows)>=3 and all(r[1]==262144 for r in rows))
            print("auto snapshots after upload and two city edits (JSON bytes, unchanged attachment bytes)",
                  json.dumps(rows),flush=True)
        finally:
            ctx.close()
    print(f"passed={sum(results)} failed={len(results)-sum(results)}")
    return not all(results)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    raise SystemExit(audit(parser.parse_args().repo))
