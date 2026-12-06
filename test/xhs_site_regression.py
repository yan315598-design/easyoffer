"""Exercise the XiaoHongShu and Phoenix paths from the normal autofill entry point."""
import json
from html import escape

from playwright.sync_api import sync_playwright

from regression_support import CHROME_MOCK, EXT, chrome_path


def item(label, control):
    return f'<div class="ant-form-item"><label class="ant-form-item-label">{escape(label)}</label>{control}</div>'


def education(index, school):
    prefix = f"form_item_resumeEducationInfo_{index}_"
    return '<section class="rounded-md">' + ''.join(
        item(label, f'<input id="{prefix}{key}" value="{value}">')
        for key, label, value in [('school', '学校', school), ('city', '学校所在城市', ''), ('advisor', '导师', ''), ('gpa', 'GPA', '')]
    ) + '</section>'


def award(index):
    prefix = f"form_item_resumeAwardInfo_{index}_"
    return '<section class="rounded-md">' + ''.join(
        item(label, f'<textarea id="{prefix}{key}"></textarea>' if key == 'details' else f'<input id="{prefix}{key}">')
        for key, label in [('name', '竞赛/奖项名称'), ('rank', '获奖名次'), ('details', '获奖情况描述/链接'), ('date', '获奖时间')]
    ) + '</section>'


PROFILE = {
    'id': 'site-regression', 'basicInfo': {'fullName': '测试同学', 'phone': '13900000000',
        'gender': '女', 'idCardType': '护照', 'idCard': 'TEST123', 'birthDate': '2001-03', 'wechat': 'test_account'},
    'jobIntention': {'expectedCity': '上海 / 杭州'},
    'education': [{'school': '甲学校', 'advisor': '甲导师', 'schoolCity': '甲城市', 'gpa': '3.81'},
                  {'school': '乙学校', 'advisor': '乙导师', 'schoolCity': '乙城市', 'gpa': '3.91'}],
    'awards': [{'name': '研究奖', 'grade': '二等奖', 'description': '描述甲', 'url': 'https://example.org/r', 'date': '2025-05'},
               {'name': '设计奖', 'rank': '第3名', 'description': '描述乙', 'date': '2024-11'}],
    'projects': [{'name': '项目甲', 'description': '描述项目甲'}, {'name': '项目乙', 'description': '描述项目乙'}]
}


def xhs_html():
    return ''.join([
        item('姓名', '<input id="form_item_name">'),
        item('手机号', '<select id="prefix"><option>+86</option></select><input id="phoneNumber">'),
        item('证件号码（用于实名认证）', '<select id="docType"><option value="">请选择</option><option value="p">护照</option></select><input id="docNumber">'),
        item('性别', '<div class="ant-radio-group"><label><input type="radio" id="form_item_gender" name="gender" value="m">男</label><label><input type="radio" id="genderFemale" name="gender" value="f">女</label></div>'),
        item('意向工作城市', '<select id="city"><option value="">请选择</option><option value="hz">杭州市</option></select>'),
        item('出生年月', '<div class="ant-picker"><input id="form_item_birthday" readonly></div>'),
        item('微信号', '<input id="wechat">'),
        education(0, '乙学校'), education(1, ''), award(0), award(1),
        '<div id="projects"></div><button type="button" id="add">添加项目经历</button>',
        """<script>
        let row = 0;
        add.onclick = () => {
          const n = row++;
          const card = document.createElement('section');
          card.className = 'rounded-md';
          for (const [key, label] of [['name','项目名称'], ['desc','项目描述']]) {
            const item = document.createElement('div');
            item.className = 'ant-form-item';
            item.innerHTML = '<label class="ant-form-item-label">'+label+'</label><input id="form_item_resumeProjectInfo_'+n+'_'+key+'">';
            card.append(item);
          }
          projects.append(card);
        };
        let year = 2026;
        window.turns = 0;
        const input = document.querySelector('#form_item_birthday');
        input.onclick = () => {
          if (document.querySelector('.ant-picker-dropdown')) return;
          const panel = document.createElement('div');
          panel.className = 'ant-picker-dropdown';
          document.body.append(panel);
          function renderYears() {
            const base = Math.floor(year / 10) * 10;
            const years = Array.from({length:10}, (_,i) =>
              '<td class="ant-picker-cell-in-view" title="'+(base+i)+'">'+(base+i)+'</td>').join('');
            panel.innerHTML = '<div class="ant-picker-year-panel"><button class="ant-picker-header-super-prev-btn">上十年</button><table><tr>'+years+'</tr></table></div>';
            panel.querySelector('button').onclick = () => { year -= 10; turns++; renderYears(); };
            panel.querySelectorAll('td').forEach(td => td.onclick = () => { year = Number(td.title); renderMonths(); });
          }
          function renderMonths() {
            const target = year + '-03';
            panel.innerHTML = '<div class="ant-picker-month-panel"><button class="ant-picker-year-btn">'+year+'年</button><table><tr><td class="ant-picker-cell-in-view" title="'+target+'">3月</td></tr></table></div>';
            panel.querySelector('button').onclick = renderYears;
            panel.querySelector('td').onclick = () => { input.value = target; panel.remove(); };
          }
          renderMonths();
        };
        </script>"""
    ])


