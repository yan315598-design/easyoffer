"""Check final form values, including neighboring fields that must remain untouched."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK, EXT, chrome_path, demo_data


def run(extension):
    scripts = json.loads((extension / 'manifest.json').read_text(encoding='utf-8'))['content_scripts'][0]['js']
    profile = demo_data()['profiles'][0]
    basic = profile['basicInfo']
    name, phone, email = (basic[k] for k in ('fullName', 'phone', 'email'))
    cases = [
        ('explicit-label-in-shared-wrapper',
         '<div class="form-item"><label for="n">姓名</label><input id="n"><input placeholder="请输入手机号码">'
         '<input placeholder="请输入联系邮箱"><input placeholder="备注"></div>', [name, phone, email, '']),
        ('unlinked-title-in-shared-wrapper',
         '<div class="el-form-item"><div class="el-form-item__label">姓名</div>'
         '<input placeholder="请输入姓名"><input placeholder="请输入邮箱"></div>', [name, email]),
        ('mixed-control-types', '<div class="form-item"><span class="form-label">姓名</span>'
         '<input><input type="email"></div>', [name, email]),
        ('nested-multiple-inputs', '<label>姓名<input><input placeholder="请输入手机号"></label>', [name, phone]),
        ('label-for-a-different-sibling', '<input id="p" placeholder="请输入手机号"><label for="n">姓名</label>'
         '<input type="email"><input id="n">', [phone, email, name]),
        ('inconsistent-label-and-type', '<label>姓名<input type="email"></label>', ['']),
        ('personal-label-variants', '<label>本人姓名<input></label><label>联系邮箱<input></label>'
         '<input placeholder="请输入您的姓名"><label>备用邮箱<input type="email"></label>'
         '<label>紧急联系人邮箱<input type="email"></label>', [name, email, name, '', '']),
        ('organization-name-versus-address',
         '<label>实习单位地址<input></label><label>父亲工作单位地址<input></label><label>学校地址<input></label>'
         '<label>实习单位<input></label>', ['', '', '', profile['workExperience'][0]['company']]),
        ('birth-month-text', '<label>出生年月<input></label><label>出生日期<input type="date"></label>',
         [basic['birthDate'][:7], basic['birthDate']]),
        ('birth-month-formats',
         '<label>出生年月<input placeholder="YYYY年MM月"></label><label>出生年月<input placeholder="YYYYMM" maxlength="6"></label>'
         '<label>出生年月<input placeholder="YYYY/MM"></label><label>出生年月<input placeholder="YYYY.MM"></label>',
         ['2001年08月', '200108', '2001/08', '2001.08']),
        ('moka-fields', '<section data-nav-id="block-basicInfo"><div class="apply-field-phone">'
         '<span class="title-1">手机号码</span><input placeholder="请填写手机号"></div>'
         '<div class="apply-field-mail"><label>联系邮箱<input></label></div>'
         '<div class="apply-field-date"><span class="title-2">出生日期</span><input type="date"></div>'
         '<div class="apply-field-other"><label>紧急联系人邮箱<input type="email"></label></div></section>',
         [phone, email, basic['birthDate'], '']),
    ]
    passed = failed = 0

    def check(key, actual, expected):
        nonlocal passed, failed
        if actual == expected:
            passed += 1
        else:
            failed += 1
            print(f'FAIL {key}: {actual!r} != {expected!r}')

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_page()
        page.add_init_script('window.__CAPYBARA_DEMO__={profiles:[],settings:{}};' + CHROME_MOCK)

        def load(body):
            page.route('**/form', lambda route: route.fulfill(content_type='text/html;charset=utf-8',
                       body='<meta charset=utf-8><form>' + body + '</form>'), times=1)
            page.goto('https://fixture.example.test/form')
            for script in scripts:
                page.add_script_tag(path=extension / script)

        for key, body, expected in cases:
            load(body)
            actual = page.evaluate("""async profile => {
                const result = await fillForm(profile, {mode:'incremental'});
                const fields = Array.from(document.querySelector('form').elements).filter(el => el.matches('input'));
                return fields.map(el => [el.value, result.results.some(r => r.element === el && r.status === 'filled')]);
            }""", profile)
            check(key, actual, [[value, bool(value)] for value in expected])

        for change in ['input', 'label', 'handwritten', 'sibling']:
            load('<label>请描述职业规划<textarea></textarea></label><label>其他问题<textarea></textarea></label>')
            actual = page.evaluate("""async change => {
                const ref = snapshotAiQuestionFields()[0], original = ref.element, label = original.closest('label');
                const replacement = original.cloneNode();
                if (change === 'label') label.replaceWith(label.cloneNode(true));
                else {
                    original.replaceWith(replacement);
                    if (change === 'handwritten') replacement.value = '用户输入';
                    if (change === 'sibling') label.append(document.createElement('textarea'));
                }
                const outcome = await writeAndVerifyAiAnswer(ref, '合成草稿', new AbortController().signal);
                return [!!outcome.success, ...Array.from(document.querySelectorAll('form textarea'), el => el.value)];
            }""", change)
            wanted = {'input': [True, '合成草稿', ''], 'handwritten': [False, '用户输入', ''],
                      'label': [False, '', ''], 'sibling': [False, '', '', '']}
            check('rerender-' + change, actual, wanted[change])
        browser.close()
    print(f'passed={passed} failed={failed}')
    return not failed


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--extension', type=Path, default=EXT)
    raise SystemExit(not run(parser.parse_args().extension.resolve()))
