"""Exercise the MV3 content scripts with synthetic forms and no submissions."""
from contextlib import ExitStack
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from regression_support import EXT, start_server
from regression_support import demo_data


SETUP = """kind=>{
    document.body.innerHTML='<form><h2>基本信息</h2><label>姓名<input id="x"></label><label>性别<select id="y"><option value="">请选择</option><option value="m">男</option><option value="f">女</option></select></label><label>邮箱<input id="z"></label></form>';
    let f=document.querySelector('form'),y=f.querySelector('select');
    if(kind==='reset'){f.addEventListener('input',e=>{setTimeout(()=>e.target.value='',350)})}
    if(kind==='rebuild')y.addEventListener('change',()=>{let old=f.querySelector('#z');old.replaceWith(old.cloneNode())});
    if(kind==='reveal')y.addEventListener('change',()=>f.insertAdjacentHTML('beforeend','<label>手机号<input id="w"></label>'),{once:true});
    if(kind==='unmapped')f.insertAdjacentHTML('beforeend','<label>校内推荐序号<input id="w" required></label>');
    if(kind==='nested') {
      const host=f.appendChild(document.createElement('div')), root=host.attachShadow({mode:'open'});
      root.innerHTML='<label id="t">现居城市</label><input aria-labelledby="t" id="city">';
      const frame=f.appendChild(document.createElement('iframe'));
      frame.contentDocument.body.innerHTML='<label>手机号<input id="phone"></label>';
    }
    if(kind==='remount') f.querySelector('#x').addEventListener('change',e=>setTimeout(()=>{
      const empty=document.createElement('input');empty.id='x';e.target.replaceWith(empty);
    },90));
    if(kind==='isolated') f.insertAdjacentHTML('beforeend','<iframe sandbox srcdoc="<input aria-label=手机号>"></iframe>');
    if(kind==='protected') f.insertAdjacentHTML('beforeend','<label>密码<input type=password></label><label>短信验证码<input required></label>');
  }"""
FILL = """async profile => {
    const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
    const response = await chrome.tabs.sendMessage(tab.id, {action:'fillForm', sidePanel:true, mode:'full', profile});
    if (!response.success) throw Error(response.error);
    const {filledCount, reviewCount, failedCount, results, manualFields} = response.result;
    return [[filledCount, reviewCount, failedCount], results.map(r=>[r.label,r.status,r.reason]), manualFields];
}"""


def run():
    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        tmp = stack.enter_context(TemporaryDirectory())
        pw = stack.enter_context(sync_playwright())
        context = pw.chromium.launch_persistent_context(tmp, channel="chromium", headless=True,
            args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        stack.callback(context.close)
        worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
        data = demo_data()
        data["settings"]["aiEnabled"] = False
        profile = data["profiles"][0]
        profile["basicInfo"].update(fullName="林示例", gender="男", currentCity="深圳市",
                                    email="lin@example.test", phone="13800000000")
        worker.evaluate("async d=>{await storageReady;await chrome.storage.local.set({jobAutofillData:d})}", data)
        page = context.pages[0]
        page.goto(origin + "/fixture")
        page.wait_for_timeout(350)
        cases = ["base","reset","rebuild","reveal","unmapped","nested","remount","protected","isolated"]
        for scenario in cases:
            page.evaluate(SETUP, scenario)
            result = worker.evaluate(FILL, profile)
            counts, rows, notes = result
            page.wait_for_timeout(600)
            values = page.locator("form").first.evaluate("f=>Object.fromEntries([...f.elements].map(n=>[n.id,n.value]))")
            if scenario=='base': assert counts==[3,0,0] and values['z']=='lin@example.test', result
            elif scenario=='reset': assert counts[0]==0 and counts[1]==3 and all(not v for v in values.values()), result
            elif scenario=='rebuild': assert values['z']=='lin@example.test' and counts==[3,0,0], result
            elif scenario=='reveal': assert values['w']=='13800000000' and counts==[4,0,0], result
            elif scenario=='unmapped': assert ['校内推荐序号','needs_review','unrecognized_field'] in rows, result
            elif scenario=='nested':
                assert page.locator('#city').input_value()=='深圳市' and page.frame_locator('iframe').locator('#phone').input_value()=='13800000000', result
            elif scenario=='remount': assert not values['x'] and counts==[2,1,0], result
            elif scenario=='isolated': assert any('嵌入区域无法检查' in note for note in notes), result
            elif scenario=='protected': assert counts==[3,0,0] and not page.locator('[type=password]').input_value(), result
            print("PASS", scenario)
        print(f"passed={len(cases)} failed=0")


if __name__ == "__main__":
    run()
