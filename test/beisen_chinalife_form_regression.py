"""China Life's Phoenix form mappings, exercised together through fillForm in a local page."""
from html import escape

from playwright.sync_api import sync_playwright

from regression_support import CHROME_MOCK, EXT, chrome_path, read_content_assets


def text(value="", *, autocomplete="off"):
    return f'<input value="{escape(value, quote=True)}" autocomplete="{autocomplete}">'


def select(value=""):
    return ('<div class="phoenix-select phoenix-select--editable"><ul class="phoenix-select__content">'
            '<li class="phoenix-select__inputWrapper"><input class="phoenix-select__input--unText"></li>'
            f'<span class="phoenix-select__tipWrapper"><span class="phoenix-select__tipEle">{escape(value)}</span></span>'
            '</ul></div>')


def radio(*labels):
    return ''.join(f'<div class="phoenix-radio"><span class="phoenix-radio__label">{escape(label)}</span></div>' for label in labels)


def field(key, label, controls, *, stale=False):
    old_note = '<small class="job-autofill-manual-hint">上轮请手动核对</small>' if stale else ''
    marker = ' data-job-autofill-manual="上轮请手动核对"' if stale else ''
    return (f'<div id="{key}" class="form-item--phoenix"{marker}><div class="form-item__title">'
            f'<span aria-hidden="true">*</span><span class="form-item__text">{escape(label)}</span></div>'
            f'<div class="form-item__content">{controls}</div>{old_note}</div>')


def form(*fields):
    return '<section class="ux-standard-form">' + ''.join(fields) + '</section>'


def education(key, school):
    return form(field(key + '-school', '学校', text(school)), field(key + '-major', '专业名称', text()),
                field(key + '-full', '是否全日制', radio('是', '否')),
                field(key + '-highest', '是否最高全日制学历', radio('是', '否'), stale=True))


def family(key, name, ambiguous=False):
    controls = [field(key + '-name', '姓名', text(name)), field(key + '-relation', '称谓', text()),
                field(key + '-employer', '工作单位', text()), field(key + '-phone', '联系电话', text(autocomplete='tel'))]
    if ambiguous:
        controls.append(field(key + '-politics', '政治面貌', text()))
        controls.append(field(key + '-email', '备用邮箱', text(autocomplete='email')))
    return form(*controls)


