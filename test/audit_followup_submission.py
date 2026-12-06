"""隔离 Chromium 中的填写验收。可传仓库根目录或包含 manifest.json 的扩展目录。"""
import argparse
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright


BASIC = {"basicInfo": {"fullName": "林示例", "email": "ok@example.test"}}
EDUCATION = {"education": [{"school": "示例大学", "startDate": "2020-09-01", "endDate": "2024-06-30"}]}
SKILLS = {"skills": [{"name": "Photoshop", "proficiency": "精通"}]}
RANGE = """
<section data-profile-section="education"><h2>教育经历</h2><article class="record-row">
  <label>学校<input id="school"></label>
  <div class="ant-form-item"><label>起止时间</label><div class="ant-picker ant-picker-range">
    <input id="start" readonly placeholder="开始日期"><input id="end" readonly placeholder="结束日期">
  </div></div>
</article></section>
<div class="ant-picker-dropdown" hidden><table><tr><td title="2020-09-01">1</td>
<td title="2024-06-30">30</td></tr></table></div>
<script>
  const panel = document.querySelector('.ant-picker-dropdown'), start = document.querySelector('#start'),
    end = document.querySelector('#end');
  let pending;
  start.onclick = () => { pending = ''; panel.hidden = false; };
  for (const cell of panel.querySelectorAll('td')) cell.onclick = () => {
    if (!pending) { pending = cell.title; return; }
    start.value = pending; end.value = cell.title; panel.hidden = true;
    setTimeout(() => { start.value = ''; end.value = ''; window.rolledBack = true; }, 100);
  };
  document.body.addEventListener('mousedown', e => { if (e.target === document.body) panel.hidden = true; });
</script>"""


def virtual_list(duplicate):
    return """
    <section><h2>IT技能</h2><article>
      <div class="ant-form-item"><label for="skill">技能类别</label><div class="ant-select">
        <div class="ant-select-selector"><input id="skill" role="combobox" aria-controls="skill-list" readonly>
        </div></div></div>
      <label>掌握程度<select><option value="">请选择</option><option>精通</option></select></label>
    </article></section>
    <div class="ant-select-dropdown" hidden>
      <div id="skill-list" role="listbox" style="height:0;width:0;overflow:hidden"></div>
      <div class="rc-virtual-list-holder" style="height:100px;width:200px;overflow:auto">
        <div style="height:HEIGHTpx"><div id="options" style="position:sticky;top:0"></div></div>
      </div>
    </div>
    <script>
      const field = document.querySelector('#skill'), panel = document.querySelector('.ant-select-dropdown');
      const holder = panel.querySelector('.rc-virtual-list-holder'), options = document.querySelector('#options');
      function render() {
        const pos = Math.floor(holder.scrollTop / 85);
        const key = pos === FARPOS ? 'far' : pos === 0 && DUPLICATE ? 'near' : 'other-' + pos;
        const text = key === 'far' || key === 'near' ? 'PS' : '示例软件 ' + pos;
        options.innerHTML = '<div class="ant-select-item-option">' + text + '</div>';
        options.firstChild.dataset.key = key;
        options.firstChild.onclick = () => {
          window.chosen = key;
          field.insertAdjacentHTML('afterend','<span class="ant-select-selection-item">' + text + '</span>');
          field.setAttribute('aria-expanded','false'); panel.hidden = true;
        };
      }
      field.parentNode.onmousedown = () => {field.setAttribute('aria-expanded','true');panel.hidden=false;render();};
      holder.onscroll = render;
    </script>""".replace("HEIGHT", "500" if duplicate else "4000").replace("DUPLICATE", str(duplicate).lower()).replace(
        "FARPOS", "3" if duplicate else "30")


CASES = {
    "invalid-existing": ("""<form><h2>基本信息</h2><label>姓名<input></label>
      <label>邮箱<input id="mail" type="email" required value="abc"></label></form>""", BASIC),
    "required-confirmation": ("""<form><h2>基本信息</h2><label>姓名<input></label><label>邮箱<input></label>
      <label><input id="confirm" type="checkbox" required>我已核对上述资料，确认属实</label></form>""", BASIC),
    "range-rollback": (RANGE, EDUCATION),
    "duplicate-virtual-option": (virtual_list(True), SKILLS),
    "distant-virtual-option": (virtual_list(False), SKILLS),
}


class FormHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        case = CASES.get(self.path[1:])
        if not case:
            self.send_error(404)
            return
        body = ("<!doctype html><meta charset=utf-8>" + case[0]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


FILL = """async profile => {
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  const response = await chrome.tabs.sendMessage(tab.id, {action:'fillForm', sidePanel:true, mode:'full',profile});
  if (!response.success) throw Error(response.error);
  const {filledCount,reviewCount,failedCount,results,manualFields} = response.result;
  return {filledCount,reviewCount,failedCount,manualFields,rows:results.map(r=>[r.label,r.status,r.reason])};
}"""


def verify(name, page, result):
    rows, notes = result["rows"], result["manualFields"]
    review = [label for label, status, _ in rows if status in ("needs_review", "failed")]
    if name == "invalid-existing":
        mail = page.locator("#mail")
        assert mail.input_value() == "abc" and not mail.evaluate("e=>e.validity.valid")
        assert "邮箱" in review, result
    elif name == "required-confirmation":
        box = page.locator("#confirm")
        assert not box.is_checked() and not box.evaluate("e=>e.validity.valid")
        assert any("核对上述资料" in s or "确认属实" in s for s in [*review, *notes]), result
    elif name == "range-rollback":
        page.wait_for_function("window.rolledBack === true")
        assert page.locator("#school").input_value() == "示例大学"
        dates = [page.locator(s).input_value() for s in ("#start", "#end")]
        assert dates == ["2020-09-01", "2024-06-30"] or (
            result["filledCount"] == 1 and result["reviewCount"] >= 1
        ), (dates, result)
    elif name == "duplicate-virtual-option":
        assert not page.evaluate("window.chosen") and "技能类别" in review, result
    else:
        reasons = [reason for label, _, reason in rows if label == "技能类别"]
        assert page.evaluate("window.chosen === 'far'") or (
            not page.evaluate("window.chosen") and any(r in ("virtual_search_incomplete", "search_budget_exceeded")
                                                      for r in reasons)
        ), result


def run(extension):
    if not (extension / "manifest.json").is_file():
        extension = extension / "job-autofill-assistant"
    if not (extension / "manifest.json").is_file():
        raise SystemExit(f"未找到扩展 manifest.json: {extension}")
    failed = 0
    with ExitStack() as stack:
        server = ThreadingHTTPServer(("127.0.0.1", 0), FormHandler)
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        profile_dir = stack.enter_context(TemporaryDirectory())
        pw = stack.enter_context(sync_playwright())
        ctx = pw.chromium.launch_persistent_context(profile_dir, channel="chromium", headless=True,
              args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"])
        stack.callback(ctx.close)
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
        page = ctx.pages[0]
        for name, (_, profile) in CASES.items():
            page.goto(f"http://127.0.0.1:{server.server_port}/{name}")
            page.wait_for_timeout(250)
            result = worker.evaluate(FILL, profile)
            try:
                verify(name, page, result)
            except AssertionError as error:
                failed += 1
                print(f"FAIL {name}: {error}")
            else:
                print(f"PASS {name}")
    print(f"passed={len(CASES) - failed} failed={failed}")
    return not failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extension", default=Path(__file__).resolve().parents[1], nargs="?", type=Path)
    raise SystemExit(0 if run(parser.parse_args().extension.resolve()) else 1)
