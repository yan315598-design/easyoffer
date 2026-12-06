"""Synthetic browser cases for deterministic salary amounts and distinct referral fields."""
from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def run():
    base = dict(expectedSalary="240000.50", salaryPeriod="年薪", salaryUnit="元", salaryCurrency="人民币",
                referralCode="EXAMPLE", referrerName="测试推荐人")
    checks = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path())
        page = browser.new_page()
        page.add_init_script("window.__CAPYBARA_DEMO__={profiles:[],settings:{}};" + CHROME_MOCK)
        page.route("https://apply.example.test/**", lambda r: r.fulfill(
            content_type="text/html;charset=utf-8", body="""<form>
            <div class="ant-form-item"><label for=a>期望年薪</label><div class="ant-input-group-wrapper">
            <input id=a><span class="ant-input-group-addon">万元</span></div></div>
            <div><label>内推人姓名<input id=n></label></div><div><label>内推码<input id=c></label></div>
            <div><label>期望月薪（元）<input id=m></label></div></form>"""))
        page.goto("https://apply.example.test/test")
        for js in read_content_assets()[1]:
            page.add_script_tag(path=str(EXT / js))
        rows = page.evaluate("""async j=>(await fillForm({jobIntention:j},{mode:'incremental'})).results
            .map(x=>[x.label,x.status,x.reason])""", base)
        checks["decimal conversion on separate unit suffix"] = page.locator("#a").input_value() == "24.00005"
        checks["no conversion between pay periods"] = (not page.locator("#m").input_value() and
            any(status == "needs_review" and reason == "salary_unit_unconfirmed" for _,status,reason in rows))
        checks["independent referral identity"] = (page.locator("#n").input_value() == "测试推荐人"
            and page.locator("#c").input_value() == "EXAMPLE")
        for name, label, override, expected in [
            ("foreign salary", "Expected annual salary (USD)", {"salaryCurrency":"美元"}, "240000.5"),
            ("currency mismatch", "预期年薪（港元）", {}, ""),
            ("unknown currency", "期望年薪（万元）", {"salaryCurrency":""}, ""),
            ("conflicting scales", "期望年薪（元/万元）", {}, ""),
            ("missing scale", "期望年薪", {}, ""),
            ("unstructured range", "期望年薪（万元）", {"expectedSalary":"200000-300000"}, ""),
            ("explicit monthly amount", "期望月薪（元）", {"expectedMonthlySalary":"18000"}, "18000"),
            ("keep current separate", "当前月薪（万元）", {"currentMonthlySalary":"25000"}, "2.5"),
            ("no old salary inference", "当前月薪（万元）", {}, ""),
        ]:
            result=page.evaluate("([j,l])=>resolveSalaryField(j,l)", [{**base, **override},label])
            checks[name]=result is not None and result["value"] == expected
        browser.close()
    for name, passed in checks.items(): print("PASS" if passed else "FAIL",name)
    print(f"passed={sum(checks.values())} failed={sum(not x for x in checks.values())}")
    return all(checks.values())


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
