"""Validate AI completion accounting offline using a synthetic provider response."""
from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def run():
    _, scripts, _ = read_content_assets()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        try:
            page = browser.new_page()
            page.add_init_script("window.__CAPYBARA_DEMO__ = {profiles: [], settings: {}};\n" + CHROME_MOCK)
            page.route("https://apply.example.test/**", lambda r: r.fulfill(
                content_type="text/html; charset=utf-8",
                body="<form><label>姓名<input></label><label>导师的电子邮箱<input></label><label>请介绍职业规划<textarea></textarea></label></form>"))
            page.goto("https://apply.example.test/form")
            for name in scripts:
                page.add_script_tag(path=str(EXT / name))
            page.evaluate("""() => {
                const original = runtimeSend;
                runtimeSend = (m,...args) => m.action === 'getSettings'
                  ? Promise.resolve({settings:{aiEnabled:true,aiApiKey:'fixture',aiSmartFill:false}}) : original(m,...args);
                askAi = async () => ({success:true,text:'从岗位数据分析做起，按月梳理业务指标。'});
            }""")
            result = page.evaluate("""async () => {
                const r=await aiStepByStepFill({basicInfo:{fullName:'测试甲',email:'person@example.test'}});
                return [r.filledCount,r.reviewCount,r.results.map(x=>[x.label,x.reason])];
            }""")
            assert page.locator("form input").first.input_value() == "测试甲" and result[0] == 1, result
            assert not page.locator("form input").last.input_value() and result[1] == 2, result
            assert page.locator("form textarea").input_value() and any(reason == "ai_draft_review" for _,reason in result[2]), result
        finally:
            browser.close()
    print("passed=3 failed=0")


if __name__ == "__main__":
    run()
