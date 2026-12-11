"""Exercise the packaged workspace and fill actions with a supplied installed browser binary."""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import TimeoutError as PlaywrightTimeout, expect, sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'test'))
from regression_support import EXT, demo_data, start_server

def check_browser(exe, screenshots=None):
    server,origin=start_server()
    try:
        with TemporaryDirectory() as tmp,sync_playwright() as pw:
            ctx=pw.chromium.launch_persistent_context(tmp,executable_path=str(exe),headless=True,ignore_default_args=['--disable-extensions'],
                args=['--enable-unsafe-extension-debugging',f'--load-extension={EXT}'],
                viewport={'width':1350,'height':900})
            try:
                if not ctx.service_workers:
                    try:
                        ctx.wait_for_event('serviceworker', timeout=4000)
                    except PlaywrightTimeout:
                        # Installed Chrome builds can ignore --load-extension. Load the same
                        # folder through the browser's extension testing API in this temp profile.
                        cdp = ctx.browser.new_browser_cdp_session()
                        extension = cdp.send('Extensions.loadUnpacked', {'path': str(EXT.resolve())})
                        ctx.pages[0].goto('chrome-extension://' + extension['id'] + '/options/options.html')
                        if not ctx.service_workers:
                            ctx.wait_for_event('serviceworker', timeout=10000)
                w=ctx.service_workers[0]
                manifest=w.evaluate('chrome.runtime.getManifest()')
                assert manifest['version_name']==json.loads((EXT/'manifest.json').read_text(encoding='utf-8'))['version_name']
                uri=w.url.split('/scripts/')[0]
                data=demo_data()
                p=data['profiles'][0];p['basicInfo']['fullName']='合成测试';p['name']='示例简历'
                yesterday=(datetime.now()-timedelta(days=1)).strftime('%Y-%m-%dT13:00')
                rec={'id':'follow','company':'示例公司','position':'运营实习','status':'面试中','confirmed':True,'nextEventAt':yesterday}
                w.evaluate('async([data,row])=>{await storageReady;await chrome.storage.local.set({jobAutofillData:data,yanyuSubmissionsV1:[row]})}',[data,rec])
                home=ctx.pages[0]
                home.goto(uri+'/options/options.html')
                expect(home.locator('#home-tasks')).to_contain_text('待跟进')
                expect(home.locator('#home-tasks')).to_contain_text('运营实习')
                if screenshots:
                    screenshots.mkdir(parents=True,exist_ok=True)
                    home.screenshot(path=str(screenshots/(exe.stem+'-home.png')))
                home.locator('#home-tasks a').first.click()
                expect(home.locator('dialog[open] [name=company]')).to_have_value('示例公司')
                home.goto(uri+'/options/options.html#settings')
                expect(home.locator('#page-settings')).to_contain_text(manifest['version_name'])
                job=ctx.new_page()
                job.route('**/acceptance-form',lambda r:r.fulfill(content_type='text/html;charset=utf-8',body="""
                    <title>本地合成申请表</title><form><label>姓名<input id="who"></label>
                    <label>附件<input id="file" type="file" required></label></form>
                    <footer><form><h2>订阅简讯</h2><label>邮箱<input id="news" type="email"></label></form></footer>
                    <script>who.addEventListener('input',e=>{
                      const field=e.target;setTimeout(()=>field.value='',1350)
                    },{once:true})</script>"""))
                job.goto(origin+'/acceptance-form')
                panel=ctx.new_page();panel.goto(uri+'/popup/popup.html');job.bring_to_front()
                expect(panel.locator('#pageStatus')).to_have_class('page-status is-ready')
                panel.locator('[data-sidebar-view="quick"]').evaluate('b=>b.click()')
                job.locator('#who').click()
                panel.locator('#quickCandidates').get_by_role('button', name='填入姓名', exact=True).evaluate('b=>b.click()')
                expect(panel.locator('#quickNotice')).to_contain_text('网页没有保留')
                expect(job.locator('#who')).to_be_empty()
                for selector in ['[data-sidebar-view="fill"]','#incrementalFillBtn']:
                    panel.locator(selector).evaluate('b=>b.click()')
                expect(job.locator('#who')).to_have_value('合成测试')
                expect(panel.locator('#sidebarDetails')).to_contain_text('必填附件',timeout=15000)
                assert not job.locator('#file').input_value()
                expect(job.locator('#news')).to_be_empty()
                expect(panel.locator('#fillResultCounts')).to_contain_text('已填入 1 · 原值无需修改 0 · 需核对 1')
                if screenshots: panel.screenshot(path=str(screenshots/(exe.stem+'-panel.png')))
                print(exe.name,manifest['version_name'],'PASS',flush=True)
            finally: ctx.close()
    finally: server.shutdown();server.server_close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('browser',type=Path,nargs='+');p.add_argument('--screenshots',type=Path)
    a=p.parse_args()
    for b in a.browser: check_browser(b,a.screenshots)
