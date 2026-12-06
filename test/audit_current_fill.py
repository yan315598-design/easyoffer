"""Check retained values against the assistant's result using only synthetic local forms."""
import argparse
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def select(key, choices):
    return '<select id="%s"><option value="">请选择</option>%s</select>' % (
        key, ''.join(f'<option>{v}</option>' for v in choices))


def date_form(wrapped):
    years, months = range(2018, 2027), range(1, 13)
    row = '<div style="display:%s;padding:4px 0 22px 0">%s%s%s</div>'
    return ('<section data-profile-section="education"><h2>教育经历</h2>' +
            row % ('block' if wrapped else 'inline', '入学时间', select('sy', years), select('sm', months)) +
            row % ('block' if wrapped else 'inline', '毕业时间', select('ey', years), select('em', months)) + '</section>')


def mail_form(special):
    def item(label, body):
        return f'<div class="ant-form-item"><label class="ant-form-item-label">{label}</label>{body}</div>'
    return ('<form>' + item('姓名', '<input id="form_item_name">') +
            (item('出生日期', '<input id="form_item_birthday" type="date">') if special else '') +
            item('邮箱','<input id="mail" type="email" required value="invalid">') + '</form>')


def moka_dates(swap):
    schools = ['甲示例学校','乙示例学校']
    if swap:
        schools.reverse()
    parts = ['<section data-nav-id="block-educationInfo"><h2>教育经历</h2>']
    for i, school in enumerate(schools):
        parts.append(f'<article class="apply-fields-row"><label>学校<input readonly value="{school}"></label>' +
                     '<div class="month-range-select">' +
                     ''.join(f'<input id="r{i}{field}" type="text">' for field in ['sy','sm','ey','em']) +
                     '</div></article>')
    return ''.join(parts) + '</section>'


def moka_select(duplicate):
    def option(key, campus):
        return f'<div class="sd-Menu-container-item" data-key="{key}"><span class="sd-Menu-content-item-t"><b>甲示例学校</b><small>{campus}</small></span></div>'
    first=option('01','东校区')
    second=option('02','西校区') if duplicate else ''
    return '''<section data-profile-section="education"><h2>教育经历</h2><div class="form-item"><label for="schoolBox">学校</label><div class="sd-Select-container-testid">
      <input id="schoolBox" role="combobox" readonly><span class="sd-Input-display-value-t"></span>
      <div class="sd-Select-menu-items" hidden>FIRSTSECOND</div>
    </div></div></section><script>
      const field=document.querySelector('#schoolBox'), menu=document.querySelector('.sd-Select-menu-items');
      field.onclick=()=>{menu.hidden=false;field.setAttribute('aria-expanded','true')};
      for(const option of menu.children)option.onclick=()=>{
        document.querySelector('.sd-Input-display-value-t').textContent=option.querySelector('b').textContent;
        document.body.dataset.choice=option.dataset.key;menu.hidden=true;field.setAttribute('aria-expanded','false')
      };
    </script>'''.replace('FIRST',first).replace('SECOND',second)


def run(repo):
    sys.path.insert(0, str(repo/'test'))
    from regression_support import chrome_path, CHROME_MOCK, read_content_assets
    ext = repo / 'job-autofill-assistant'
    scripts = read_content_assets()[1]
    basic = {'basicInfo': {'fullName':'林示例', 'birthDate':'2000-01-02','email':'a@example.test','ethnicity':'汉族'}}
    edu = {'education':[{'school':'甲示例学校', 'startDate':'2019-09','endDate':'2023-06'},
                        {'school':'乙示例学校', 'startDate':'2023-10','endDate':'2025-07'}]}
    checks = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(),headless=True)
        page=browser.new_page()
        page.add_init_script('window.__CAPYBARA_DEMO__={profiles:[],settings:{}};'+CHROME_MOCK)
        markup=''
        page.route('**/*',lambda route:route.fulfill(body='<!doctype html><meta charset="utf-8">'+markup,content_type='text/html'))
        def fill(name, body, profile, valid, mode='incremental'):
            nonlocal markup
            markup=body
            page.goto('https://fixture.example.test/'+name)
            for path in scripts:
                page.add_script_tag(path=ext/path)
            r=page.evaluate("""async ([profile,mode])=>{
              const r=await fillForm(profile,{mode});
              return {values:Object.fromEntries(Array.from(document.querySelectorAll('input,select'), e=>[e.id,e.value])),
                choice:document.body.dataset.choice,
                rows:r.results.map(x=>[x.element?.id,x.status,x.reason]),manual:r.manualFields||[],valid:document.querySelector('form')?.checkValidity()};
            }""",[profile,mode])
            print(name,json.dumps(r,ensure_ascii=False),flush=True)
            checks.append((name,bool(valid(r))))
        for wrap in [False,True]:
            fill('education-dates-'+('stacked' if wrap else 'single-line'),date_form(wrap),
                 {'education':edu['education'][:1]},lambda r:[r['values'][k] for k in ('sy','sm','ey','em')]==['2019','9','2023','6'])
        for special in [False,True]:
            fill('invalid-email-'+('site' if special else 'generic'),mail_form(special),basic,
                 lambda r:r['values']['mail']=='invalid' and not r['valid'] and
                 any(row[0]=='mail' and row[1]=='needs_review' for row in r['rows']))
        for swap in [False,True]:
            fill('moka-dates-'+('swapped' if swap else 'aligned'),moka_dates(swap),edu,
                 lambda r: [r['values'].get('r0sy'),r['values'].get('r1sy')]==(['2023','2019'] if swap else ['2019','2023']))
        for dupe in [False,True]:
            fill('moka-list-'+('same-label' if dupe else 'unique'),moka_select(dupe),{'education':edu['education'][:1]},
                 lambda r:r.get('choice') is None and any(row[1]=='needs_review' for row in r['rows']) if dupe else r.get('choice')=='01')
        for required,mode in [(False,'incremental'),(True,'incremental'),(True,'full')]:
            markup='<form><label>姓名<input id="fullname"></label><label>简历附件<input type="file" id="attachment" '+('required' if required else '')+' accept=".pdf"></label></form>'
            fill('resume-attachment-'+('required' if required else 'optional')+'-'+mode,markup,basic,
                 lambda r:r['valid']==(not required) and (any(row[:2]==['attachment','needs_review'] for row in r['rows'])
                    or any('附件' in msg for msg in r['manual']))==required,mode)
        browser.close()
    for name,ok in checks:
        print('PASS' if ok else 'FAIL',name)
    print(f'passed={sum(ok for _,ok in checks)} failed={sum(not ok for _,ok in checks)}')
    return all(ok for _,ok in checks)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--repo', type=Path, required=True)
    sys.exit(not run(cli.parse_args().repo.resolve()))
