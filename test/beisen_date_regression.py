"""Phoenix calendar regression using an isolated browser and local form markup."""
from playwright.sync_api import sync_playwright
from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def phoenix_trigger(field_id):
    return ('<div class="phoenix-unmodeled-layer"><div class="phoenix-unmodeled-layer__content"><div class="phoenix-select phoenix-select--editable">'
            '<span class="phoenix-select__calcEle"></span><div class="phoenix-select__placeHolder"></div><ul class="phoenix-select__content">'
            f'<li class="phoenix-select__inputWrapper"><input id="{field_id}" class="phoenix-select__input phoenix-select__input--unText"></li>'
            '<span class="phoenix-select__tipWrapper"><span class="phoenix-select__tipEle"></span></span></ul></div></div></div>')


CHINALIFE_CALENDAR = """
for (const wrap of document.querySelectorAll('.phoenix-unmodeled-layer .phoenix-select')) {
  wrap.querySelector('input').onclick = event => event.stopPropagation();
  wrap.onclick = () => {
    let year = 2026, month = 11;
    const layer = document.createElement('div');
    layer.className = 'common-unmodeled-layer common-unmodeled-layer-placement-bottomLeft';
    layer.innerHTML = '<div class="common-unmodeled-layer__layerContent"><div class="phoenix-date-picker"><div class="phoenix-date-picker__wrap">'
      + '<div class="phoenix-calendar"><div class="phoenix-calendar-panel"><div class="phoenix-calendar-input-wrap"><div class="phoenix-calendar-date-input-wrap">'
      + '<input class="phoenix-calendar-input" placeholder="请输入"></div></div><div class="phoenix-calendar-date-panel"><div class="phoenix-calendar-header"><div>'
      + '<a role="button" class="phoenix-calendar-prev-year-btn">«</a><a role="button" class="phoenix-calendar-prev-month-btn">‹</a>'
      + '<span class="phoenix-calendar-ym-select"><a class="phoenix-calendar-year-select"></a><a class="phoenix-calendar-month-select"></a></span>'
      + '<a class="phoenix-calendar-next-month-btn">›</a><a class="phoenix-calendar-next-year-btn">»</a></div></div><table><tbody class="phoenix-calendar-tbody"></tbody></table>'
      + '</div></div></div></div></div></div>';
    document.body.append(layer);
    const calendar = layer.querySelector('.phoenix-calendar');
    const monthsOnly = !wrap.querySelector('input').id.startsWith('edu');
    if (monthsOnly) {
      calendar.classList.add('phoenix-calendar-month-calendar');
      calendar.querySelector('.phoenix-calendar-input-wrap').remove();
      calendar.querySelector('.phoenix-calendar-date-panel').className = 'phoenix-calendar-month-calendar-content';
      calendar.querySelector('table').outerHTML = '<div class="phoenix-calendar-month-panel"><div class="phoenix-calendar-month-panel-header">'
        + '<a class="phoenix-calendar-month-panel-prev-year-btn">«</a><a class="phoenix-calendar-month-panel-year-select">'
        + '<span class="phoenix-calendar-month-panel-year-select-content"></span></a><a class="phoenix-calendar-month-panel-next-year-btn">»</a></div>'
        + '<div class="phoenix-calendar-month-panel-body"><table class="phoenix-calendar-month-panel-table" role="grid">'
        + '<tbody class="phoenix-calendar-month-panel-tbody"></tbody></table></div></div>';
    }
    const commit = text => {
      wrap.querySelector('.phoenix-select__tipEle').textContent = text;
      wrap.querySelector('input').value = text;
      layer.remove();
    };
    const render = () => {
      layer.querySelector('.phoenix-calendar-year-select').textContent = year + '年';
      layer.querySelector('.phoenix-calendar-month-select').textContent = month + '月';
      const row = layer.querySelector('tbody').insertRow();
      row.parentElement.replaceChildren(row);
      if (monthsOnly) {
        calendar.querySelector('.phoenix-calendar-month-panel-year-select-content').textContent = year;
        for (let m = 1; m <= 12; m++) {
          const td = row.insertCell();
          td.className = 'phoenix-calendar-month-panel-cell'; td.setAttribute('role','gridcell');
          td.innerHTML = '<a class="phoenix-calendar-month-panel-month">' + m + '月</a>';
          td.onclick = () => commit(year + '-' + String(m).padStart(2, '0'));
        }
        return;
      }
      const last = new Date(year,month,0).getDate();
      for (let d = 0; d <= last + 1; d++) {
        const td = row.insertCell();
        td.setAttribute('role','gridcell');
        const extra = d === 0 ? ' phoenix-calendar-last-month-cell' : d > last ? ' phoenix-calendar-next-month-btn-day' : '';
        td.className = 'phoenix-calendar-cell' + extra;
        td.innerHTML = '<div class="phoenix-calendar-date">' + (extra ? 1 : d) + '</div>';
        td.onclick = () => {
          const text = [year, month, d].map((n,i) => String(n).padStart(i ? 2 : 4, '0')).join('-');
          commit(extra ? '错误的相邻月份' : text);
        };
      }
    };
    for (const direction of ['prev','next']) {
      for (const unit of ['year','month']) {
        layer.querySelector('.phoenix-calendar-' + direction + '-' + unit + '-btn').onclick = () => {
          const delta = direction === 'prev' ? -1 : 1;
          const date = new Date(year + (unit === 'year' ? delta : 0), month - 1 + (unit === 'month' ? delta : 0), 1);
          year = date.getFullYear(); month = date.getMonth() + 1;
          window.abortOnArrow?.abort();
          render();
        };
      }
      if (monthsOnly) layer.querySelector('.phoenix-calendar-month-panel-' + direction + '-year-btn').onclick =
        layer.querySelector('.phoenix-calendar-' + direction + '-year-btn').onclick;
    }
    const outside = event => {
      if (!layer.contains(event.target) && !wrap.contains(event.target)) {
        layer.remove(); document.removeEventListener('mousedown', outside);
      }
    };
    document.addEventListener('mousedown', outside);
    render();
  };
}
"""


