"""Use a local form and synthetic profiles to check the meaning of values actually written."""
import json
from playwright.sync_api import sync_playwright
from regression_support import EXT, chrome_path, CHROME_MOCK


def main():
    outcomes = []

    def check(label, value):
        outcomes.append(bool(value))
        print("PASS" if value else "FAIL", label, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path())
        try:
            page = browser.new_page()
            page.add_init_script("window.__CAPYBARA_DEMO__={profiles:[],settings:{}};" + CHROME_MOCK)
            url = 'http://application.example.test/local'
            fixture = ''
            page.route('**/*', lambda route: route.fulfill(content_type='text/html;charset=utf-8', body=fixture)
                       if route.request.url == url else route.abort())
            scripts = json.loads((EXT / 'manifest.json').read_text(encoding='utf-8'))['content_scripts'][0]['js']

            def load(html):
                nonlocal fixture
                fixture = '<form>' + html + '</form>'
                page.goto(url)
                for script in scripts:
                    page.add_script_tag(path=EXT / script)

            def fill(profile, mode):
                return page.evaluate("""async ([profile,mode]) => {
                  const result = await fillForm(profile,{mode});
                  return {values:Object.fromEntries([...document.querySelectorAll('form input[id]')].map(e=>[e.id,e.value])),
                    review:result.results.filter(r=>r.status==='needs_review').map(r=>r.element?.id)};
                }""", [profile, mode])

            for mode in ('full', 'incremental'):
                load("""<section data-profile-section="education"><h2>教育经历</h2><div class="repeat-row">
                    <label>学校<input id="school"></label><label>GPA<input id="grade" type="number" max="4" step="0.1"></label>
                    <div class="form-group"><label for="percentage">平均分</label><input type="number" id="percentage">
                    <small>请按百分制填写</small></div></div></section>
                    <label>现居国家<input id="country"></label><label>国籍<input id="nationality"></label>
                    <label>国家区号<input id="code" type="tel" autocomplete="tel-country-code"></label>
                    <label>分机<input id="extension" type="tel"></label><label>本地号码<input id="phone" type="tel" autocomplete="tel-national"></label>""")
                profile = {'education':[{'school':'甲学校', 'gpa':'3.7', 'gpaScale':'4'}],
                           'basicInfo':{'nationality':'中国','currentCity':'柏林','phone':'13900001234'}}
                result = fill(profile, mode)
                values = result['values']
                check(mode + ' GPA and school', values['grade'] == '3.7' and values['school'] == '甲学校')
                check(mode + ' percentage mismatch', not values['percentage'] and 'percentage' in result['review'])
                check(mode + ' nationality and residence', values['nationality'] == '中国' and not values['country'])
                check(mode + ' phone parts', not values['extension'] and not values['code'] and values['phone'] == '13900001234')
                profile['education'][0].update(gpa='86', gpaScale='100')
                profile['basicInfo']['country'] = '德国'
                result = fill(profile, mode)
                check(mode + ' explicit country and matching percentage', result['values']['country'] == '德国'
                      and result['values']['percentage'] == '86')

                load("""<label>最高学历院校<input id="school"></label><label>最高学历专业<input id="major"></label>""")
                records = [{'school':'甲学校', 'major':'本科专业', 'degree':"Bachelor's degree"},
                           {'school':'乙学校', 'major':'博士专业', 'degree':'Ph.D.'}]
                result = fill({'education':records}, mode)
                check(mode + ' mixed education levels', result['values'] == {'school':'乙学校','major':'博士专业'})
                page.locator('input').evaluate_all("els=>els.forEach(el=>el.value='')")
                result = fill({'education':records + [{'school':'外校','degree':'未定级资历'}]}, mode)
                check(mode + ' unranked education blocks selection', not any(result['values'].values()))

                load("""<section data-profile-section="patents"><h2>专利</h2><div class="repeat-row">
                    <label>专利名称<input id="name"></label><label>取得日期<input id="obtained" type="date"></label>
                    <label>申请日期<input id="ap" type="date"></label><label>授权日期<input id="gr" type="date"></label>
                    </div></section>""")
                patent = {'name':'合成专利', 'date':'2024-06-01', 'applicationDate':'2022-01-01'}
                result = fill({'patents':[patent]}, mode)
                check(mode + ' patent dates', result['values'] == {'name':'合成专利','obtained':'2024-06-01','ap':'2022-01-01','gr':''})

                load("""<h2>论文著作</h2><label>论文名称<input id="a"></label><label>发表期刊<input id="b"></label>
                    <label>论文名称<input id="c"></label><label>发表期刊<input id="d"></label>""")
                result = fill({'papers':[{'name':'论文甲','publisher':'期刊甲'}]}, mode)
                check(mode + ' flat paper rows', result['values'] == {'a':'论文甲','b':'期刊甲','c':'','d':''})
                load("""<div class="form-item"><label for="doc">证件号码</label>
                    <select aria-label="证件号码"><option>护照</option><option>身份证</option></select>
                    <input id="doc"></div>""")
                result = fill({'basicInfo':{'idCardType':'身份证','idCard':'TEST-CN'}}, mode)
                check(mode + ' compound document mismatch', not result['values']['doc'] and 'doc' in result['review'])
                result = fill({'basicInfo':{'idCardType':'护照','idCard':'TEST-PASS'}}, mode)
                check(mode + ' compound document match', result['values']['doc'] == 'TEST-PASS')

            load("""<label>证件类型<select id="docType"><option selected>护照</option><option>身份证</option></select></label>
                <label>证件号码<input id="doc"></label><label>居住国家<input id="country"></label>
                <label>平均分（百分制）<input id="gpa"></label><label>本地号码<input id="phone" type="tel" autocomplete="tel-national"></label>""")
            mapped = page.evaluate("""() => {
              function allowed(id,section,entry) {
                const el = document.getElementById(id), ref = {el,label:getClosestLabelText(el)};
                assignAiCatalog(ref,section,entry);
                return [...ref.aiCatalog.values()].map(item=>item.value);
              }
              return [allowed('doc','basicInfo',{idCardType:'身份证',idCard:'TEST-CN'}),
                allowed('doc','basicInfo',{idCardType:'护照',idCard:'TEST-PASS'}),
                allowed('country','basicInfo',{nationality:'中国'}),
                allowed('gpa','education',{gpa:'3.7',gpaScale:'4'}),
                allowed('gpa','education',{gpa:'86',gpaScale:'100'}),
                allowed('phone','basicInfo',{phone:'+49 123456'})];
            }""")
            check('mapping paths only expose a matching documented value', mapped == [[], ['TEST-PASS'], [], [], ['86'], []])
            check('age with month precision and invalid dates', page.evaluate("""()=>
              [computeAgeFromBirthDate('2000-12',new Date(2026,11,2)),computeAgeFromBirthDate('2000-12',new Date(2026,11,31)),
               computeAgeFromBirthDate('2000-12-03',new Date(2026,11,2)),computeAgeFromBirthDate('2000-11',new Date(2026,11,2)),
               computeAgeFromBirthDate('2000-02-31',new Date(2026,11,2))]""") == ['', '26', '25', '26', ''])
        finally:
            browser.close()
    print(f'passed={sum(outcomes)} failed={len(outcomes)-sum(outcomes)}')
    return all(outcomes)


if __name__ == '__main__':
    raise SystemExit(not main())
