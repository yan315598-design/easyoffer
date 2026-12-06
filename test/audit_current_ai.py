"""Check HR greeting source scope and whether an AI draft respects pause. No live API calls."""
import argparse
import json
import sys
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from playwright.sync_api import expect, sync_playwright


def run(repo):
    sys.path.insert(0, str(repo / "test"))
    from regression_support import EXT, demo_data, start_server
    observed = {}
    def wait(check):
        deadline = monotonic() + 12
        while not check():
            if monotonic() > deadline:
                raise TimeoutError("fixture condition not reached")
            sleep(.04)
    with ExitStack() as stack:
        server, origin = start_server()
        stack.callback(server.server_close)
        stack.callback(server.shutdown)
        tmp = stack.enter_context(TemporaryDirectory())
        pw = stack.enter_context(sync_playwright())
        ctx = pw.chromium.launch_persistent_context(tmp, channel="chromium", headless=True,
                viewport={"width": 1480,"height": 960}, args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        stack.callback(ctx.close)
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
        ext = worker.url.split("/scripts/")[0]
        data = demo_data()
        a = data["profiles"][0]
        a.update(id="audit-a",name="A-运营",hrGreeting="A-原版")
        a["basicInfo"].update(fullName="示例甲", idCard="SYNTH_ID_A", emergencyPhone="SYNTH_EMERGENCY_A")
        a["familyMembers"] = [{"id":"f-a","name":"SYNTH_RELATIVE_A","relation":"父亲","phone":"SYNTH_FAMILY_PHONE_A"}]
        b = deepcopy(a)
        b.update(id="audit-b",name="B-研发",hrGreeting="B-原版")
        b["basicInfo"]["fullName"] = "示例乙"
        b["basicInfo"]["idCard"] = "SYNTH_ID_B"
        data.update(activeProfileId=a["id"],profiles=[a,b])
        data["settings"].update(aiEnabled=True,aiSmartFill=True,aiApiKey="fixture",aiProvider="deepseek",aiModel="fixture-model")
        worker.evaluate("async data=>{await storageReady;await chrome.storage.local.set({jobAutofillData:data})}", data)
        worker.evaluate("""() => {const v=globalThis.audit={held:null, release:null}; globalThis.fetch= async (_url,init)=>{
            if(!init?.body) return new Response('{"data":[]}');
            const payload=JSON.parse(init.body); if(!payload.messages)throw Error('unexpected request');
            return new Promise(resolve=>{v.held=payload.messages;v.release=()=>resolve(new Response(JSON.stringify(
                {choices:[{message:{content:'已核验示例草稿'}}]})));});};}""")
        options=ctx.pages[0]
        options.add_init_script("""(()=>{const v=window.audit={messages:[],pause:false,release:null};window.fetch=async(url,init)=>{
            if(!init?.body) return new Response('{"data":[{"id":"fixture-model"}]}');
            const msg=JSON.parse(init.body).messages;if(!msg)throw Error('unexpected request');
            const text=msg.at(-1).content;v.messages.push(text);
            const answer=text.includes('SOURCE_A_ONLY')||text.includes('示例甲')?'A-模拟打招呼语':'B-模拟打招呼语';
            const done=()=>new Response(JSON.stringify({choices:[{message:{content:answer+'-'+v.messages.length}}]}));
            if(init.signal?.aborted)throw new DOMException('Aborted','AbortError');
            return v.pause?new Promise((resolve,reject)=>{
              init.signal?.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')),{once:true});
              v.release=()=>resolve(done());
            }):done();
        };})()""")
        options.goto(ext+"/options/options.html#section-parser")
        expect(options.locator("#railProfileName")).to_have_text("A-运营")
        run_button=options.locator("#regenerateGreetingBtn")
        def choose(name):
            options.locator(".nav-dropdown-item").filter(has_text=name).click()
            expect(options.locator("#railProfileName")).to_have_text(name)
        greetings = lambda:worker.evaluate("async()=>Object.fromEntries((await chrome.storage.local.get('jobAutofillData')).jobAutofillData.profiles.map(p=>[p.id,p.hrGreeting]))")
        # Positive control. Generating with the same active profile persists the mock's reply.
        run_button.click()
        wait(lambda:greetings()["audit-a"]=="A-模拟打招呼语-1")
        observed["same-profile response saved"] = True
        msg=options.evaluate("audit.messages.at(-1)")
        observed["greeting excludes unrelated ID and family details"] = not any(v in msg for v in
            ("SYNTH_ID_A","SYNTH_RELATIVE_A","SYNTH_FAMILY_PHONE_A","SYNTH_EMERGENCY_A"))
        print("included synthetic markers", [v for v in ("SYNTH_ID_A","SYNTH_RELATIVE_A","SYNTH_FAMILY_PHONE_A","SYNTH_EMERGENCY_A") if v in msg])
        # An unsaved paste for A should never become input for B's generator.
        raw="SOURCE_A_ONLY " + "仅供运营版使用的市场调研项目经历。"*6
        options.locator("#resumeText").fill(raw)
        choose("B-研发")
        run_button.click()
        wait(lambda:options.evaluate("audit.messages.length")>=2)
        expect(run_button).to_be_enabled()
        observed["B does not use A pasted source"]=("SOURCE_A_ONLY" not in options.evaluate("audit.messages.at(-1)"))
        print("after switching from pasted A and generating in B",greetings())
        # Distinct case. Switch between prompt and reply, with no pasted text.
        options.locator("#resumeText").fill("")
        choose("A-运营")
        options.evaluate("audit.pause=true")
        run_button.click()
        wait(lambda:options.evaluate("!!audit.release"))
        choose("B-研发")
        baseline=greetings()["audit-b"]
        options.evaluate("audit.release()")
        expect(run_button).to_be_enabled()
        print("after switching during request",greetings(),"previous B",baseline)
        # Use an unambiguous control independent of B's prior draft.
        observed["late A reply leaves B untouched"]=(options.locator("#hrGreetingText").input_value()==baseline)
        # Pause a real sidebar task while a remote answer is pending.
        job=ctx.new_page()
        job.route("**/audit-form",lambda r:r.fulfill(content_type="text/html;charset=utf-8",body=
            '<!doctype html><label>请介绍职业规划<textarea id="question"></textarea></label>'))
        job.goto(origin+"/audit-form")
        panel=ctx.new_page()
        panel.goto(ext+"/popup/popup.html")
        job.bring_to_front()
        click=lambda sel:panel.locator(sel).evaluate("b=>b.click()")
        expect(panel.locator("#pageStatus")).to_have_class("page-status is-ready")
        click('[data-sidebar-view="fill"]'); click("#aiFillBtn")
        wait(lambda:worker.evaluate("!!audit.held"))
        click("#sidebarPause")
        expect(panel.locator("#sidebarPause")).to_have_text("继续填入")
        worker.evaluate("audit.release()")
        job.wait_for_timeout(850)
        observed["paused open answer not written"]=not bool(job.locator("#question").input_value())
        print("while paused",panel.locator("#sidebarPause").inner_text(),job.locator("#question").input_value())
        click("#sidebarPause")
        expect(job.locator("#question")).to_have_value("已核验示例草稿")
        observed["resumed open answer ultimately saved"]=True
    print(json.dumps(observed,ensure_ascii=False,indent=2))
    print(f"passed={sum(observed.values())} failed={sum(not x for x in observed.values())}")
    return all(observed.values())


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo",type=Path,required=True)
    raise SystemExit(0 if run(parser.parse_args().repo.resolve()) else 1)
