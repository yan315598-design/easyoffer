"""Exercise the result list and its guarded field actions in an isolated extension browser."""
import json
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, start_server
from regression_support import demo_data


FORM = """<!doctype html><meta charset="utf-8"><form>
<label>姓名<input id="name"></label>
<label>性别<select id="gender"><option value="">请选择</option><option>其他</option></select></label>
<label>内部校验序号<input id="case1"></label>
<label>内部校验序号<input id="case2" required></label>
</form>"""


def run():
    passed = 0
    server, origin = start_server()
    try:
        with TemporaryDirectory() as path, sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(path, channel="chromium", headless=True,
                args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
            try:
                worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
                data = demo_data()
                data["profiles"][0]["basicInfo"].update(fullName="专用测试姓名", gender="女")
                worker.evaluate("async data => {await storageReady; await chrome.storage.local.set({jobAutofillData:data});}", data)
                job = ctx.pages[0]
                job.route("**/fixture?private=secret-token", lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=FORM))
                job.goto(origin + "/fixture?private=secret-token")
                panel = ctx.new_page()
                panel.goto(worker.url.split("/scripts/")[0] + "/popup/popup.html")
                job.bring_to_front()
                click = lambda loc: loc.evaluate("(button) => button.click()")
                expect(panel.locator("#pageStatus")).to_have_class("page-status is-ready")
                click(panel.locator('[data-sidebar-view="fill"]'))
                click(panel.locator("#incrementalFillBtn"))
                rows = panel.locator("#sidebarDetails li")
                expect(rows.filter(has_text="内部校验序号")).to_have_count(2)
                expect(rows.first).to_contain_text("必填")
                passed += 1
                click(rows.first.locator('[data-operation="quick"]'))
                expect(panel.locator(".container")).to_have_attribute("data-view", "quick")
                expect(panel.locator("#quickTarget")).to_contain_text("内部校验序号")
                expect(job.locator("#case2")).to_be_focused()
                passed += 1
                click(panel.locator('[data-sidebar-view="fill"]'))
                click(panel.locator("#diagnosticPreview"))
                raw = panel.locator("#diagnosticDialog pre").inner_text()
                obj = json.loads(raw)
                assert obj["hostname"] and len(obj["fields"]) >= 3 and isinstance(obj["durationMs"], int)
                assert not any(item in raw for item in ("secret-token","内部校验序号","专用测试姓名","/fixture"))
                with panel.expect_download() as dl:
                    click(panel.locator("#diagnosticSave"))
                with open(dl.value.path(), encoding="utf-8") as handle:
                    assert handle.read() == raw
                click(panel.locator("#diagnosticDialog form button").first)
                passed += 1
                gender = rows.filter(has_text="性别")
                job.locator("#gender").evaluate("(select) => select.add(new Option('女', 'f'))")
                click(gender.locator('[data-operation="retry"]'))
                expect(job.locator("#gender")).to_have_value("f")
                expect(gender).to_have_count(0)
                expect(rows.filter(has_text="内部校验序号")).to_have_count(2)
                passed += 1
                job.locator("#case2").evaluate("input => input.replaceWith(input.cloneNode())")
                click(rows.first.locator('[data-operation="locate"]'))
                expect(panel.locator("#issueNotice")).to_contain_text("更换")
                passed += 1
                # A custom picker never displays its list. Skip the live attempt,
                # then verify that the following email still gets filled.
                job.locator("form").evaluate("""form => form.innerHTML =
                    '<div class="el-form-item"><label class="el-form-item__label" for="broken">性别</label>' +
                    '<div class="el-select"><input id="broken" readonly role="combobox"></div></div>' +
                    '<label>邮箱<input id="after" type="email"></label>'""")
                click(panel.locator("#incrementalFillBtn"))
                expect(panel.locator("#fillProgressText")).to_contain_text("性别")
                click(panel.locator("#sidebarSkip:enabled"))
                expect(panel.locator("#sidebarDetails li").filter(has_text="性别")).to_contain_text("已手动跳过")
                expect(job.locator("#after")).not_to_be_empty()
                expect(panel.locator("#fillResultCounts")).to_contain_text("手动跳过 1")
                passed += 1
            finally:
                ctx.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f"PASS {passed} FAIL 0")


if __name__ == "__main__":
    run()