def main():
    _, scripts, _ = read_content_assets()
    checks = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_page()
        page.add_init_script("window.__CAPYBARA_DEMO__ = {profiles: [], settings: {}};\n" + CHROME_MOCK)

        def setup(controls, behavior="", more_forms=""):
            body = '<section class="ux-standard-form"><div class="form-item--phoenix"><label class="form-item__title">学校</label><input id="school"></div>'
            body += ''.join(f'<div class="form-item--phoenix"><label class="form-item__title">{label}</label>{control}</div>'
                            for label, control in controls)
            body += f'</section>{more_forms}<script>{behavior}</script>'
            page.route('http://beisen.test/form', lambda route: route.fulfill(
                content_type='text/html; charset=utf-8', body=body), times=1)
            page.goto('http://beisen.test/form')
            for path in scripts:
                page.add_script_tag(path=EXT / path)

        def fill(start, end=''):
            return page.evaluate("""([startDate, endDate]) => fillForm({education: [{school: '测试学校', startDate, endDate}]})
                .then(r => r.results.map(row => ({status: row.status, reason: row.reason, id: row.element?.id})))""", [start, end])

        setup([('开始时间', '<input type="date" id="start">'), ('结束时间', '<input type="month" id="end">')])
        result = fill('2025-08', '2026-06')
        checks['day-required control refuses a month without inventing a day'] = (
            not page.locator('#start').input_value() and any(row['reason'] == 'date_precision_required' for row in result))
        checks['month input accepts month precision'] = page.locator('#end').input_value() == '2026-06'
        result = fill('2024-02-29', '2025-12')
        checks['native date commits a valid leap day'] = page.locator('#start').input_value() == '2024-02-29'
        checks['existing date remains intact'] = (page.locator('#end').input_value() == '2026-06'
            and any(row['id'] == 'end' and row['status'] == 'skipped_has_value' for row in result))
        setup([('开始时间', '<input readonly id="start">')])
        result = fill('2024-06-18')
        checks['a calendar failing to open does not blame a complete source date'] = (
            any(row['id'] == 'start' and row['reason'] == 'write_failed_or_option_not_found' for row in result)
            and '网站需要具体日期' not in page.locator('body').inner_text())
        checks['invalid date is rejected before navigation'] = page.evaluate(
            """async () => !await fillBeisenDate(start, '2023-02-29') && start.dataset.easyofferWriteReason === 'validation_failed'""")
        trigger = '<div class="phoenix-select"><input readonly id="start"><span class="phoenix-select__tipEle"></span></div>'
        old_calendar = """
            start.onclick = () => {
              let year = 2026;
              const panel = document.createElement('div');
              panel.className = 'phoenix-calendar';
              panel.innerHTML = '<a class="phoenix-calendar-year-select">2026年</a><a class="phoenix-calendar-month-select">六月</a>'
                + '<button class="phoenix-calendar-prev-year-btn">上年</button><div class="phoenix-calendar-cell">'
                + '<span class="phoenix-calendar-date">18</span></div>';
              document.body.append(panel);
              panel.querySelector('button').onclick = () => { panel.firstElementChild.textContent = --year + '年'; };
              panel.querySelector('span').onclick = () => {
                start.nextElementSibling.textContent = year + '/06/18';
                panel.remove();
                if (window.resetDate) setTimeout(() => { start.nextElementSibling.textContent = ''; }, 35);
              };
            };
        """
        setup([('开始时间', trigger)], old_calendar)
        result = fill('2024-06-18')
        checks['legacy month names and year navigation retain the committed day'] = (
            page.locator('.phoenix-select__tipEle').text_content() == '2024/06/18' and
            any(row['id'] == 'start' and row['status'] == 'filled' for row in result))
        page.evaluate("() => { window.resetDate = true; start.nextElementSibling.textContent = ''; }")
        result = fill('2024-06-18')
        checks['a delayed website rollback is reported for review'] = any(
            row['id'] == 'start' and row['reason'] == 'value_reset' for row in result)
        checks['a cancelled operation does not open or change the field'] = page.evaluate("""async () => {
            const controller = new AbortController(); controller.abort();
            return !await fillBeisenDate(start, '2024-06-18', {signal: controller.signal}) &&
              !document.querySelector('.phoenix-calendar') && !start.nextElementSibling.textContent;
        }""")
        setup([('开始时间', trigger)], """
          start.onclick = () => {
            const panel = document.createElement('div');
            panel.className = 'phoenix-calendar';
            panel.innerHTML = '<div class="phoenix-calendar-month-panel"><a class="phoenix-calendar-month-panel-year-select">2024年</a>'
              + '<button class="phoenix-calendar-month-panel-month">六月</button></div>';
            document.body.append(panel);
            panel.querySelector('button').onclick = () => { start.nextElementSibling.textContent = '2024年6月'; panel.remove(); };
          };
        """)
        result = fill('2024-06')
        checks['a Phoenix month-only picker accepts YYYY-MM'] = (
            page.locator('.phoenix-select__tipEle').text_content() == '2024年6月' and
            any(row['id'] == 'start' and row['status'] == 'filled' for row in result))
        more_forms = ''.join(
            f'<section class="ux-standard-form"><div class="form-item--phoenix"><label class="form-item__title">{label}</label><input></div>'
            f'<div class="form-item--phoenix"><label class="form-item__title">开始时间</label>{phoenix_trigger(key+"Start")}</div>'
            f'<div class="form-item--phoenix"><label class="form-item__title">结束时间</label>{phoenix_trigger(key+"End")}</div></section>'
            for label, key in [('单位名称', 'work'), ('项目名称', 'project')])
        setup([('开始时间', phoenix_trigger('eduStart')), ('结束时间', phoenix_trigger('eduEnd'))], CHINALIFE_CALENDAR, more_forms)
        rows = page.evaluate("""() => fillForm({
          education:[{school:'测试学校',startDate:'2020-09-01',endDate:'2024-06-30'}],
          workExperience:[{company:'单位甲',startDate:'2023-04-28',endDate:'2023-12-01'}],
          projects:[{name:'项目甲',startDate:'2024-02-29',endDate:'2025-01-31'}]
        }).then(r => r.results.map(s => [s.element?.id,s.status,s.reason]))""")
        for key, expected in [('eduStart','2020-09-01'), ('eduEnd','2024-06-30'), ('workStart','2023-04'),
                              ('workEnd','2023-12'), ('projectStart','2024-02'), ('projectEnd','2025-01')]:
            checks[f'China Life {key} remains committed'] = (page.locator(f'.phoenix-select:has(#{key}) .phoenix-select__tipEle').text_content() == expected
                and page.locator('#' + key).input_value() == expected
                and any(row[0] == key and row[1] == 'filled' for row in rows))
        checks['a previously committed month stays intact on matching and conflicting retry'] = page.evaluate("""async () =>
          await fillField(workStart, '2023-04-01') && !await fillField(workStart, '2024-04-01') &&
            workStart.value === '2023-04' && !document.querySelector('.phoenix-calendar')""")
        checks['generic quick-fill routes the date trigger ahead of regular selects'] = page.evaluate("""async () => {
          const selected = eduStart.closest('.phoenix-select').querySelector('.phoenix-select__tipEle');
          selected.textContent = ''; eduStart.value = '';
          return await fillField(eduStart, '2025-08-01') && selected.textContent === '2025-08-01';
        }""")
        checks['cancelling during navigation closes our panel and retains no new day'] = page.evaluate("""async () => {
          const selected = eduStart.closest('.phoenix-select').querySelector('.phoenix-select__tipEle');
          selected.textContent = ''; eduStart.value = '';
          const controller = new AbortController(); window.abortOnArrow = controller;
          return !await fillBeisenDate(eduStart, '2016-01-20', {signal: controller.signal}) &&
            controller.signal.aborted && !document.querySelector('.phoenix-calendar') && !selected.textContent;
        }""")
        browser.close()
    for label, ok in checks.items():
        print(f'{"PASS" if ok else "FAIL"} {label}')
    print(f'passed={sum(checks.values())} failed={len(checks) - sum(checks.values())}')
    return all(checks.values())


if __name__ == '__main__':
    raise SystemExit(0 if main() else 1)
