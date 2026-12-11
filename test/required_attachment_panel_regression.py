"""Read final file and checkbox state alongside the real extension's issue list."""
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, start_server, demo_data


def run():
    checks = []
    def check(title, ok):
        checks.append(bool(ok))
        print('PASS' if ok else 'FAIL',title,flush=True)
    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        tmp = stack.enter_context(TemporaryDirectory())
        pw = stack.enter_context(sync_playwright())
        ctx = pw.chromium.launch_persistent_context(tmp,channel='chromium',headless=True,
            args=[f'--disable-extensions-except={EXT}',f'--load-extension={EXT}'])
        stack.callback(ctx.close)
        wk = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
        data=demo_data()
        data['profiles'][0].update(resumeFile='data:application/pdf;base64,QUJD',resumeFileName='previous.pdf')
        wk.evaluate('async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d})}',data)
        page=ctx.pages[0]
        page.route('**/application',lambda route:route.fulfill(content_type='text/html;charset=utf-8',body="""
            <h1>职位申请</h1><form><label>姓名<input id="user"></label>
            <label>简历附件<input id="attachment" type="file" accept=".pdf" required></label>
            <label>本人同意条款<input type="checkbox" id="agreement" required></label>
            <label for="transcript" tabindex="0">成绩单附件</label><input hidden type="file" id="transcript" required>
            <label>可选作品<input type="file" id="optional"></label></form>"""))
        page.goto(origin+'/application')
        panel=ctx.new_page()
        panel.goto(wk.url.split('/scripts/')[0]+'/popup/popup.html')
        page.bring_to_front()
        expect(panel.locator('#pageStatus')).to_have_class('page-status is-ready')
        click=lambda node:node.evaluate('b=>b.click()')
        click(panel.locator('[data-sidebar-view="fill"]'))
        click(panel.locator('#fillBtn'))
        item=panel.locator('#sidebarDetails li').filter(has_text='简历附件').filter(has_text='缺少必填附件')
        expect(item).to_be_visible()
        check('full fill leaves user-selected attachment and consent to user',page.locator('#attachment').input_value()=='' and
            not page.locator('#agreement').is_checked())
        check('missing native file has location with no fill or retry',item.get_by_role('button').all_text_contents()==['定位'])
        check('optional attachment is absent from issue list',panel.locator('#sidebarDetails li').filter(has_text='可选作品').count()==0)
        click(item.get_by_role('button',name='定位'))
        expect(page.locator('#attachment')).to_be_focused()
        check('panel locates the native file input',True)
        click(panel.locator('#sidebarDetails li').filter(has_text='成绩单附件').get_by_role('button',name='定位'))
        expect(page.locator('label[for=transcript]')).to_be_focused()
        check('panel locates visible label when native file input is styled away',True)
        page.locator('#attachment').set_input_files(dict(name='chosen.pdf',mimeType='application/pdf',buffer=b'fixture'))
        click(panel.locator('#incrementalFillBtn'))
        expect(item).to_have_count(0)
        check('user file preserved while required consent remains unresolved',
            page.locator('#attachment').evaluate("e=>e.files[0].name")=='chosen.pdf' and
            panel.locator('#sidebarDetails li').filter(has_text='需要本人确认').count()==1 and not page.locator('#agreement').is_checked())
        # Failed server-side uploads may leave a visible filename with an empty file input.
        page.locator('#attachment').evaluate("""input => {
          input.value = '';
          const notice = document.createElement('span');
          notice.className = 'ant-upload-list-item ant-upload-list-item-error';
          notice.textContent = 'chosen.pdf 上传失败，请重试';
          input.after(notice);
        }""")
        click(panel.locator('#incrementalFillBtn'))
        issue = panel.locator('#sidebarDetails li').filter(has_text='附件上传失败')
        expect(issue).to_be_visible()
        check('failed file has the same recovery path as a missing file', issue.get_by_role('button').all_text_contents() == ['定位'])
        click(issue.get_by_role('button', name='定位'))
        expect(page.locator('#attachment')).to_be_focused()
        check('failed upload stays in the issue list',page.locator('#attachment').evaluate('e=>e.validity.valueMissing'))
    print(f'passed={sum(checks)} failed={len(checks)-sum(checks)}')
    return all(checks)

if __name__=='__main__':
    raise SystemExit(not run())
