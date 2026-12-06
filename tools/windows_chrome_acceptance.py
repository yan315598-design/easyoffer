"""Windows-only stable Chrome smoke test with its standard unpacked-extension folder picker."""
import json, sys, tempfile, time, os, threading, subprocess
from pathlib import Path
import win32gui, win32process, win32con, psutil
from playwright.sync_api import sync_playwright, expect
BASE=Path(__file__).resolve().parents[1]
EXT=BASE/"job-autofill-assistant"
EXE=Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body="""<!doctype html><meta charset=utf-8><title>求职申请 · 合成验证</title><style>body{margin:0;background:#f2f5fa;color:#17243d;font:16px/1.6 system-ui,sans-serif}form{max-width:580px;margin:6vh auto;padding:30px 36px;border:1px solid #d3dbe8;border-radius:18px;background:white}h1{margin:4px 0;color:#243662}p{margin:0 0 24px;color:#5a6782}label{display:block;font-weight:650;margin:12px 0}input{display:block;width:100%;box-sizing:border-box;border:1px solid #8798b9;padding:10px 12px;border-radius:8px;font:inherit}</style><form><h1>招聘申请</h1><p>合成表单 · 仅在本机核对填写结果</p><label>姓名<input id=name autocomplete=name></label><label>邮箱<input id=email autocomplete=email type=email></label></form>""".encode()
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass
def persist_line(*v):
    print(*v,flush=True)
def find_owned_dialog(pid):
    owned={pid,*[x.pid for x in psutil.Process(pid).children(recursive=True)]}
    cand=[]
    def cb(h,unused):
        if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] in owned:
            if win32gui.GetClassName(h)=="#32770": cand.append(h)
    win32gui.EnumWindows(cb,None)
    return cand
def fill_native_dialog(pid,log):
    try:
        for i in range(140):
            cand=find_owned_dialog(pid)
            if cand:break
            time.sleep(.1)
        if not cand:raise RuntimeError("Owned Chrome file dialog did not appear")
        assert len(cand)==1
        h=cand[0];children=[]
        win32gui.EnumChildWindows(h,lambda child,_: children.append((child,win32gui.GetClassName(child),win32gui.GetDlgCtrlID(child),win32gui.IsWindowVisible(child))),None)
        log.append(("dialog",win32gui.GetWindowText(h),[(c,id,visible) for _,c,id,visible in children if c in ("Button","Edit")]))
        edits=[handle for handle,cls,id,visible in children if cls=="Edit" and visible and id in (1001,1152)]
        buttons=[handle for handle,cls,id,visible in children if cls=="Button" and visible and id==win32con.IDOK]
        if len(edits)!=1 or len(buttons)!=1:raise RuntimeError(f"Unexpected folder picker controls {log}")
        win32gui.SendMessage(edits[0],win32con.WM_SETTEXT,0,str(EXT))
        win32gui.PostMessage(buttons[0],win32con.BM_CLICK,0,0)
    except Exception as e: log.append(("error",str(e)))