def main():
    _, scripts, _ = read_content_assets()
    body = ''.join([
        form(field('applicant', '姓名', text()), field('email', '电子邮箱', text()),
             field('document-number', '证件号码', '<div class="mobile-type-button"><span class="phoenix-button__content">身份证</span></div><input value="">'),
             field('gender', '性别', radio('男', '女')), field('mobile', '移动电话', text()),
             field('contact', '紧急联系人', text()), field('contact-phone', '紧急联系方式', text(), stale=True),
             field('height', '身高（cm）', text()), field('weight', '体重（公斤）', text()),
             field('affiliation', '党派', '<select><option value="">请选择</option><option>共青团员</option>'
                   '<option>中共党员</option><option>中共预备党员</option><option>群众</option></select>'),
             field('joined', '加入党派时间', '<input type="date">'),
             field('hometown', '籍贯', select()), field('source', '生源地（高考时户口所在地）', text()),
             field('current', '现居住地', text())),
        form(field('intended', '期望工作城市', select()), field('adjust', '是否服从调剂', radio('是', '否'))),
        education('beta', '乙大学'), education('alpha', '甲大学'),
        form(field('certified-skills', '技能类别', '<input placeholder="填写有证书认证的计算机技能">')),
        form(field('cert-name', '证书名称', text('基金从业资格证')),
             field('cert-category', '具有资格证书', '<select><option value="">请选择</option><option>投资与财务</option></select>')),
        form(field('hobbies', '爱好及特长', '<textarea></textarea>'), field('self-intro', '自我评价及求职目标', text())),
        family('mother', '亲属乙'), family('father', '亲属甲'), family('unknown', '未匹配的家属', ambiguous=True),
        form(field('language', '外语语种', select('英语')), field('exam', '语言等级', select()), field('score', '得分', text())),
        """<script>
        document.addEventListener('click', e => {
          const choice = e.target.closest('.phoenix-radio');
          if (choice) {
            choice.parentElement.querySelectorAll('.phoenix-radio').forEach(el => el.classList.toggle('phoenix-radio--checked', el === choice));
          }
          if (e.target.closest('#exam .phoenix-select')) {
            const list = document.createElement('div');
            list.className = 'phoenix-selectList';
            list.innerHTML = '<ul><li class="phoenix-selectList__listItem"><span class="phoenix-selectList__singleLabel">雅思</span></li></ul>';
            document.body.append(list);
          }
        });
        document.addEventListener('mousedown', e => {
          if (!e.target.closest('.phoenix-selectList')) document.querySelector('.phoenix-selectList')?.remove();
        });
        document.querySelector('#weight input').addEventListener('input', () => {
          document.querySelector('#height input').value = '';
          // The site rerenders this composite editor when another field changes.
          const doc = document.querySelector('#document-number input');
          doc.value = doc.defaultValue = '';
        });
        document.querySelector('#document-number input').addEventListener('input', e => {
          if (!window.rejectDocument) e.target.defaultValue = e.target.value;
        });
        </script>""",
    ])
    profile = {
        'basicInfo': {'fullName': '测试申请人', 'gender': '女', 'phone': '13900000000',
            'idCardType': '身份证', 'idCard': '110101200106080027',
            'email': 'demo@example.test', 'politicalStatus': '团员', 'emergencyContact': '测试联系人',
            'leagueJoinDate': '2016-06-01', 'partyJoinDate': '2022-07-01',
            'emergencyPhone': '13800000000', 'sourcePlace': '示例生源市', 'currentCity': '示例现居市',
            'height': '172', 'weight': '60'},
        'certificates': [{'name':'基金从业资格证'}, {'name':'wps计算机二级'}],
        'education': [
            {'school': '甲大学', 'major': '甲专业', 'fullTime': '是', 'highestFullTime': '是'},
            {'school': '乙大学', 'major': '乙专业', 'fullTime': '否', 'highestFullTime': '是'},
        ],
        'familyMembers': [
            {'name': '亲属甲', 'relation': '父亲', 'employer': '甲单位', 'phone': '13700000000'},
            {'name': '亲属乙', 'relation': '母亲', 'employer': '乙单位', 'phone': '13600000000'},
        ],
        'languageCertificates': [{'language': '英语', 'score': '523'}],
    }
    checks = {}
    profile['basicInfo'].update(interests='长跑', specialSkills='摄影')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome_path(), headless=True)
        page = browser.new_context().new_page()
        page.add_init_script("window.__CAPYBARA_DEMO__ = {profiles: [], settings: {}};\n" + CHROME_MOCK)
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.route('http://chinalife.test/application', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body=body))
        page.goto('http://chinalife.test/application')
        for path in scripts:
            page.add_script_tag(path=EXT / path)

        def fill():
            return page.evaluate("""p => fillForm(p).then(result => ({
                rows: result.results.map(row => [row.element?.closest('.form-item--phoenix')?.id, row.status, row.reason]),
                notes: result.manualFields, count: result.filledCount
            }))""", profile)

        def value(key):
            return page.locator(f'#{key} input').input_value()

        def selected(key):
            return page.locator(f'#{key} .phoenix-radio--checked').all_text_contents()

        def has(key, status, reason=None):
            return any(row[0] == key and row[1] == status and (reason is None or reason == row[2]) for row in result['rows'])

        result = fill()
        checks['certified skills and qualification use the recorded certificate'] = (
            value('certified-skills') == 'wps计算机二级' and page.locator('#cert-category select').input_value() == '投资与财务')
        checks['hobbies and specialties come from the two explicit profile fields'] = (
            page.locator('#hobbies textarea').input_value().splitlines() == ['长跑', '摄影'])
        checks['short league status commits the league date, never the party date'] = (
            page.locator('#affiliation select').input_value() == '共青团员'
            and value('joined') == '2016-06-01' and has('joined', 'filled'))
        checks['DIV-only gender is committed'] = selected('gender') == ['女'] and has('gender', 'filled')
        for key, name, major, full in [('alpha', '甲大学', '甲专业', '是'), ('beta', '乙大学', '乙专业', '否')]:
            checks[f'{key} existing school binds its major in reversed order'] = value(key + '-school') == name and value(key + '-major') == major
            checks[f'{key} full-time DIV radio reflects this school'] = selected(key + '-full') == [full] and has(key + '-full', 'filled')
            checks[f'{key} conflicting highest degrees remain unselected and actionable'] = (
                not selected(key + '-highest') and has(key + '-highest', 'needs_review', 'conflicting_highest_education'))
        for key, name, relation, employer in [('mother', '亲属乙', '母亲', '乙单位'), ('father', '亲属甲', '父亲', '甲单位')]:
            checks[f'{key} reversed family identity keeps the right relation and employer'] = (
                value(key + '-name') == name and value(key + '-relation') == relation and value(key + '-employer') == employer)
            member = next(entry for entry in profile['familyMembers'] if entry['name'] == name)
            checks[f'{key} phone is taken from this relative'] = value(key + '-phone') == member['phone']
        checks['emergency and applicant phones are sourced independently'] = (
            value('mobile') == profile['basicInfo']['phone'] and value('contact-phone') == profile['basicInfo']['emergencyPhone']
            and value('contact') == profile['basicInfo']['emergencyContact'])
        checks['document number survives updates from other fields and is counted once'] = (
            value('document-number') == profile['basicInfo']['idCard'] and has('document-number', 'filled')
            and sum(r[0] == 'document-number' for r in result['rows']) == 1)
        checks['empty hometown stays separate from source city and current city'] = (
            not value('hometown') and has('hometown', 'needs_review', 'no_profile_value')
            and value('source') == '示例生源市' and value('current') == '示例现居市')
        checks['missing city and adjustment preference remain unset'] = (
            not value('intended') and not selected('adjust') and has('intended', 'needs_review', 'no_profile_value')
            and has('adjust', 'needs_review', 'no_profile_value'))
        checks['an unconfirmed language exam prevents writing its score'] = (
            not value('exam') and not value('score') and has('score', 'needs_review', 'dependent_option_unconfirmed'))
        checks['unmatched relative leaves mapped attributes unresolved'] = (
            all(not value('unknown-' + suffix) for suffix in ['relation', 'employer', 'politics'])
            and has('unknown-politics', 'needs_review', 'record_ambiguous'))
        checks['unmatched relative phone never falls back to applicant or another relative'] = (
            not value('unknown-phone') and has('unknown-phone', 'needs_review', 'record_ambiguous'))
        checks['unknown controls on an ambiguous row never fall back to applicant details'] = not value('unknown-email')
        checks['a later field clearing an earlier value produces a review result'] = (
            value('weight') == '60' and not value('height') and has('height', 'needs_review', 'value_reset')
            and not has('height', 'filled') and result['count'] == sum(row[1] == 'filled' for row in result['rows']))
        checks['old review markers are removed on filled and newly diagnosed fields'] = (
            not page.locator('[data-job-autofill-manual], .job-autofill-manual-hint').count()
            and not any('上轮' in note for note in result['notes']))
        for key in ['mother-phone', 'father-phone', 'unknown-phone', 'unknown-politics', 'score']:
            if value(key) and (key.startswith('unknown') or key == 'score' or value(key) == profile['basicInfo']['phone']):
                print(f'Unexpected write to {key}: {value(key)!r}', [r for r in result['rows'] if r[0] == key])
        # Once the user resolves the contradictory profile, retry the same form.
        profile['education'][1]['highestFullTime'] = '否'
        profile['languageCertificates'][0]['name'] = 'CET-4'
        result = fill()
        checks['retry selects the one true highest degree on the matching row'] = selected('alpha-highest') == ['是'] and selected('beta-highest') == ['否']
        checks['existing selection is preserved on retry'] = selected('gender') == ['女'] and has('gender', 'skipped_has_value')
        checks['an unavailable exam option leaves the score blank even with a source score'] = (
            not value('exam') and not value('score') and has('exam', 'needs_review') and
            has('score', 'needs_review', 'dependent_option_unconfirmed'))
        for source, website, expected in [('共产党员', '中共党员', '2022-07-01'), ('预备党员', '中共预备党员', '2022-07-01'),
                                          ('团员', '中共党员', ''), ('党员', '中共预备党员', ''), ('群众', '群众', '')]:
            page.locator('#affiliation select').select_option(label=website)
            page.locator('#joined input').fill('')
            profile['basicInfo']['politicalStatus'] = source
            result = fill()
            reason = 'no_profile_value' if source == '群众' else 'political_status_unconfirmed'
            checks[f'{source} with website {website} uses only the corresponding date'] = (
                value('joined') == expected and (has('joined', 'filled') if expected else has('joined', 'needs_review', reason)))
        page.locator('#document-number input').evaluate("e => {e.value = e.defaultValue = ''; window.rejectDocument = true;}")
        result = fill()
        checks['a visible document number rejected by the controlled editor is unconfirmed'] = (
            has('document-number', 'needs_review', 'value_reset') and not has('document-number', 'filled'))
        page.evaluate("""() => {
            window.rejectDocument = false;
            const input = document.querySelector('#document-number input');
            input.value = input.defaultValue = '';
            document.execCommand = () => true;
        }""")
        result = fill()
        checks['a handled editing command that made no edit still commits the number'] = (
            value('document-number') == profile['basicInfo']['idCard'] and has('document-number', 'filled'))
        page.evaluate("""() => {
            const input = document.querySelector('#document-number input');
            input.value = input.defaultValue = '';
            document.execCommand = () => {
                input.dispatchEvent(new InputEvent('beforeinput', {bubbles:true, cancelable:true}));
                return true;
            };
            input.addEventListener('beforeinput', e => e.preventDefault(), {once:true});
        }""")
        result = fill()
        checks['an explicitly cancelled edit stays empty'] = not value('document-number') and has('document-number', 'needs_review')
        page.evaluate("""() => {
            delete document.execCommand;
            const input = document.querySelector('#document-number input');
            input.value = input.defaultValue = '';
            const upload = handleResumeUpload;
            handleResumeUpload = async (...args) => {
                const result = await upload(...args);
                const old = document.querySelector('#document-number').closest('.ux-standard-form');
                const fresh = old.cloneNode(true);
                fresh.querySelector('#document-number input').oninput = e => e.target.defaultValue = e.target.value;
                old.replaceWith(fresh);
                return result;
            };
        }""")
        result = fill()
        checks['a rebuilt basic information section receives the deferred number exactly once'] = (
            value('document-number') == profile['basicInfo']['idCard'] and has('document-number', 'filled')
            and sum(r[0] == 'document-number' for r in result['rows']) == 1)
        page.evaluate("""() => {
            const input = document.querySelector('#document-number input');
            input.value = input.defaultValue = '';
            window.committedNumber = '';
            window.commitCount = 0;
            document.addEventListener('focusout', e => {
                if (e.target.closest('#document-number')) {
                    window.committedNumber = e.target.value;
                    window.commitCount++;
                }
            });
        }""")
        other = page.context.new_page()
        other.bring_to_front()
        page.context.new_cdp_session(page).send('Emulation.setFocusEmulationEnabled', {'enabled': False})
        result = fill()
        # A parent rerender restores the committed model even if the child input had value and defaultValue.
        kept = page.evaluate("""() => {
            const input = document.querySelector('#document-number input');
            input.value = input.defaultValue = window.committedNumber;
            return !document.hasFocus() && window.commitCount === 1;
        }""")
        checks['an unfocused document commits the number once and survives its parent rerender'] = (
            kept and value('document-number') == profile['basicInfo']['idCard'] and has('document-number', 'filled'))
        checks['no browser script errors'] = not errors
        browser.close()
    for name, ok in checks.items():
        print(f'{"PASS" if ok else "FAIL"} {name}')
    print(f'passed={sum(checks.values())} failed={len(checks) - sum(checks.values())}')
    return all(checks.values())


if __name__ == '__main__':
    raise SystemExit(0 if main() else 1)
