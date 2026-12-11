"""Exercise the real extension's homepage and linked workbench in isolated Chromium."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from regression_support import EXT, demo_data


def run(output=None):
    if output:
        output.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as profile, sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            profile, channel="chromium", headless=True, viewport={"width": 1440, "height": 900},
            args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
            worker.evaluate("async d => { await storageReady; await chrome.storage.local.set({jobAutofillData:d, yanyuSubmissionsV1:[]}); }", demo_data())
            page = context.pages[0]
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(worker.url.split("/scripts/")[0] + "/options/options.html")
            first = page.get_by_role("link", name="记录第一份申请", exact=False)
            expect(first).to_be_visible()
            expect(page.locator("#home-count")).to_have_text("0 个岗位")
            expect(page.locator(".home-stage")).to_have_count(0)
            if output:
                page.screenshot(path=output / "easyoffer-home-empty.png")
            first.click()
            expect(page.get_by_role("dialog", name="添加申请")).to_be_visible()
            page.get_by_role("button", name="关闭", exact=True).click()
            page.get_by_role("link", name="首页", exact=True).click()

            tomorrow = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=30)
            later = tomorrow + timedelta(days=2)
            rows = [
                {"id": "a", "company": "云岚科技", "position": "产品运营实习生", "status": "待一面", "confirmed": True, "nextEventAt": tomorrow.isoformat(timespec="minutes")},
                {"id": "b", "company": "澄海研究院", "position": "数据分析实习生", "status": "测评／笔试", "confirmed": True, "nextEventAt": later.isoformat(timespec="minutes")},
                {"id": "c", "company": "星禾文化", "position": "内容运营", "status": "已收藏", "confirmed": False},
                {"id": "d", "company": "岚山科技", "position": "项目管理", "status": "Offer", "confirmed": True},
                {"id": "e", "company": "归档示例", "position": "测试", "status": "待一面", "archived": True},
                {"id": "f", "company": "示例", "position": "编辑", "status": "在投", "confirmed": True},
                {"id": "g", "company": "示例", "position": "技术运营", "status": "已投递", "confirmed": True},
            ]
            worker.evaluate("rows => chrome.storage.local.set({yanyuSubmissionsV1:rows})", rows)
            expect(page.locator(".home-task strong")).to_have_text(["云岚科技 · 产品运营实习生", "澄海研究院 · 数据分析实习生", "星禾文化 · 内容运营"])
            expect(page.locator("#home-count")).to_have_text("6 个岗位")
            expect(page.locator(".home-stage strong")).to_have_text(["1", "2", "0", "1", "1", "1", "0"])
            page.locator(".home-task").first.click()
            expect(page.get_by_role("dialog").locator('[name="company"]')).to_have_value("云岚科技")
            page.get_by_role("button", name="关闭", exact=True).click()
            page.get_by_role("link", name="首页", exact=True).click()
            page.get_by_role("link", name="已投递，2 个岗位，查看记录").click()
            expect(page.locator(".tracker-filters [name=stage]")).to_have_value("已投递")
            expect(page.locator(".tracker-table tbody tr")).to_have_count(2)
            page.get_by_role("link", name="首页", exact=True).click()
            birthday = page.get_by_label("生日", exact=True)
            expect(page.locator(".home-choice")).to_have_count(0)
            birthday.click()
            expect(page.locator(".home-choice")).to_have_count(1)
            page.locator(".home-choice").click()
            expect(birthday).to_have_value("2001-06-18")
            if output:
                page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
                page.screenshot(path=output / "easyoffer-home-overview.png", animations="disabled")
            duty = page.get_by_label("项目职责", exact=True)
            duty.focus()
            expect(page.locator(".home-choice")).to_have_count(2)
            page.locator(".home-choice").last.press("Enter")
            expect(duty).to_have_value("整理业务指标并制作周报")
            page.get_by_role("button", name="重新体验").click()
            expect(birthday).to_have_value("")
            expect(duty).to_have_value("")
            expect(page.locator("#page-product details")).to_have_count(0)
            expect(page.locator(".home-steps > li > h3")).to_have_text(["准备简历", "填写并核对网申", "提交后跟进投递"])
            expect(page.locator(".home-steps > li").nth(1).locator("#product-demo")).to_be_visible()
            if output:
                page.get_by_label("生日", exact=True).click()
                page.locator(".home-choice").click()
                page.locator("#product-workflow").evaluate("e=>e.scrollIntoView({block:'start', behavior:'instant'})")
                page.locator("#product-workflow").screenshot(path=output / "easyoffer-home-workflow.png")
            guide_link = page.get_by_role("link", name="自动填写与 AI 演示")
            guide_link.evaluate("e=>e.scrollIntoView({block:'center', behavior:'instant'})")
            before_help = page.evaluate("window.scrollY")
            guide_link.click()
            expect(page.locator("#help-fill-demo")).to_be_focused()
            page.locator("[data-demo-stage=ai]").click()
            expect(page.locator("[data-demo-field=answer] .demo-field-status")).to_have_text("AI 草稿")
            page.go_back()
            expect(page.locator("#page-product")).to_be_visible()
            page.wait_for_function("y=>Math.abs(window.scrollY-y)<2", arg=before_help)
            page.emulate_media(reduced_motion="reduce")
            page.set_viewport_size({"width": 320, "height": 800})
            page.locator("#themeToggle").click()
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            assert page.locator(".home-meter i").first.evaluate("e=>getComputedStyle(e).animationName") == "none"
            page.set_viewport_size({"width": 1280, "height": 900})
            schedule = [
                {"id": f"meet{days}", "company": f"面试{days}", "position": "运营", "status": "面试中",
                 "nextEventAt": (datetime.now() + timedelta(days=days)).isoformat(timespec="minutes")}
                for days in (-1, 30, 45, 60)
            ]
            worker.evaluate("rows => chrome.storage.local.set({yanyuSubmissionsV1:rows})", schedule)
            expect(page.locator(".home-task strong")).to_have_text(["面试-1 · 运营", "面试30 · 运营", "面试45 · 运营"])
            page.get_by_role("link", name="求职工作台", exact=True).first.click()
            csv = ("id,company,position,location,url,status,confirmed\n"
                   "sh,同一家,运营,上海,https://example.org/jobs/sh,待网申,true\n"
                   "hz,同一家,运营,杭州,https://example.org/jobs/hz,已收藏,false")
            page.locator("[data-file]").set_input_files({"name":"申请.csv", "mimeType":"text/csv", "buffer":csv.encode()})
            preview = page.get_by_role("dialog", name="导入预览")
            expect(preview).to_contain_text("2 条新记录")
            expect(preview).to_contain_text("https://example.org/jobs/sh")
            expect(preview).to_contain_text("https://example.org/jobs/hz")
            preview.get_by_role("button", name="确认导入").click()
            expect(preview).to_have_count(0)
            saved = worker.evaluate("async () => (await chrome.storage.local.get('yanyuSubmissionsV1')).yanyuSubmissionsV1")
            imported = {row["id"]: row for row in saved if row["id"] in ("sh", "hz")}
            assert imported["sh"]["status"] == "阶段待核实" and imported["sh"]["legacyStatus"] == "待网申"
            assert not imported["sh"]["confirmed"] and imported["hz"]["location"] == "杭州"
            page.get_by_role("link", name="首页", exact=True).click()
            expect(page.get_by_role("link", name="已投递，0 个岗位，查看记录")).to_be_visible()
            page.get_by_role("link", name="阶段待核实，1 个岗位，查看记录").click()
            expect(page.locator(".tracker-table tbody tr")).to_have_count(1)
            expect(page.locator(".tracker-table tbody")).to_contain_text("待网申")
            assert not errors, errors
            print("通过 15，失败 0")
        finally:
            context.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