def run():
    with tempfile.TemporaryDirectory(prefix="easyoffer-stable-ui-") as tmp, sync_playwright() as pw:
        profile=Path(tmp)/"isolated"
        proc=subprocess.Popen([str(EXE),"--user-data-dir="+str(profile),"--remote-debugging-port=0","--no-first-run","--no-default-browser-check","about:blank"])
        evidence=Path(os.environ["EASYOFFER_CHROME_EVIDENCE"]) if os.environ.get("EASYOFFER_CHROME_EVIDENCE") else None
        if evidence: evidence.mkdir(exist_ok=True,parents=True)
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
        b=None
        try:
            port_file=profile/"DevToolsActivePort"
            for i in range(140):
                if port_file.exists():break
                time.sleep(.1)
            b=pw.chromium.connect_over_cdp("http://127.0.0.1:"+port_file.read_text().splitlines()[0])
            print("chrome",b.version,flush=True)
            c=b.contexts[0];c.set_default_timeout(9000); mgr=c.pages[0]; mgr.goto("chrome://extensions/")
            toggle=mgr.locator("#devMode")
            if toggle.get_attribute("aria-pressed")!="true" and toggle.get_attribute("aria-checked")!="true": toggle.click()
            picker=mgr.locator("#loadUnpacked"); expect(picker).to_be_visible()
            log=[];t=threading.Thread(target=fill_native_dialog,args=(proc.pid,log),daemon=True);t.start()
            picker.click(timeout=12000,no_wait_after=True)
            t.join(16);persist_line("standard-directory-picker",log)
            item=mgr.locator("extensions-item").filter(has_text="易offer")
            item.wait_for(timeout=18000);eid=item.get_attribute("id");persist_line("loaded",eid)
            root="chrome-extension://"+eid; app=c.new_page(); app.goto(root+"/options/options.html#settings")
            version=app.get_by_text("扩展版本",exact=False).first;expect(version).to_be_visible()
            persist_line("settings",version.inner_text())
            manifest=json.loads((EXT/"manifest.json").read_text(encoding="utf-8"))
            assert manifest["version_name"] in version.inner_text()
            if evidence: app.screenshot(path=evidence/"chrome-stable-settings.png")
            profile=app.evaluate("async()=>{const s=await sendMessage({action:'getAllProfiles'});return s.activeProfileId}")
            assert app.evaluate("id=>sendMessage({action:'updateProfile',profileId:id,updates:{basicInfo:{fullName:'稳定版测试',email:'stable@example.test'}}})",profile)["success"]
            job=c.new_page()
            job.goto(root+"/options/options.html")
            dv="chrome.extension.getViews().find(v=>v.location.pathname==='/popup/popup.html')?.document"
            job.bring_to_front()
            job.evaluate("""document.addEventListener('click',()=>chrome.windows.getCurrent(
                w=>chrome.sidePanel.open({windowId:w.id})),{once:true})""")
            job.mouse.click(4,4)
            app.wait_for_function("()=>!!"+dv+" && ("+dv+").readyState==='complete'",timeout=10000)
            job.goto("http://127.0.0.1:"+str(server.server_port)+"/apply")
            app.wait_for_function("()=>{const d="+dv+";return d?.querySelector('#pageStatus')?.classList.contains('is-ready')}",timeout=12000)
            app.evaluate("()=>{const d="+dv+"; d.querySelector('[data-sidebar-view=fill]').click();d.querySelector('#incrementalFillBtn').click()}")
            expect(job.locator("#name")).to_have_value("稳定版测试",timeout=9000);expect(job.locator("#email")).to_have_value("stable@example.test")
            app.wait_for_function("()=>{const d="+dv+";return !d.querySelector('#fillResultCounts').hidden && !!d.querySelector('#fillResultCounts').textContent.trim()}",timeout=10000)
            status=app.evaluate("()=>("+dv+").querySelector('#fillResultCounts').textContent.trim()")
            if evidence:
                import win32ui, ctypes
                from PIL import Image
                from ctypes import windll
                # Capture just the owned, isolated Chrome window. No desktop or other windows.
                owned=[]
                def widget(h,unused):
                    if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1]==proc.pid and win32gui.GetClassName(h)=='Chrome_WidgetWin_1': owned.append(h)
                win32gui.EnumWindows(widget,None)
                h=next(h for h in owned if '合成验证' in win32gui.GetWindowText(h))
                windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
                l,t,r,bottom=win32gui.GetWindowRect(h); width,height=r-l,bottom-t
                raw=win32gui.GetWindowDC(h);dc=win32ui.CreateDCFromHandle(raw); mem=dc.CreateCompatibleDC(); img=win32ui.CreateBitmap()
                img.CreateCompatibleBitmap(dc,width,height);mem.SelectObject(img)
                try:
                    if not windll.user32.PrintWindow(h,mem.GetSafeHdc(),2): raise RuntimeError("Chrome window capture unavailable")
                    shot=Image.frombuffer('RGB',(width,height),img.GetBitmapBits(True),'raw','BGRX',0,1)
                    shot.save(evidence/"chrome-stable-form-panel.png")
                finally:
                    mem.DeleteDC();dc.DeleteDC();win32gui.ReleaseDC(h,raw);win32gui.DeleteObject(img.GetHandle())
                persist_line("evidence",str(evidence))
            persist_line("panel",status)
            persist_line("verified",job.locator("#name").input_value(),job.locator("#email").input_value())
        finally:
            server.shutdown()
            if b:
                try: b.new_browser_cdp_session().send("Browser.close")
                except:pass
            try:proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.terminate();proc.wait(5)
if __name__=="__main__":run()
