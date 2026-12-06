"""Exercise salary semantics from the production incremental fill entry on a local form."""
import argparse
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def run(repo):
    sys.path.insert(0, str(repo.resolve() / 'test'))
    from regression_support import EXT, CHROME_MOCK, read_content_assets, chrome_path
    stats = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        data = dict(expectedSalary='240000', salaryPeriod='年薪', salaryUnit='元', salaryCurrency='美元',
                    expectedMonthlySalary='18000')
        for name, label, hint, job, valid in [
            ('base USD', 'Expected annual salary (USD)', '', data, {'240000'}),
            ('USD thousands', 'Expected annual salary (in thousands of USD)', '', data, {'240',''}),
            ('unambiguous CNY', '期望月薪（元）','', dict(data,salaryCurrency='人民币'), {'18000'}),
            ('range lower bound placeholder', '期望月薪（元）','最低期望月薪', dict(data,salaryCurrency='人民币'), {''}),
            ('range upper bound placeholder', '期望月薪（元）','最高期望月薪', dict(data,salaryCurrency='人民币'), {''}),
            ('lower bound in label', '期望月薪下限（元）','', dict(data,salaryCurrency='人民币'), {''}),
        ]:
            page=b.new_page()
            page.add_init_script('window.__CAPYBARA_DEMO__={profiles:[],settings:{}};'+CHROME_MOCK)
            page.route('https://fixture.example.test/**',lambda r:r.fulfill(content_type='text/html;charset=utf-8',
                body=f'<form><div class="form-group"><label for="amount">{label}</label><input id="amount" placeholder="{hint}"></div></form>'))
            page.goto('https://fixture.example.test/salary')
            for js in read_content_assets()[1]: page.add_script_tag(path=str(EXT/js))
            result=page.evaluate("""async job=>(await fillForm({jobIntention:job},{mode:'incremental'})).results.map(r=>[r.label,r.status,r.reason])""",job)
            value=page.locator('#amount').input_value()
            stats.append(value in valid)
            print('PASS' if stats[-1] else 'FAIL', name, repr(value),result,flush=True)
            page.close()
        page=b.new_page()
        page.add_init_script('window.__CAPYBARA_DEMO__={profiles:[],settings:{}};'+CHROME_MOCK)
        page.route('https://fixture.example.test/**', lambda r:r.fulfill(content_type='text/html;charset=utf-8',
            body='<form><fieldset><legend>期望月薪范围</legend><label for="lo">期望月薪（元）</label><input id="lo" placeholder="最低期望月薪"><label for="hi">期望月薪（元）</label><input id="hi" placeholder="最高期望月薪"></fieldset></form>'))
        page.goto('https://fixture.example.test/salary-range')
        for js in read_content_assets()[1]: page.add_script_tag(path=str(EXT/js))
        rows=page.evaluate("""async job=>(await fillForm({jobIntention:job},{mode:'incremental'})).results.map(r=>[r.label,r.status,r.reason])""",dict(data,salaryCurrency='人民币'))
        values=[page.locator('#'+name).input_value() for name in ('lo','hi')]
        stats.append(values==['',''])
        print('PASS' if stats[-1] else 'FAIL','same-page bounds',values,rows,flush=True)
        page.close()
        b.close()
    print(f'passed={sum(stats)} failed={len(stats)-sum(stats)}')
    return all(stats)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,required=True)
    sys.exit(not run(parser.parse_args().repo))
