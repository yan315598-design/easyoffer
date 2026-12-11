"""Use the unpacked extension with local synthetic job forms and an isolated Chromium profile."""
import argparse
import copy
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, demo_data, start_server


CONTACT = """<title>合成产品岗位</title><form>
<label>姓名<input id="person"></label><label>电子邮箱<input id="email" type="email"></label></form>"""


def run(screenshots=None):
    passed = 0
    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        browser = stack.enter_context(sync_playwright())
        profile_dir = stack.enter_context(TemporaryDirectory())
        ctx = browser.chromium.launch_persistent_context(profile_dir, channel="chromium", headless=True,
            args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        stack.callback(ctx.close)
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
        data = demo_data()
        first = data["profiles"][0]
        first["name"] = "甲版"
        first["basicInfo"].update(fullName="示例甲", email="a@example.test", phone="13800000001")
        first["projects"] = [{"id":"a", "name":"甲项目", "responsibilities":"仅属甲的职责"},
                             {"id":"b", "name":"乙项目", "responsibilities":"仅属乙的职责"}]
        second = copy.deepcopy(first)
        second.update(id="profile-b", name="乙版")
        second["basicInfo"].update(fullName="示例乙", email="b@example.test")
        data["profiles"].append(second)
        data["settings"]["aiEnabled"] = False
        worker.evaluate("async data => { await storageReady; await chrome.storage.local.set({jobAutofillData:data}); }", data)
        job = ctx.pages[0]
        panel = ctx.new_page()
        panel.set_viewport_size({"width":395, "height":880})
        panel.goto(worker.url.split("/scripts/")[0] + "/popup/popup.html")
        bodies = {}
        ctx.route("**/quick-check-*", lambda route: route.fulfill(content_type="text/html;charset=utf-8",
            body="<meta charset=utf-8>" + bodies[route.request.url]))
        target = panel.locator("#quickTarget")
        candidates = panel.locator("#quickCandidates")
        notice = panel.locator("#quickNotice")
        feedback = panel.locator("#taskFeedback")
        undo = panel.locator("#sidebarUndo")

        def open_form(name, html, page=job):
            url = origin + "/quick-check-" + name
            bodies[url] = html
            page.bring_to_front()
            page.goto(url)
            expect(panel.locator("#pageStatus")).to_have_class("page-status is-ready")
            # A ready message from the preceding document can arrive during navigation.
            tab_id = worker.evaluate("async url => (await chrome.tabs.query({})).find(t=>t.url===url).id", url)
            panel.wait_for_function("tab => Sidebar.isCurrentPage(tab)", arg={"id":tab_id, "url":url})

        def select_view(view):
            panel.locator(f'[data-sidebar-view="{view}"]').evaluate("el=>el.click()")

        def press(locator):
            # Keep the simulated job tab active while invoking the actual side-panel button.
            expect(locator).to_be_enabled()
            locator.evaluate("el=>el.click()")

        def capture(name):
            if screenshots:
                screenshots.mkdir(parents=True, exist_ok=True)
                panel.screenshot(path=screenshots / (name + "-sidebar.png"))
                job.screenshot(path=screenshots / (name + "-form.png"))

        def switch_profile(name):
            press(panel.locator("#profileDropdownBtn"))
            press(panel.get_by_role("button", name=name, exact=True))
            expect(panel.locator("#selectedProfileName")).to_have_text(name)

        for whole, change, label in [(False, True, "项目名"), (True, True, "项目名"),
                                      (False, True, "项目名称"), (False, False, "项目名")]:
            form = f"""<form><section data-profile-section="projects"><h2>项目经历</h2>
            <div class="record-row"><label>{label}<input id="project" value="甲项目"></label>
            <label>项目职责<textarea id="duty"></textarea></label></div></section></form>"""
            open_form("project-" + str(passed), form)
            select_view("quick")
            job.locator("#duty").click()
            expect(target).to_contain_text("项目职责")
            group = candidates.locator(".sidebar-record").filter(has_text="甲项目")
            if whole:
                press(group.get_by_role("button", name="预览整条"))
                expect(panel.locator("#quickEntryPreview")).to_be_visible()
            if change:
                job.locator("#project").evaluate("el=>{el.value='乙项目';el.dispatchEvent(new Event('input',{bubbles:true}))}")
            if whole:
                press(panel.locator('#quickEntryPreview [value="write"]'))
            else:
                press(group.get_by_role("button", name="填入项目职责"))
            if change:
                expect(notice).to_contain_text("已变化")
                expect(job.locator("#duty")).to_be_empty()
                if not whole and label == "项目名":
                    capture("project-change")
            else:
                expect(notice).to_contain_text("正在核对")
                expect(job.locator("#duty")).to_have_value("仅属甲的职责")
            passed += 1

        for change in [True, False]:
            open_form("legend-" + str(change), """<fieldset><legend>本人基本信息</legend>
                <label>联系电话<input type=tel id="phone"></label></fieldset>""")
            select_view("quick")
            job.locator("#phone").click()
            expect(candidates).to_contain_text("13800000001")
            if change:
                job.locator("legend").evaluate("el=>el.textContent='紧急联系人'")
            press(candidates.get_by_role("button", name="填入手机号"))
            if change:
                expect(notice).to_contain_text("已变化")
                expect(job.locator("#phone")).to_be_empty()
                capture("contact-change")
                job.locator("#phone").click()
                expect(candidates.get_by_role("button", name="填入手机号", exact=True)).to_have_count(0)
                press(candidates.get_by_role("button", name="填入紧急联系人 · 电话", exact=True))
                expect(job.locator("#phone")).to_have_value(first["basicInfo"]["emergencyPhone"])
            else:
                expect(notice).to_contain_text("正在核对")
                expect(job.locator("#phone")).to_have_value("13800000001")
            passed += 1

        reset = """<script>person.addEventListener('input', e => {
            const input=e.target; setTimeout(()=>input.value='',1350); }, {once:true});</script>"""
        for mode in ["quick-reset", "auto-reset", "quick-stable", "quick-edit"]:
            open_form(mode, CONTACT + (reset if mode.endswith("reset") else ""))
            if mode == "auto-reset":
                select_view("fill")
                press(panel.locator("#incrementalFillBtn"))
                expect(panel.locator("#fillResultCounts")).to_contain_text("已填入 1 · 原值无需修改 0 · 需核对 1")
                expect(job.locator("#person")).to_be_empty()
                expect(job.locator("#email")).to_have_value("a@example.test")
                capture("incremental-rollback")
            else:
                select_view("quick")
                job.locator("#person").click()
                press(candidates.get_by_role("button", name="填入姓名", exact=True))
                expect(notice).to_contain_text("正在核对")
                expect(notice).not_to_contain_text("已将")
                learn = notice.get_by_role("button", name="在本站记住此关联")
                expect(learn).to_be_disabled()
                if mode == "quick-reset":
                    expect(notice).to_contain_text("网页没有保留")
                    expect(learn).to_have_count(0)
                    expect(job.locator("#person")).to_be_empty()
                    assert not panel.evaluate("localStorage.getItem('easyoffer.quickMapping.v1')")
                    capture("quick-rollback")
                elif mode == "quick-edit":
                    job.locator("#person").fill("手工修正")
                    expect(notice).to_contain_text("手动修改")
                    expect(learn).to_have_count(0)
                    expect(job.locator("#person")).to_have_value("手工修正")
                else:
                    expect(learn).to_be_enabled(timeout=12000)
                    expect(notice).to_contain_text("已将")
                    expect(job.locator("#person")).to_have_value("示例甲")
                    press(learn)
                    expect(candidates).to_contain_text("本站记住的资料字段")
                    assert panel.evaluate("JSON.parse(localStorage.getItem('easyoffer.quickMapping.v1')).length") == 1
                    press(candidates.get_by_role("button", name="忘记此关联"))
            passed += 1

        for repeat in [True, False]:
            open_form("undo-" + str(repeat), CONTACT)
            select_view("fill")
            press(panel.locator("#incrementalFillBtn"))
            expect(feedback).to_contain_text("已填入 2")
            job.locator("#email").fill("manual@example.test")
            if repeat:
                press(panel.locator("#incrementalFillBtn"))
                expect(feedback).to_contain_text("没有新增填入")
            expect(undo).to_be_visible()
            press(undo)
            expect(feedback).to_contain_text("已恢复 1 个文本字段")
            expect(job.locator("#email")).to_have_value("manual@example.test")
            expect(job.locator("#person")).to_be_empty()
            if repeat:
                capture("repeat-undo")
            passed += 1

        for flow, switch in [("quick", True), ("fill", True), ("quick", False)]:
            open_form("source-" + flow + str(switch), CONTACT)
            if panel.locator("#selectedProfileName").inner_text() != "甲版":
                switch_profile("甲版")
            select_view(flow)
            if flow == "quick":
                job.locator("#email").click()
                press(candidates.get_by_role("button", name="填入电子邮箱"))
                expect(notice).to_contain_text("正在核对")
            else:
                press(panel.locator("#incrementalFillBtn"))
                expect(feedback).to_contain_text("已填入 2")
            expect(job.locator("#email")).to_have_value("a@example.test")
            if switch:
                another = ctx.new_page()
                open_form("second-" + flow, CONTACT, another)
                switch_profile("乙版")
                job.bring_to_front()
                job.locator("#email").click()
                select_view("quick")
                expect(candidates).to_contain_text("b@example.test")
            select_view(flow)
            record = panel.locator("#captureJobBtn" if flow == "quick" else "#captureResultBtn")
            with ctx.expect_page() as created:
                press(record)
            draft = created.value
            chosen = draft.locator('dialog[open] [name="profileId"]')
            expect(chosen).to_have_value(first["id"])
            if screenshots and switch and flow == "quick":
                draft.screenshot(path=screenshots / "quick-draft-profile.png")
            draft.close()
            if switch:
                another.close()
            passed += 1
    print(f"通过 {passed}，失败 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    run(parser.parse_args().screenshots)
