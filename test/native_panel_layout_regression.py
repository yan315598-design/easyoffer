"""Exercise a real browser side panel beside a fixed-width, internally scrolling form."""
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, demo_data, start_server


FORM = """<!doctype html><html><meta charset=utf-8><style>
  * {box-sizing:border-box} body {margin:0} main {min-width:1280px;height:90vh}
  #scroll {height:180px;overflow:auto;border:2px solid;float:right;width:440px}
  label {display:block;height:64px} input {width:210px;height:32px}
</style><main><section id="scroll"><label>电子邮箱<input id="before"></label>
  <div style="height:250px"></div><label>姓名<input id="fullName" name="fullName"></label>
  <div style="height:135px"></div></section></main></html>"""


def run():
    passed = 0

    def check(condition, label):
        nonlocal passed
        assert condition, label
        passed += 1

    server, origin = start_server()
    try:
        with TemporaryDirectory() as folder, sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                str(Path(folder) / "profile"), channel="chromium", headless=True, no_viewport=True,
                args=["--window-size=1450,920", f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"],
            )
            try:
                worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
                ext_origin = worker.url.split("/scripts/")[0]
                data = demo_data()
                data["profiles"][0]["basicInfo"]["fullName"] = "林示例"
                worker.evaluate("async d => {await storageReady; await chrome.storage.local.set({jobAutofillData:d})}", data)
                job = ctx.pages[0]
                inspector = ctx.new_page()
                inspector.goto(ext_origin + "/options/options.html")
                panel_doc = "chrome.extension.getViews().find(v => v.location.pathname === '/popup/popup.html')?.document"

                def panel_eval(code):
                    return inspector.evaluate(f"(doc => {{ {code} }})({panel_doc})")

                def panel_wait(condition):
                    inspector.wait_for_function(f"() => (doc => doc && ({condition}))({panel_doc})")

                def wait_region_ready():
                    # A visible DOM value precedes the write verification. A native user
                    # cannot click the disabled action until the panel reports completion.
                    panel_wait("doc.querySelector('#sidebarTaskControls').hidden && "
                               "!doc.querySelector('#regionFillBtn').matches(':disabled')")

                job.bring_to_front()
                job.goto(ext_origin + "/options/options.html")
                original_width = job.evaluate("innerWidth")
                job.evaluate("""document.addEventListener('click', () => {
                    chrome.windows.getCurrent(w => chrome.sidePanel.open({windowId:w.id}));
                }, {once:true})""")
                job.mouse.click(4, 4)
                panel_wait("doc.readyState === 'complete'")
                job.route("**/layout", lambda route: route.fulfill(content_type="text/html;charset=utf-8", body=FORM))
                job.goto(origin + "/layout")
                panel_wait("doc.querySelector('#pageStatus')?.classList.contains('is-ready')")
                job.wait_for_function("width => innerWidth + 200 < width", arg=original_width)
                check(True, "native panel reserves browser space")
                panel_wait("!doc.querySelector('#pageFitToggle').hidden")
                job.wait_for_function("document.querySelector('main').getBoundingClientRect().right <= innerWidth")
                check(job.evaluate("document.querySelector('#scroll').getBoundingClientRect().right <= innerWidth"), "right column fits")
                panel_eval("doc.querySelector('#pageFitToggle').click()")
                job.wait_for_function("document.querySelector('main').getBoundingClientRect().width >= 1280")
                check(True, "restore original page size from panel")
                panel_eval("doc.querySelector('#pageFitToggle').click()")
                job.wait_for_function("document.querySelector('main').getBoundingClientRect().right <= innerWidth")
                check(True, "reapply automatic fit")

                panel_eval("doc.querySelector('[data-sidebar-view=fill]').click()")
                for zoom in (0.8, 1.25):
                    worker.evaluate("""async zoom => {
                      const [t] = await chrome.tabs.query({active:true,currentWindow:true});
                      await chrome.tabs.setZoom(t.id,zoom);
                    }""", zoom)
                    job.evaluate("""() => {
                      document.body.style.zoom = '0.9';
                      document.body.style.transform = 'translateY(8px)';
                      document.documentElement.style.transform = 'translateY(6px)';
                      document.querySelector('#scroll').scrollTop = 280;
                    }""")
                    job.wait_for_function("""z => Math.abs(devicePixelRatio-z) < .01 &&
                      (z < 1 ? document.documentElement.currentCSSZoom === 1 : document.documentElement.currentCSSZoom < .8)""", arg=zoom)
                    panel_eval("doc.querySelector('#regionFillBtn').click()")
                    overlay = job.locator("#job-autofill-region-overlay")
                    expect(overlay).to_be_visible()
                    check(overlay.evaluate("""e => {const r=e.getBoundingClientRect();
                      return [r.x,r.y,r.right,r.bottom].every((n,i)=>Math.abs(n-[0,0,innerWidth,innerHeight][i])<=1)}"""),
                          f"viewport overlay at browser zoom {zoom}")
                    rect = job.locator("#fullName").bounding_box()
                    x, y, width, height = (rect[k] for k in ("x", "y", "width", "height"))
                    job.mouse.move(x - 2, y - 2)
                    job.mouse.down()
                    job.mouse.move(x + width + 2, y + height + 2, steps=5)
                    outline = job.locator(".job-autofill-region-rect").first.bounding_box()
                    check(abs(outline["x"] - x + 2) < 2 and abs(outline["width"] - width - 4) < 6, "outline follows pointer")
                    job.mouse.up()
                    panel_wait("!doc.querySelector('#regionChoice').hidden")
                    check("1 个空白字段" in panel_eval("return doc.querySelector('#regionChoiceCount').textContent"), "only visible field selected")
                    expect(job.locator("#job-autofill-dock")).to_be_hidden()
                    check(True, "region picker remains inside native panel")
                    if zoom < 1:
                        panel_eval("doc.querySelector('#regionDismiss').click()")
                        panel_wait("doc.querySelector('#regionChoice').hidden")
                        expect(job.locator("#fullName")).to_be_empty()
                        check(True, "cancel without writing")
                    else:
                        panel_eval("""const s=doc.querySelector('#regionEntry');
                            s.selectedIndex=Array.from(s.options).findIndex(o=>o.dataset.category==='basicInfo');
                            s.onchange();doc.querySelector('#regionApply').click()""")
                        expect(job.locator("#fullName")).to_have_value("林示例")
                        expect(job.locator("#before")).to_be_empty()
                        wait_region_ready()
                        expect(job.locator("#fullName")).to_have_value("林示例")
                        check(True, "selected entry writes only to selected control")

                job.locator("#fullName").fill("")
                panel_eval("doc.querySelector('#regionFillBtn').click()")
                expect(job.locator("#job-autofill-region-overlay")).to_be_visible()
                rect = job.locator("#fullName").bounding_box()
                job.keyboard.down("Control")
                job.mouse.move(rect["x"] - 2, rect["y"] - 2)
                job.mouse.down()
                job.mouse.move(rect["x"] + rect["width"] + 2, rect["y"] + rect["height"] + 2, steps=4)
                job.mouse.up()
                job.keyboard.up("Control")
                job.mouse.wheel(0, -600)
                job.wait_for_function("document.querySelector('#scroll').scrollTop === 0")
                check(True, "wheel scrolls the form under the selection overlay")
                job.locator("[data-yy-region-finish]").click()
                panel_wait("!doc.querySelector('#regionChoice').hidden")
                panel_eval("""const s=doc.querySelector('#regionEntry');
                    s.selectedIndex=Array.from(s.options).findIndex(o=>o.dataset.category==='basicInfo');
                    s.onchange();doc.querySelector('#regionApply').click()""")
                expect(job.locator("#fullName")).to_have_value("林示例")
                wait_region_ready()
                expect(job.locator("#fullName")).to_have_value("林示例")
                expect(job.locator("#before")).to_be_empty()
                check(True, "saved region retains its original controls across inner scrolling")

                worker.evaluate("""async () => {
                    const [t]=await chrome.tabs.query({active:true,currentWindow:true});
                    await chrome.sidePanel.close({windowId:t.windowId});
                }""")
                job.wait_for_function("document.documentElement.currentCSSZoom === 1")
                check(job.evaluate("document.body.style.zoom === '0.9'"), "panel close restores site styles")
            finally:
                ctx.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f"PASS {passed} FAIL 0")


if __name__ == "__main__":
    run()
