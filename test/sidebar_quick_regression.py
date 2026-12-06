"""Exercise field suggestions and record browsing with a locally loaded extension."""
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, start_server
from regression_support import phoenix_trigger, CHINALIFE_CALENDAR
from regression_support import demo_data


def run():
    data = demo_data()
    profile = data["profiles"][0]
    data["settings"]["aiEnabled"] = False
    profile["basicInfo"].update(birthDate="2001-09-08", politicalStatus="团员",
                                leagueJoinDate="2016-06-01", partyJoinDate="2022-07-01")
    profile["familyMembers"] = [{"name": "家人", "birthDate": "1970-01-02"}]
    profile["projects"] = [
        {"id": "a", "name": "天眼文旅", "responsibilities": "调研景区服务需求",
         "description": "校园文旅实践", "achievements": "完成景区试点"},
        {"id": "b", "name": "风控系统", "responsibilities": "核对公告与问询函",
         "description": "监管数据分析", "achievements": "发布风险报告"},
    ]
    passed = 0
    server, origin = start_server()
    try:
        with TemporaryDirectory() as path, sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(path, channel="chromium", headless=True,
                args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
            try:
                worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
                worker.evaluate("async data => { await storageReady; await chrome.storage.local.set({jobAutofillData:data}); }", data)
                ext = worker.url.split("/scripts/")[0]
                job = context.pages[0]
                job.goto(origin + "/fixture")
                job.evaluate("""() => {
                    document.body.insertAdjacentHTML('afterbegin', '<section data-profile-section="projects"><h2>项目经历</h2>' +
                      '<div class="record-row"><label>项目名称<input id="qaName"></label>' +
                      '<label>项目职责<textarea id="qaDuty"></textarea></label>' +
                      '<label>项目成果<textarea id="qaResult"></textarea></label></div></section>' +
                      '<label>生日<input id="qaBorn" type="date"></label><label>房间号<input id="qaRoom"></label>');
                }""")
                panel = context.new_page()
                panel.set_viewport_size({"width": 390, "height": 820})
                panel.goto(ext + "/popup/popup.html")
                job.bring_to_front()
                results = panel.locator("#quickResults")
                expect(results.locator('[data-quick-module="项目经历"]')).to_be_visible()
                search = panel.locator("#quickSearch")
                suggestions = panel.locator("#quickCandidates")
                expect(panel.get_by_role("heading", name="按当前字段查找")).to_be_visible()
                expect(panel.get_by_role("heading", name="浏览其他资料")).to_be_visible()
                assert search.bounding_box()["y"] < 470
                passed += 1

                job.locator("#qaDuty").click()
                expect(suggestions.locator(".sidebar-record h2")).to_have_text(["项目经历 · 天眼文旅", "项目经历 · 风控系统"])
                expect(suggestions.locator(".sidebar-value h3")).to_have_text(["项目职责", "项目职责"])
                passed += 1
                suggestions.get_by_role("button", name="填入项目职责").last.click()
                expect(job.locator("#qaDuty")).to_have_value("核对公告与问询函")
                passed += 1

                job.locator("#qaName").fill("风控系统")
                job.locator("#qaDuty").click()
                expect(suggestions.locator(".sidebar-record h2").first).to_have_text("项目经历 · 风控系统")
                passed += 1
                search.fill("风控 职责")
                expect(results.locator(".sidebar-value h3")).to_have_text(["项目职责"])
                expect(results).to_contain_text("核对公告与问询函")
                passed += 1
                search.fill("风控")
                expect(results.locator(".sidebar-value")).to_have_count(1)
                results.get_by_role("button", name="项目经历 · 风控系统").click()
                expect(results.locator("details.sidebar-record[open] > summary")).to_have_text("风控系统")
                passed += 1
                panel.locator("#quickBrowse").click()
                results.locator('[data-quick-module="项目经历"]').click()
                expect(results.locator("details[open]")).to_have_count(0)
                results.get_by_text("天眼文旅", exact=True).click()
                job.locator("#qaResult").click()
                expanded = results.locator("details.sidebar-record[open]")
                expect(expanded.locator("> summary")).to_have_text("天眼文旅")
                expect(expanded.locator(".sidebar-value")).to_have_count(4)
                passed += 1
                panel.evaluate("""() => Object.defineProperty(navigator.clipboard,'writeText',{
                    configurable:true,value:async text => (window.testCopies ||= []).push(text)})""")
                expanded.get_by_role("button", name="复制项目职责").click()
                expanded.get_by_role("button", name="复制项目成果").click()
                assert panel.evaluate("window.testCopies") == ["调研景区服务需求", "完成景区试点"]
                expect(expanded.locator("> summary")).to_have_text("天眼文旅")
                passed += 1
                expect(suggestions.locator(".sidebar-value h3")).to_have_text(["项目成果", "项目成果"])
                passed += 1
                job.locator("#qaBorn").click()
                expect(suggestions.locator(".sidebar-value h3")).to_have_text(["出生日期"])
                expect(suggestions).to_contain_text("2001-09-08")
                suggestions.get_by_role("button", name="填入出生日期").click()
                expect(job.locator("#qaBorn")).to_have_value("2001-09-08")
                expect(panel.locator("#quickNotice")).to_contain_text("填入")
                expect(expanded.locator("> summary")).to_have_text("天眼文旅")
                passed += 1
                job.locator("#qaRoom").click()
                expect(suggestions).to_contain_text("当前简历没有匹配的资料")
                expect(panel.locator("#quickNotice")).to_be_empty()
                search.fill("生日")
                expect(results).to_contain_text("2001-09-08")
                results.get_by_role("button",name="填入出生日期").first.click()
                remember = panel.get_by_role("button", name="在本站记住此关联")
                expect(remember).to_be_visible()
                remember.click()
                expect(suggestions).to_contain_text("本站记住的资料字段")
                expect(suggestions).to_contain_text("2001-09-08")
                stored = panel.evaluate("JSON.parse(localStorage.getItem('easyoffer.quickMapping.v1'))")
                assert len(stored) == 1 and all(len(v) == 64 for v in stored[0].values())
                job.locator("#qaBorn").click()
                expect(suggestions).not_to_contain_text("本站记住的资料字段")
                job.locator("#qaRoom").click()
                suggestions.get_by_role("button", name="忘记此关联").click()
                expect(suggestions).not_to_contain_text("本站记住的资料字段")
                passed += 1
                search.fill("")
                expect(expanded.locator("> summary")).to_have_text("天眼文旅")
                passed += 1
                panel.get_by_role("button", name="自动填写", exact=True).click()
                expect(panel.locator("#fillBtn")).to_be_visible()
                panel.get_by_role("button", name="资料速查", exact=True).click()
                expect(search).to_be_visible()
                passed += 1
                job.evaluate("html => document.body.insertAdjacentHTML('afterbegin', html)",
                    '<section class="ux-standard-form"><div class="form-item--phoenix"><div class="form-item__title">党派</div>'
                    '<input id="qaParty" value="共青团员"></div><div class="form-item--phoenix">'
                    '<div class="form-item__title">加入党派时间</div>' + phoenix_trigger('eduPartyJoined') + '</div></section>')
                job.evaluate(CHINALIFE_CALENDAR)
                joined = job.locator("#eduPartyJoined")
                joined.click()
                expect(suggestions.locator(".sidebar-value h3")).to_have_text(["入团时间"])
                suggestions.get_by_role("button", name="填入入团时间").click()
                expect(joined).to_have_value("2016-06-01")
                passed += 1
                job.locator("#qaParty").fill("中共党员")
                joined.click()
                expect(suggestions).to_contain_text("当前简历没有匹配的资料")
                expect(suggestions.locator(".sidebar-value")).to_have_count(0)
                passed += 1
                panel.set_viewport_size({"width": 300, "height": 800})
                assert panel.evaluate("document.documentElement.scrollWidth === innerWidth")
                passed += 1
            finally:
                context.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f"通过 {passed}，失败 0")


if __name__ == "__main__":
    run()
