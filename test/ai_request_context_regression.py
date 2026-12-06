"""Exercise the production AI transport with synthetic profiles and a local response stub."""
from copy import deepcopy
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from regression_support import EXT, demo_data


def run():
    checks = []
    def check(label, ok):
        checks.append(bool(ok))
        print('PASS' if ok else 'FAIL', label, flush=True)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(tmp, channel='chromium', headless=True,
            args=[f'--disable-extensions-except={EXT}',f'--load-extension={EXT}'])
        try:
            wk = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
            data = demo_data()
            a = data['profiles'][0]
            b = deepcopy(a)
            a.update(id='fixture-a', name='合成 A')
            b.update(id='fixture-b', name='合成 B')
            data.update(profiles=[a,b], activeProfileId=a['id'])
            data['settings'].update(aiEnabled=True, aiSmartFill=True, aiProvider='deepseek', aiApiKey='synthetic-token',
                                    aiApiUrl='', aiModel='synthetic-model')
            wk.evaluate("""async data=>{await storageReady; await chrome.storage.local.set({jobAutofillData:data});
              self.probe={calls:[], hold:false}; self.fetch=async(url,init)=>{
                probe.calls.push([new URL(url).hostname, init.redirect, init.credentials]);
                if(probe.hold) await new Promise(r=>{probe.release=r});
                if(probe.busy){probe.busy=false;return new Response('{"error":{"message":"busy"}}',{status:503})}
                return new Response(JSON.stringify({choices:[{message:{content:'mock reply'}}]}));
              }}""", data)
            p = ctx.pages[0]
            p.add_init_script("""self.probe={calls:0}; self.fetch=async()=>{probe.calls++;
                return new Response('{"data":[{"id":"synthetic-model"}]}')};""")
            p.goto(wk.url.split('/scripts/')[0]+'/options/options.html#settings')
            expect(p.locator('#aiProvider')).to_have_value('deepseek')
            nopt=p.evaluate('probe.calls')
            models=p.evaluate("""async()=>{const s=collectAiSettingsFromDom();
              return resumeParser.listModels(optionsAiIntent(s,'model_list',null))}""")
            check('workspace model list reaches the approved destination',models==['synthetic-model'] and p.evaluate('probe.calls')==nopt+1)
            def revision():
                return wk.evaluate("async()=>currentAiRevision(await storageManager.getSettings())")
            def request(key, **changes):
                return dict(dict(action='aiGenerate', requestId=key, aiRevision=revision(), purpose='open_question',
                                 profileId='fixture-a', prompt='合成问题', maxTokens=1000), **changes)
            def send(msg):
                return p.evaluate('msg=>chrome.runtime.sendMessage(msg)',msg)
            def calls():
                return wk.evaluate('probe.calls.length')
            ok = send(request('positive'))
            check('current purpose and profile reach only configured provider', ok.get('text')=='mock reply' and
                  wk.evaluate("probe.calls[0].join('|')")== 'api.deepseek.com|error|omit')
            n = calls()
            for key, extra in [('unknown purpose', {'purpose':'other'}), ('wrong owner', {'profileId':'fixture-b'}),
                               ('unbound settings', {'aiRevision':''}), ('missing action id', {'requestId':''})]:
                check(key+' blocked before transport', not send(request(key, **extra))['success'] and calls()==n)
            old = request('old-provider')
            wk.evaluate("async()=>storageManager.updateSettings({aiApiKey:'synthetic-replacement'})")
            check('stale credential blocked before transport', not send(old)['success'] and calls()==n)
            wk.evaluate('probe.busy=true')
            p.evaluate("msg=>{window.pending=chrome.runtime.sendMessage(msg)}",request('retry'))
            for _ in range(100):
                if calls()>n: break
                p.wait_for_timeout(10)
            wk.evaluate("async()=>storageManager.updateSettings({aiApiKey:'synthetic-for-retry'})")
            check('configuration change blocks retry after provider busy response',not p.evaluate('pending')['success'] and calls()==n+1)
            def hold(key):
                wk.evaluate('probe.hold=true;probe.release=null')
                p.evaluate("msg=>{window.pending=chrome.runtime.sendMessage(msg)}",request(key))
                for _ in range(100):
                    if wk.evaluate('!!probe.release'): break
                    p.wait_for_timeout(30)
                else: raise RuntimeError('mock fetch not reached')
            hold('cancel')
            send(dict(action='cancelAiGenerate',requestId='cancel'))
            wk.evaluate('probe.release()')
            check('cancelled model reply discarded', not p.evaluate('pending')['success'])
            hold('switch')
            wk.evaluate("async()=>{await storageManager.setActiveProfile('fixture-b');probe.release()}")
            check('late reply for prior active profile discarded', not p.evaluate('pending')['success'])
            nopt = p.evaluate('probe.calls')
            outcome = p.evaluate("""async()=>{const settings=collectAiSettingsFromDom();
              const guard=optionsAiIntent(settings,'hr_greeting', 'fixture-a');
              try {await resumeParser.chat(guard,[{role:'user',content:'素材'}]);return false} catch {return true}}""")
            check('workspace stale draft blocked before sending material',outcome and p.evaluate('probe.calls')==nopt)
        finally:
            ctx.close()
    print(f'passed={sum(checks)} failed={len(checks)-sum(checks)}')
    return all(checks)

if __name__=='__main__':
    raise SystemExit(not run())
