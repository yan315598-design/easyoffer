"""Browser regression for committed form values. All pages and records are synthetic."""
from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def run_tests():
    _, scripts, _ = read_content_assets()
    checks = {}
    fixture = """<!doctype html><meta charset=utf-8>
    <label for=g>性别</label><input id=g role=combobox aria-controls=opts>
    <label for=email>邮箱</label><input id=email type=email>
    <label for=n>学历</label><select id=n><option value="">请选择</option><option value=b>本科</option></select>
    <label for=m>意向城市</label><select id=m multiple><option selected>杭州</option><option>北京</option><option>深圳</option></select>
    <label for=d>生日</label><input type=date id=d>
    <label for=t>说明</label><input id=t>
    <label for=c>是否有经验</label><input type=checkbox id=c>
    <button id=b role=combobox aria-controls=rich>请选择语言</button>
    <ul id=rich role=listbox hidden><li role=option aria-labelledby=title><span id=title>英语</span><small>可使用英语沟通</small></li></ul>
    <script>
      let model = '', clicks = 0, queries = 0, mode = 'accept';
      const gender=document.querySelector('#g'), btn=document.querySelector('#b'), rich=document.querySelector('#rich');
      gender.oninput = () => {
        document.querySelector('#opts')?.remove();
        if(!gender.value) return;
        queries++;
        const list = Object.assign(document.createElement('ul'), {id:'opts'});
        list.setAttribute('role','listbox');
        const item = Object.assign(document.createElement('li'), {textContent:'Female (F)'});
        item.setAttribute('role','option'); item.setAttribute('aria-label','女');
        list.append(item); document.body.append(list);
        item.onclick = () => {
          clicks++;
          if(mode === 'reject') return;
          model='female'; item.setAttribute('aria-selected','true'); list.hidden=true;
        };
      };
      btn.onclick=()=>rich.hidden=false;
      rich.firstElementChild.onclick=()=>{btn.textContent='英语';rich.hidden=true;};
    </script>"""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route('**/*', lambda route: route.fulfill(body=fixture, content_type='text/html; charset=utf-8'))
        page.add_init_script("window.__CAPYBARA_DEMO__={profiles:[],settings:{}};" + CHROME_MOCK)
        def fresh():
            page.goto('https://fixture.example.test/form')
            for script in scripts:
                page.add_script_tag(path=str(EXT / script))
        def fill(target, value):
            return page.evaluate("([id,v])=>fillField(document.getElementById(id),v,{openTimeoutMs:250})", [target, value])
        fresh()
        checks['remote lookup and accessible option name'] = fill('g', '女') and page.evaluate("model==='female' && queries===1 && clicks===1")
        checks['decorated accessible option and button trigger'] = fill('b', '英语') and page.locator('#b').inner_text() == '英语'
        checks['native selection'] = fill('n', '本科') and page.locator('#n').input_value() == 'b'
        page.eval_on_selector('#n', "e=>{e.value='';e.onchange=()=>setTimeout(()=>e.value='',40)}")
        checks['native rollback'] = not fill('n','本科') and page.locator('#n').get_attribute('data-easyoffer-write-reason') == 'value_reset'
        checks['native additive multiple'] = fill('m',['北京','深圳']) and page.eval_on_selector('#m','e=>Array.from(e.selectedOptions,o=>o.label)') == ['杭州','北京','深圳']
        page.eval_on_selector('#m','e=>{for(const o of e.options)o.selected=o.label==="杭州"}')
        checks['native multiple all or none'] = not fill('m',['北京','伦敦']) and page.eval_on_selector('#m','e=>Array.from(e.selectedOptions,o=>o.label)') == ['杭州']
        checks['native date lacks requested precision'] = not fill('d','2001-03') and not page.locator('#d').input_value()
        checks['invalid calendar day'] = not fill('d','2023-02-29') and not page.locator('#d').input_value()
        checks['leap day'] = fill('d','2024-02-29') and page.locator('#d').input_value() == '2024-02-29'
        page.eval_on_selector('#t',"e=>e.onchange=()=>setTimeout(()=>e.value='其他',30)")
        checks['delayed text replacement'] = not fill('t','示例') and page.locator('#t').get_attribute('data-easyoffer-write-reason') == 'value_reset'
        checks['unknown checkbox choice'] = not fill('c','其他资料') and not page.locator('#c').is_checked()
        fresh()
        page.evaluate("mode='reject'")
        result=page.evaluate("()=>fillForm({basicInfo:{gender:'女',email:'demo@example.test'}},{mode:'incremental'})")
        checks['rejected search text and next field'] = (page.evaluate("model==='' && clicks===1") and not page.locator('#g').input_value()
            and page.locator('#email').input_value()=='demo@example.test' and any(r['status']=='needs_review' and r['reason']=='selection_unconfirmed' for r in result['results']))
        fresh()
        page.evaluate("document.querySelector('#g').setAttribute('aria-controls','unknown');document.querySelector('#rich').hidden=false")
        checks['other open portal not clicked'] = not fill('g','英语') and page.locator('#b').inner_text() == '请选择语言'
        fresh()
        page.evaluate("document.querySelector('#g').value='保留已有内容'")
        checks['preserve existing unverified selection'] = not fill('g','女') and page.locator('#g').input_value()=='保留已有内容'
        fresh()
        page.evaluate("""() => {
            b.removeAttribute('aria-controls'); b.onclick=()=>{
                for(let i=0;i<2;i++){const box=document.createElement('ul'); box.setAttribute('role','listbox');
                box.innerHTML='<li role=option>英语</li>'; box.firstChild.onclick=()=>b.textContent='英语';document.body.append(box)}
            }
        }""")
        checks['two newly opened candidate menus'] = not fill('b','英语') and page.locator('#b').inner_text()=='请选择语言'
        fresh()
        # The parent has an open list with the same id; the field and its option live in a different tree.
        page.evaluate("document.querySelector('#rich').hidden=false")
        template="""<input id=field aria-label=语言 role=combobox aria-controls=rich readonly><ul id=rich role=listbox hidden><li role=option>法语</li></ul>"""
        for nested in ['shadow', 'iframe']:
            outcome=page.evaluate("""async ([nested,template])=>{
                const host=document.createElement(nested==='shadow'?'div':'iframe');document.body.append(host);
                const root=nested==='shadow'?host.attachShadow({mode:'open'}):host.contentDocument;
                (nested==='shadow'?root:root.body).innerHTML=template;
                const f=root.getElementById('field'), panel=root.getElementById('rich');
                f.onclick=()=>{panel.hidden=false};panel.firstChild.onclick=()=>{f.value='法语';panel.hidden=true};
                const ok=await fillField(f,'法语',{openTimeoutMs:250});
                return ok && f.value==='法语' && document.querySelector('#b').textContent==='请选择语言';
            }""",[nested,template])
            checks['portal owner in '+nested] = outcome
        fresh()
        page.eval_on_selector('#t',"e=>e.onchange=()=>setTimeout(()=>e.replaceWith(e.cloneNode()),30)")
        checks['detached input'] = not fill('t','示例')
        fresh()
        page.evaluate("""document.body.insertAdjacentHTML('beforeend','<fieldset><legend>语言</legend><label><input type=checkbox name=languages value=zh checked>中文</label><label><input id=en type=checkbox name=languages value=en>英语</label><label><input id=fr type=checkbox name=languages value=fr>法语</label></fieldset>')""")
        checks['checkbox group validates before click'] = not fill('en',['英语','其他']) and not page.locator('#en').is_checked()
        checks['checkbox group preserves existing choices'] = fill('en',['英语','法语']) and page.locator('[name=languages]:checked').count() == 3
        fresh()
        page.evaluate("""() => {
            const wrap=document.createElement('div');wrap.className='el-select';
            wrap.innerHTML='<input id=slow readonly role=combobox aria-label=语言 aria-controls=slowMenu>';
            const menu=document.createElement('ul');menu.id='slowMenu';menu.setAttribute('role','listbox');menu.hidden=true;
            document.body.append(wrap,menu);const f=wrap.firstChild;
            f.onclick=()=>{menu.hidden=false;menu.innerHTML='<li role=option>中文</li>';
              setTimeout(()=>{let x=menu.appendChild(document.createElement('li'));x.setAttribute('role','option');
                x.textContent='英语';x.onclick=()=>{f.value='英语';menu.hidden=true}},110)};
        }""")
        checks['partially loaded Element menu'] = fill('slow','英语') and page.locator('#slow').input_value()=='英语'
        for variant in ['far', 'duplicate', 'abort']:
            fresh()
            page.evaluate("""variant=>{
                const f=document.body.appendChild(document.createElement('input'));f.id='virtual';f.readOnly=true;
                f.setAttribute('role','combobox');f.setAttribute('aria-label','技能');f.setAttribute('aria-controls','vmenu');
                const menu=document.body.appendChild(document.createElement('div'));
                menu.id='vmenu';menu.style.cssText='height:96px;overflow:auto;position:relative;width:200px';
                menu.setAttribute('role','listbox');menu.hidden=true;
                const spacer=menu.appendChild(document.createElement('div'));spacer.style.height='480px';
                window.virtualClicks=0;
                function render(){
                    spacer.replaceChildren(); const first=Math.min(17,Math.floor(menu.scrollTop/24));
                    for(let n=first;n<Math.min(20,first+5);n++){
                        const o=spacer.appendChild(document.createElement('div'));o.setAttribute('role','option');
                        o.setAttribute('aria-posinset',String(n+1));o.setAttribute('aria-setsize','20');
                        o.style.cssText='position:absolute;height:24px;top:'+(n*24)+'px';
                        o.textContent=n===15 || (n===2 && variant==='duplicate')?'编程':'技能'+n;
                        o.onclick=()=>{window.virtualClicks++;f.value=o.textContent;menu.hidden=true};
                    }
                }
                menu.onscroll=render;f.onclick=()=>{menu.hidden=false;render()};
                window.virtualAbort=new AbortController();
                if(variant==='abort')menu.addEventListener('scroll',()=>virtualAbort.abort(),{once:true});
            }""",variant)
            ok=page.evaluate("""()=>fillField(document.querySelector('#virtual'),'编程',{openTimeoutMs:1000,signal:virtualAbort.signal})
                    .catch(e=>e.name==='AbortError'?false:Promise.reject(e))""")
            checks['virtual list '+variant] = (ok and page.evaluate('virtualClicks===1')) if variant=='far' else (not ok and page.evaluate('virtualClicks===0'))
        checks['no runtime errors'] = not errors
        browser.close()
    for name, ok in checks.items():
        if not ok:
            print('FAIL', name)
    print(f'PASS {sum(checks.values())}, FAIL {len(checks)-sum(checks.values())}')
    return all(checks.values())


if __name__ == '__main__':
    raise SystemExit(0 if run_tests() else 1)
