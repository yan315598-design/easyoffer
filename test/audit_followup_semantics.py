"""Exercise salary units, referrer identity, and a delayed search combo with synthetic data."""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    repo = parser.parse_args().repo.resolve()
    sys.path.insert(0, str(repo / "test"))
    from regression_support import CHROME_MOCK, chrome_path
    ext = repo / "job-autofill-assistant"
    scripts = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))["content_scripts"][0]["js"]
    url = "https://apply.example.test/fixture"
    checks = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path())
        page = browser.new_page()
        fixture = ""
        page.route(url, lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=fixture))
        page.add_init_script("window.__CAPYBARA_DEMO__={profiles:[],settings:{}};" + CHROME_MOCK)

        def load(markup):
            nonlocal fixture
            fixture = markup
            page.goto(url)
            for script in scripts:
                page.add_script_tag(path=str(ext / script))

        load("<form><div><label>期望年薪（万元）<input id=s></label></div>"
             "<div><label>内推人姓名<input id=r></label></div>"
             "<div><label>内推码<input id=c></label></div></form>")
        profile = {"jobIntention": {"expectedSalary": "240000", "salaryPeriod": "年薪",
                                   "salaryUnit": "元", "salaryCurrency": "人民币", "referralCode": "FIXTURE-123"}}
        rows = page.evaluate("""async p=>(await fillForm(p,{mode:'incremental'})).results
          .map(x=>[x.label,x.status,x.reason])""", profile)
        def pending(label):
            return any(name == label and status == "needs_review" for name, status, _ in rows)
        salary = page.locator("#s").input_value()
        name = page.locator("#r").input_value()
        checks["salary-unit"] = salary == "24" or (not salary and pending("期望年薪（万元）"))
        checks["referrer-name"] = not name and pending("内推人姓名")
        checks["referral-code-control"] = page.locator("#c").input_value() == "FIXTURE-123"
        print("salary/referrer", salary, name, rows)

        for delay in (150, 1700):
            load("""<form><label>性别<input id=g role=combobox aria-controls=options></label>
                <label>邮箱<input id=e type=email></label></form><script>
                let chosen='', request=0;const g=document.querySelector('#g');
                g.oninput=()=>{const seq=++request;document.querySelector('#options')?.remove();
                  if(!g.value)return; g.setAttribute('aria-busy','true');
                  setTimeout(()=>{if(seq!==request)return;
                    g.removeAttribute('aria-busy');const list=document.createElement('ul');
                    list.id='options';list.setAttribute('role','listbox');
                    list.innerHTML='<li role="option">女</li>';document.body.append(list);
                    list.firstChild.onclick=()=>{chosen='女';list.firstChild.setAttribute('aria-selected','true');list.hidden=true};
                  },DELAY)};
                </script>""".replace("DELAY", str(delay)))
            result = page.evaluate("""async () => {
              const r = await fillForm({basicInfo:{gender:'女',email:'test@example.test'}},{mode:'incremental'});
              return [chosen,document.querySelector('#e').value,r.results.map(x=>[x.label,x.status,x.reason])];}""")
            checks["choice-" + str(delay)] = result[0] == "女"
            checks["following-email-" + str(delay)] = result[1] == "test@example.test"
            print("search", delay, result)
        browser.close()
    print(checks)
    print(f"passed={sum(checks.values())} failed={sum(not x for x in checks.values())}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