def main():
    scripts = json.loads((EXT / 'manifest.json').read_text('utf-8'))['content_scripts'][0]['js']
    passed = 0
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_page()
        page.route('http://example.test/**', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body=xhs_html()))
        page.add_init_script(CHROME_MOCK)
        page.goto('http://example.test/apply')
        for script in scripts:
            page.add_script_tag(path=EXT / script)
        run = "(p) => fillForm(p, {mode: 'full'}).then(r => ({count:r.filledCount, rows:r.results.map(x => [x.element?.id,x.status,x.reason])}))"
        result = page.evaluate(run, PROFILE)
        for selector, expected in [
            ('#form_item_name', '测试同学'), ('#phoneNumber', '13900000000'), ('#prefix', '+86'),
            ('#docType', 'p'), ('#docNumber', 'TEST123'), ('#city', 'hz'), ('#form_item_birthday', '2001-03'),
            ('#wechat', 'test_account'), ('#form_item_resumeEducationInfo_0_city', '乙城市'),
            ('#form_item_resumeEducationInfo_0_advisor', '乙导师'), ('#form_item_resumeEducationInfo_1_gpa', '3.81'),
            ('#form_item_resumeAwardInfo_0_rank', '二等奖'), ('#form_item_resumeAwardInfo_1_rank', '第3名'),
            ('#form_item_resumeAwardInfo_0_details', '描述甲\nhttps://example.org/r'), ('#form_item_resumeAwardInfo_1_date', '2024-11'),
            ('#form_item_resumeProjectInfo_1_name', '项目乙'), ('#form_item_resumeProjectInfo_1_desc', '描述项目乙')
        ]:
            actual = page.locator(selector).input_value()
            assert actual == expected, (selector, repr(actual), repr(expected), result)
            passed += 1
        assert page.locator('#genderFemale').is_checked() and page.evaluate('turns') == 2
        passed += 1
        claimed = [row[0] for row in result['rows'] if row[0]]
        assert len(claimed) == len(set(claimed)), result
        passed += 1
        assert sum(row[1] == 'filled' for row in result['rows']) == result['count']
        passed += 1
        page.evaluate("""() => {
            document.querySelector('#docNumber').value = '';
            docType.add(new Option('身份证','id'));
            docType.value = 'id';
            document.querySelector('#projects').replaceChildren();
        }""")
        page.evaluate("(p) => fillForm(p, {mode:'incremental'}).then(r=>r.filledCount)", PROFILE)
        assert page.locator('#docNumber').input_value() == '' and page.locator('#docType').input_value() == 'id'
        passed += 1
        assert not page.locator('#projects input').count()
        passed += 1
        phoenix = """<div class="ux-standard-form">
          <div class="form-item--phoenix"><div class="form-item__title">电子邮箱</div><input id="email"></div>
          <label class="form-item--phoenix"><span class="form-item__title">微信号</span><input id="social"></label>
        </div><div class="ux-standard-form">
          <div class="form-item--phoenix"><div class="form-item__title">奖项名称</div><input id="awardName"></div>
          <div class="form-item--phoenix"><div class="form-item__title">获奖级别</div><div class="phoenix-select" id="trigger">
            <input id="awardLevel"><span class="phoenix-select__tipEle"></span></div></div>
        </div>"""
        page.evaluate("(html) => document.body.innerHTML = html", phoenix)
        page.evaluate("""() => { trigger.onclick = () => setTimeout(() => {
          const panel = document.createElement('div'); panel.className = 'phoenix-selectList';
          panel.innerHTML = '<ul class="phoenix-selectList__list"><li class="phoenix-selectList__listItem"><span class="phoenix-selectList__singleLabel">院校级</span></li></ul>';
          document.body.append(panel); panel.querySelector('li').onclick = () => { trigger.querySelector('span').textContent = '院校级'; panel.remove(); };
        }, 35); }""")
        result = page.evaluate(run, {'basicInfo': {'email': 'demo@example.test', 'wechat': 'local_test'},
                                     'awards': [{'name': '演示奖项', 'level': '校级'}]})
        assert page.locator('#trigger span').text_content() == '院校级', result
        passed += 1
        assert page.locator('#social').input_value() == 'local_test', result
        passed += 1
        browser.close()
    print(f"PASS {passed}, FAIL 0")


if __name__ == '__main__':
    main()
