"""Exercise two consecutive comboboxes backed by a shared or separate listbox.

Run with --repo <checkout> to load that checkout's manifest and content scripts.
Each case uses a synthetic local page, requires Playwright Chromium, and exits
nonzero when the observed form or reported fill status differs from expectation.
"""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK


FORM = """<!doctype html><meta charset="utf-8"><form>
<label>性别<input id="gender" role="combobox" aria-expanded="false" readonly></label>
<label>民族<input id="ethnicity" role="combobox" aria-expanded="false" readonly></label>
<label>邮箱<input id="email" type="email"></label></form>"""

SCENARIO = """async shared => {
    const opened = [];
    for (const input of document.querySelectorAll('[role=combobox]')) {
        const id = shared ? 'shared-choice-list' : input.id + '-list';
        let panel = document.getElementById(id);
        if (!panel) {
            panel = document.createElement('ul');
            panel.id = id;
            panel.setAttribute('role', 'listbox');
            panel.hidden = true;
            document.body.append(panel);
        }
        input.setAttribute('aria-controls', id);
        input.onclick = () => {
            input.setAttribute('aria-expanded', 'true');
            const choice = document.createElement('li');
            choice.setAttribute('role', 'option');
            choice.textContent = input.id === 'gender' ? '女' : '汉族';
            panel.replaceChildren(choice);
            panel.hidden = false;
            opened.push([input.id, choice.textContent]);
            choice.onclick = () => {
                input.value = choice.textContent;
                input.setAttribute('aria-expanded', 'false');
                panel.hidden = true;
            };
        };
    }
    const res = await fillForm({basicInfo: {gender: '女', ethnicity: '汉族', email: 'demo@example.test'}},
        {mode: 'incremental', openTimeoutMs: 250});
    return {
        opened,
        values: [...document.querySelectorAll('form input')].map(el => el.value),
        rows: Object.fromEntries(res.results.map(row => [row.label, [row.status, row.reason]]))
    };
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    ext = parser.parse_args().repo.resolve() / "job-autofill-assistant"
    manifest = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
    scripts = [ext / path for entry in manifest["content_scripts"] for path in entry.get("js", [])]
    checks = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", headless=True)
        try:
            for shared in [False, True]:
                page = browser.new_page()
                try:
                    page.add_init_script("window.__CAPYBARA_DEMO__ = {profiles: [], settings: {}};\n" + CHROME_MOCK)
                    page.route("**/*", lambda route: route.fulfill(
                        content_type="text/html; charset=utf-8", body=FORM)
                        if route.request.url == "https://forms.example.test/apply" else route.abort())
                    page.goto("https://forms.example.test/apply")
                    for script in scripts:
                        page.add_script_tag(path=str(script))
                    result = page.evaluate(SCENARIO, shared)
                    variant = "shared" if shared else "separate"
                    rows, values = result["rows"], result["values"]
                    for label, ok in [
                        ("first choice committed", values[0] == "女" and rows.get("性别", [None])[0] == "filled"),
                        ("second menu displayed the expected option", ["ethnicity", "汉族"] in result["opened"]),
                        ("second choice committed", values[1] == "汉族"),
                        ("second choice reported filled", rows.get("民族", [None])[0] == "filled"),
                        ("following email filled", values[2] == "demo@example.test" and rows.get("邮箱", [None])[0] == "filled"),
                    ]:
                        checks.append(ok)
                        print(f"{'PASS' if ok else 'FAIL'} {variant}: {label}")
                    print(json.dumps(result, ensure_ascii=False))
                finally:
                    page.close()
        finally:
            browser.close()
    print(f"passed={sum(checks)} failed={len(checks) - sum(checks)}")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
