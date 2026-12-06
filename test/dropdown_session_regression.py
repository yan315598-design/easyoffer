"""Dropdown ownership, bounded virtual search, slow responses and manual interruption."""
from playwright.sync_api import sync_playwright
from audit_followup_submission import virtual_list
from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def run():
    results = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_page()
        fixture = ""
        page.route("https://form.example.test/**", lambda route: route.fulfill(
            body=fixture, content_type="text/html; charset=utf-8"))
        page.add_init_script("window.__CAPYBARA_DEMO__={profiles:[],settings:{}};" + CHROME_MOCK)

        def load(markup):
            nonlocal fixture
            fixture = markup
            page.goto("https://form.example.test/form")
            for path in read_content_assets()[1]:
                page.add_script_tag(path=str(EXT / path))

        for name, markup, expected in (
            ("distant", virtual_list(False), [True, "far", None]),
            ("duplicate", virtual_list(True), [False, None, "dropdown_ambiguous"]),
            ("budget", virtual_list(False).replace("height:4000px", "height:24000px"),
             [False, None, "virtual_search_incomplete"]),
        ):
            load(markup)
            actual = page.evaluate("""async () => {
              const f=document.querySelector('#skill'), ok=await fillField(f,'Photoshop');
              return [ok,window.chosen || null,f.getAttribute('data-easyoffer-write-reason')];
            }""")
            results[name] = actual == expected
            if not results[name]:
                print(name, actual)

        # The first unlinked control times out. Its portal only appears after the
        # next control has started waiting for an identically named option.
        load("""<label>第一项<input id=one role=combobox readonly></label>
          <label>第二项<input id=two role=combobox readonly></label><script>
          window.clicks=0;
          one.onclick=()=>setTimeout(()=>{
            const list=document.body.appendChild(document.createElement('div'));
            list.setAttribute('role','listbox'); list.innerHTML='<div role=option>北京</div>';
            list.firstChild.onclick=()=>{window.clicks++;two.value='北京'};
          },180);</script>""")
        results["late anonymous popup not selected for next field"] = page.evaluate("""async () => {
          const a=await fillField(one,'北京',{openTimeoutMs:50});
          const b=await fillField(two,'北京',{openTimeoutMs:450});
          return !a && !b && !two.value && document.querySelector('[role=option]') && window.clicks===0;
        }""")
        load("""<label>第一项<input id=one role=combobox aria-expanded=true aria-controls=shared readonly></label>
          <label>第二项<input id=two role=combobox aria-expanded=false aria-controls=shared readonly></label>
          <div id=shared role=listbox><div role=option>是</div></div>
          <script>window.clicks=0;shared.firstChild.onclick=()=>{window.clicks++;one.value='是'}</script>""")
        results["already open for other declared trigger"] = page.evaluate("""async () =>
          !await fillField(two,'是',{openTimeoutMs:90}) && !window.clicks && !one.value && !two.value""")
        load("""<label>第一项<input id=one role=combobox aria-expanded=false aria-controls=shared readonly></label>
          <label>第二项<input id=two role=combobox aria-expanded=false aria-controls=shared readonly></label>
          <div id=shared role=listbox hidden><div role=option>是</div></div><script>
          let active;
          for(const input of [one,two])input.onclick=()=>{active=input;input.setAttribute('aria-expanded','true');shared.hidden=false};
          shared.firstChild.onclick=()=>{active.value='是';active.setAttribute('aria-expanded','false');shared.hidden=true};
          </script>""")
        results["explicit reopened static shared list"] = page.evaluate("""async () =>
          await fillField(one,'是',{openTimeoutMs:100}) && await fillField(two,'是',{openTimeoutMs:100}) &&
          one.value==='是' && two.value==='是'""")
        load("""<label>院校<input id=f role=combobox aria-controls=school-list></label>
          <label>其他<input id=next></label><script>
          window.clicks=0;
          f.oninput=()=>{if(!f.value)return;f.setAttribute('aria-busy','true');
            setTimeout(()=>{f.removeAttribute('aria-busy');const l=document.body.appendChild(document.createElement('ul'));
              l.id='school-list';l.setAttribute('role','listbox');l.innerHTML='<li role=option>甲大学</li>';
              l.firstChild.onclick=()=>{window.clicks++;f.value='甲大学';l.hidden=true}},500)};
          </script>""")
        page.evaluate("""()=>{window.pending=fillField(f,'甲大学',{openTimeoutMs:1200});return true}""")
        page.wait_for_selector("#f[aria-busy=true]")
        page.locator("#next").click()
        page.locator("#next").fill("保留我的编辑")
        page.wait_for_selector("#school-list")
        results["manual field switch cancels pending click"] = page.evaluate(
            "async()=>!await window.pending && !window.clicks && !f.value && next.value==='保留我的编辑'")
        load("""<label>学历<input id=f role=combobox aria-controls=never></label>
          <script>f.oninput=()=>{if(f.value)f.setAttribute('aria-busy','true')}</script>""")
        results["busy timeout is distinguished from missing popup"] = page.evaluate("""async () => {
          const ok=await fillField(f,'本科',{openTimeoutMs:90});
          return !ok && !f.value && f.getAttribute('data-easyoffer-write-reason')==='dropdown_loading_timeout';
        }""")
        browser.close()
    for key, ok in results.items():
        if not ok:
            print("FAIL", key)
    print("passed=%d failed=%d" % (sum(results.values()), sum(not v for v in results.values())))
    return all(results.values())


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
