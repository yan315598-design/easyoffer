"""Exercise attachment ownership, parse review, date reconciliation and v1 certificate restore."""
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from regression_support import EXT, demo_data


def run():
    data = demo_data()
    a = data["profiles"][0]
    a["projects"] = [
        {"id": "shared", "name": "同名调研"},
        {"id": "dates", "name": "示例项目", "startDate": "2024-01", "endDate": "2024-12"},
        {"id": "legacy", "name": "旧记录", "startDate": "2024-10", "endDate": "2024-03"},
    ]
    a["certificates"] = [{"id": "cert-1", "name": "教师资格证", "issuer": "示例机构"}]
    a["attachments"] = {"resume": None, "works": []}
    data["profiles"].append({"id": "other", "name": "合成档案乙"})
    passed = 0

    def check(condition):
        nonlocal passed
        assert condition
        passed += 1

    def file(name, body=b"fixture"):
        return {"name": name, "mimeType": "text/plain", "buffer": body}

    def choose_month(page, selector, month):
        page.locator(".entry-draft " + selector + " + .date-picker button").click()
        calendar = page.locator("#resumeCalendar")
        calendar.locator("[data-view=months]").click()
        calendar.locator(f'[data-choice="{month}"]').click()
        calendar.get_by_role("button", name="仅保存年月").click()

    with TemporaryDirectory(prefix="easyoffer-profile-") as directory, sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(directory, channel="chromium", headless=True,
            viewport={"width": 1440, "height": 820}, args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
            worker.evaluate("async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d})}", data)
            url = worker.url.split("/scripts/")[0] + "/options/options.html#view-projects"
            p = context.pages[0]

            def profiles():
                return worker.evaluate("async()=> (await chrome.storage.local.get('jobAutofillData')).jobAutofillData.profiles")

            def project(key):
                return next(item for item in profiles()[0]["projects"] if item["id"] == key)

            def ready(page):
                page.goto(url)
                page.wait_for_function("()=>typeof currentProfile!=='undefined'&&currentProfile?.id&&editorDocumentId")

            ready(p)
            q = context.new_page()
            ready(q)
            p.locator("#aiResumeFile").set_input_files(file("A.txt"))
            p.wait_for_function("()=>selectedAiResumeFile?.name==='A.txt'")
            q.locator("#aiResumeFile").set_input_files(file("B.txt"))
            expect(q.locator("#aiFileStatus")).to_contain_text("未绑定")
            check(q.evaluate("selectedAiResumeFile===null") and profiles()[0]["attachments"]["resume"]["name"] == "A.txt")
            q.locator("#aiResumeFile").set_input_files(file("B.txt"))
            q.wait_for_function("()=>selectedAiResumeFile?.name==='B.txt'")
            p.wait_for_function("()=>selectedAiResumeFile===null")
            check(profiles()[0]["attachments"]["resume"]["name"] == "B.txt" and p.locator("#resumeFileName").inner_text()=="B.txt")

            # Build the file in Chromium so Playwright's own file transport limit is irrelevant.
            q.locator("#aiResumeFile").evaluate("""input => {
                const files = new DataTransfer();
                files.items.add(new File([new Uint8Array(49 * 1024 * 1024)], 'large.txt', {type:'text/plain'}));
                input.files = files.files;
                input.dispatchEvent(new Event('change', {bubbles:true}));
            }""")
            q.wait_for_function("()=>pendingAiResumeFile===null")
            persisted = profiles()[0]["attachments"]["resume"]["name"]
            selected = q.evaluate("selectedAiResumeFile?.name || null")
            if persisted == "B.txt":
                expect(q.locator("#aiFileStatus")).to_contain_text("未绑定")
                check(selected is None)
            else:
                expect(q.locator("#aiFileStatus")).to_contain_text("已绑定")
                check(persisted == selected == "large.txt")

            # Hold the first native file read, then switch through the UI before the second file starts.
            p.evaluate("""() => {
                const read = FileReader.prototype.readAsDataURL;
                FileReader.prototype.readAsDataURL = function(f) {
                    if(f.name === 'first.txt') {
                        window.releaseFile = () => read.call(this,f);
                        FileReader.prototype.readAsDataURL = read;
                    } else read.call(this,f);
                };
            }""")
            p.locator('input[aria-label="上传作品附件"]').set_input_files([file("first.txt"),file("second.txt")])
            p.locator("#navProfileDropdownMenu .nav-dropdown-item", has_text="合成档案乙").click()
            p.wait_for_function("()=>activeProfileId==='other'")
            p.evaluate("releaseFile()")
            p.wait_for_function("()=>allProfiles.flatMap(row=>row.attachments?.works||[]).length===2")
            stored = profiles()
            batch = [[f["name"] for f in profile["attachments"]["works"]] for profile in stored]
            assert batch == [["first.txt", "second.txt"], []], batch
            passed += 1
            p.locator("#navProfileDropdownMenu .nav-dropdown-item", has_text=a["name"]).click()
            p.wait_for_function("id=>activeProfileId===id", arg=a["id"])

            # The mock is the model output. All transformations, dialogs, writes and reloads are real.
            p.evaluate("""()=>{window.review=reviewParsedResume(resumeParser.validateAndCleanData({
                projects:[{name:'同名调研',organization:'甲单位',responsibilities:'甲组'},
                          {name:'同名调研',organization:'乙单位',responsibilities:'乙组'}]}))}""")
            preview = p.locator("dialog.resume-parse-review")
            items = preview.locator("input")
            check(items.count()==2 and not items.nth(0).is_checked() and not items.nth(1).is_checked())
            for checkbox in items.all():
                checkbox.check()
            preview.locator("[data-apply-parsed]").click()
            check(p.evaluate("async()=>await window.review && await saveProfile({silent:true})"))
            saved = [row for row in profiles()[0]["projects"] if row["name"]=="同名调研"]
            check(len({r["id"] for r in saved})==3 and
                  {(r.get("organization",""),r.get("responsibilities","")) for r in saved}=={("",""),("甲单位","甲组"),("乙单位","乙组")})

            p.evaluate("""()=>{window.review=reviewParsedResume(resumeParser.validateAndCleanData({
                projects:[{name:'示例项目',endDate:'2023-03',responsibilities:'核对样例'}]}))}""")
            preview.locator("label").filter(has_text="2023-03").locator("input").check()
            preview.locator("[data-apply-parsed]").click()
            expect(preview.locator("[role=alert]")).to_contain_text("2024-01 至 2023-03")
            check(project("dates")["endDate"]=="2024-12")
            preview.locator("label").filter(has_text="2023-03").locator("input").uncheck()
            preview.locator("[data-apply-parsed]").click()
            check(p.evaluate("async()=>await window.review && await saveProfile({silent:true})")
                  and project("dates")["responsibilities"]=="核对样例")

            for page in [p,q]:
                page.locator('[data-entry-id="dates"] [data-edit-entry]').click()
            choose_month(p,".proj-start",10)
            choose_month(q,".proj-end",3)
            p.locator("[data-save-entry]").click()
            p.wait_for_function("()=>!entryDraft")
            q.locator("[data-save-entry]").click()
            expect(q.locator("#toast")).to_contain_text("结束时间不能早于开始时间")
            check(project("dates")["endDate"]=="2024-12" and q.locator(".entry-draft .proj-end").input_value()=="2024-03")
            choose_month(q,".proj-end",11)
            q.locator("[data-save-entry]").click()
            q.wait_for_function("()=>!entryDraft")
            check([project("dates")[key] for key in ("startDate","endDate")]==["2024-10","2024-11"])

            q.evaluate("""()=>{const input=document.querySelector('#fullName');input.value='测试改名';
                input.dispatchEvent(new Event('input',{bubbles:true}));}""")
            q.locator('[data-entry-id="legacy"] [data-edit-entry]').click()
            choose_month(q,".proj-end",12)
            q.locator("[data-save-entry]").click()
            q.wait_for_function("()=>!entryDraft")
            check(project("legacy")["endDate"]=="2024-12" and profiles()[0]["basicInfo"]["fullName"]=="测试改名")

            restored = worker.evaluate("""async id=>{
                const backup=JSON.stringify({version:'1.0.0',settings:{},profiles:[
                    {id,certificates:['教师资格证','新证书']},{id:'new',certificates:['教师资格证']}]});
                const preview=await storageManager.previewBackup(backup);
                const result=await storageManager.importData(backup,{updateIds:[id]});
                const exported=JSON.parse(await storageManager.exportData({includeAttachments:false}));
                return {preview:preview.profiles.map(p=>p.conflict),result,certs:exported.profiles
                    .filter(p=>p.id===id||p.id==='new').map(p=>p.certificates)};
            }""", a["id"])
            updated, added = restored["certs"]
            check(restored["preview"]==[True,False] and restored["result"]["updated"]==1 and restored["result"]["added"]==1)
            check([c["name"] for c in updated]==["教师资格证","新证书"] and [c["name"] for c in added]==["教师资格证"]
                  and updated[0]["id"]=="cert-1" and updated[0]["issuer"]=="示例机构"
                  and all(not any(k.isdecimal() for k in c) for c in updated+added))
        finally:
            context.close()
    print(f"通过 {passed}，失败 0")


if __name__ == "__main__":
    run()
