"""Measure sidebar field discovery on a changing local page and compare with a fresh scan."""
from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def run():
    passed = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_page()
        fixture = ('<main><span id="badge">状态</span><div id="area"></div><div id="mount"></div>'
                   + '<em></em>' * 8000 + '<form>' + '<label>姓名<input></label>' * 180 + '</form></main>')
        page.route('https://fixture.example.test/**', lambda r: r.fulfill(body=fixture, content_type='text/html;charset=utf-8'))
        page.add_init_script('window.__CAPYBARA_DEMO__={profiles:[],settings:{}};' + CHROME_MOCK)
        page.goto('https://fixture.example.test/performance')
        for name in read_content_assets()[1]:
            page.add_script_tag(path=str(EXT / name))
        page.evaluate("""() => {
          window.scanCounts={full:0,partial:0};
          window.freshFields=discoverFillFields;
          discoverFillFields=(root,...args)=>{
            window.scanCounts[root===document?'full':'partial']++;
            return freshFields(root,...args);
          };
          contentMainState.sidePanelPorts=new Set([{postMessage(){}}]);
          observeFillPageSummary(); publishPageSummary();
        }""")
        def check(n, statement=None):
            nonlocal passed
            if statement:
                page.evaluate(statement)
            page.wait_for_function("n=>contentMainState.lastPageSummary?.fillableCount===n", arg=n,
                                   timeout=3500)
            assert page.evaluate("freshFields(document).length") == n
            passed += 1
        check(180)
        page.evaluate("""async()=>{ for(let i=0;i<24;i++) {
          badge.classList.toggle('flash'); await new Promise(r=>setTimeout(r,40));
        }}""")
        page.wait_for_timeout(255)
        assert page.evaluate('scanCounts.full===1 && scanCounts.partial===0')
        passed += 1
        check(181, "area.innerHTML='<label>邮箱<input></label>'")
        check(180, "area.hidden=true")
        check(181, "area.hidden=false")
        check(182, """() => {const h=document.createElement('div'); h.attachShadow({mode:'open'}).innerHTML=
          '<label>姓名<input id=shadow></label>';mount.append(h)}""")
        check(181, "mount.firstChild.shadowRoot.querySelector('input').disabled=true")
        check(182, """() => {const f=document.createElement('iframe'); f.srcdoc='<label>邮箱<input></label>';
          mount.append(f)}""")
        check(181, "mount.querySelector('iframe').remove()")
        check(180, "area.replaceChildren()")
        assert page.evaluate('scanCounts.full===1')
        passed += 1
        page.evaluate("contentMainState.pageObserver()")
        assert page.evaluate('contentMainState.summaryFields===null && !contentMainState.pageObserver')
        passed += 1
        browser.close()
    print(f'passed={passed} failed=0')


if __name__ == '__main__':
    run()
