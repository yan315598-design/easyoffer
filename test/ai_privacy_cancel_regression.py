"""Run the actual extension/sidebar against a local form and an intercepted model transport."""
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, demo_data, start_server


FORM = """<!doctype html><meta charset="utf-8"><form>
<section data-profile-section="basicInfo"><h2>基本信息</h2>
<label>擅长的工具类型<input id=tool></label>
<label>第二种工具类型<input id=invalid></label>
<label>请说明期望薪资<textarea id=salary></textarea></label>
<label>请写出本人诚信承诺<textarea id=declaration></textarea></label>
<label>推荐人姓名<input id=referrer></label></section>
<section><label>归属不明代码<input id=unknown></label></section>
<label>请介绍职业规划<textarea id=draft></textarea></label></form>"""

MOCK = """() => {
  const env=globalThis.auditAI={requests:[],held:null,aborted:false,hold:false};
  globalThis.fetch=async (_url,init)=>{
    if(!init?.body) throw Error('unexpected network request');
    const req=JSON.parse(init.body), messages=req.messages, user=messages.at(-1).content;
    env.requests.push(messages);
    const respond = content => new Response(JSON.stringify({choices:[{message:{content}}]}));
    if(user.startsWith('[')){
      const rows=JSON.parse(user), result=rows.map(row=>({position:row.position,
        ref:row.label.includes('第二')?'familyMembers.phone':'basicInfo.specialSkills'}));
      return respond(JSON.stringify(result));
    }
    if(env.hold){
      env.hold=false;
      init.signal?.addEventListener('abort',()=>env.aborted=true,{once:true});
      // Intentionally simulate a transport which eventually returns despite abort.
      return new Promise(resolve=>env.held=()=>resolve(respond('迟到的旧草稿')));
    }
    return respond('新草稿，根据岗位方向整理计划。');
  };
}"""


def wait_for(check):
    end = monotonic() + 10
    while not check():
        assert monotonic() < end, 'condition not reached'
        sleep(.04)


def run():
    passed = 0
    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        tmp = stack.enter_context(TemporaryDirectory())
        pw = stack.enter_context(sync_playwright())
        ctx = pw.chromium.launch_persistent_context(tmp, channel="chromium", headless=True,
            args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        stack.callback(ctx.close)
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
        worker.evaluate(MOCK)
        data = demo_data()
        data["settings"].update(aiEnabled=True, aiSmartFill=True, aiApiKey="fixture-key", aiProvider="deepseek")
        profile = data["profiles"][0]
        profile["basicInfo"].update(fullName="AI隐私模拟姓名", idCard="SYNTH_ID_PRIVATE", health="SYNTH_HEALTH_PRIVATE",
                                    specialSkills="fixture-tool-answer")
        profile["familyMembers"] = [dict(name="SYNTH_FAMILY_PRIVATE",phone="SYNTH_PHONE_PRIVATE")]
        profile["commonAnswers"] = {"careerGoal":"希望学习定量分析；备注 SYNTH_ID_PRIVATE"}
        profile["projects"] = [dict(name="不相关项目", description="SYNTH_UNRELATED_PRIVATE")]
        worker.evaluate("async data=>{await storageReady;await chrome.storage.local.set({jobAutofillData:data})}",data)
        form = ctx.pages[0]
        form.route("**/audit-form", lambda r:r.fulfill(content_type="text/html;charset=utf-8",body=FORM))
        form.goto(origin+"/audit-form")
        panel=ctx.new_page()
        panel.goto(worker.url.split("/scripts/")[0]+"/popup/popup.html")
        form.bring_to_front()
        click = lambda loc: loc.evaluate("b=>b.click()")
        expect(panel.locator("#pageStatus")).to_have_class("page-status is-ready")
        click(panel.locator('[data-sidebar-view="fill"]'))
        click(panel.locator('#aiFillBtn'))
        expect(form.locator('#tool')).to_have_value("fixture-tool-answer",timeout=15000)
        passed += 1
        expect(form.locator('#invalid')).to_have_value("")
        expect(form.locator('#unknown')).to_have_value("")
        for key in ("salary","declaration","referrer"):
            expect(form.locator("#"+key)).to_have_value("")
        passed += 1
        expect(form.locator('#draft')).to_have_value('新草稿，根据岗位方向整理计划。')
        expect(panel.locator('#sidebarDetails')).to_contain_text("职业规划")
        passed += 1
        history=worker.evaluate("auditAI.requests.map(req=>req.at(-1).content)")
        assert any('basicInfo.specialSkills' in msg and '归属不明代码' not in msg and 'fixture-tool-answer' not in msg
                   and 'familyMembers.phone' not in msg for msg in history)
        assert any('希望学习定量分析' in msg for msg in history)
        assert not any(term in msg for msg in history for term in ("期望薪资","诚信承诺","推荐人姓名"))
        assert not any(secret in msg for msg in history for secret in
                       ("AI隐私模拟姓名","SYNTH_ID_PRIVATE","SYNTH_HEALTH_PRIVATE","SYNTH_FAMILY_PRIVATE",
                        "SYNTH_PHONE_PRIVATE","SYNTH_UNRELATED_PRIVATE","fixture-tool-answer"))
        passed += 1
        worker.evaluate("auditAI.hold=true")
        form.locator('#draft').fill("")
        click(panel.locator('#aiFillBtn'))
        wait_for(lambda:worker.evaluate("!!auditAI.held"))
        click(panel.locator('#sidebarCancel'))
        wait_for(lambda:worker.evaluate("auditAI.aborted"))
        expect(panel.locator('#aiFillBtn')).to_be_enabled()
        passed += 1
        click(panel.locator('#aiFillBtn'))
        expect(form.locator('#draft')).to_have_value('新草稿，根据岗位方向整理计划。')
        worker.evaluate("auditAI.held()")
        wait_for(lambda:worker.evaluate("pendingAiRequests.size===0"))
        expect(form.locator('#draft')).to_have_value('新草稿，根据岗位方向整理计划。')
        passed += 1
    print(f"passed={passed} failed=0")


if __name__=="__main__":
    run()
