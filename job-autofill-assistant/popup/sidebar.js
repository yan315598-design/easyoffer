/* The browser owns the sidebar. Each connection belongs to one top-level document. */
const Sidebar = (() => {
  const el = id => document.getElementById(id);
  let tab = null;
  let port = null;
  let target = null;
  let catalog = {};
  let fullCatalog = {};
  let catalogRevision = 0;
  let browseModule = '';
  let openRecord = '';
  let catalogProfileId = '';
  let previewSession = null;
  let quickReceipt = null;
  // Only remember explicit recommendations. Hash labels/context and never store a résumé value.
  let preferenceKey = '', preferenceVersion = 0;
  const prefStore = 'easyoffer.quickMapping.v1';
  function storedPreferences() {
    try { const value = JSON.parse(localStorage.getItem(prefStore) || '[]'); return Array.isArray(value) ? value : []; }
    catch { return []; }
  }
  async function signature(parts) {
    const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(parts)));
    return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,'0')).join('');
  }
  async function refreshPreference() {
    const version = ++preferenceVersion;
    preferenceKey = '';
    if (!target?.label || !tab?.url || !/^https?:/.test(tab.url) || target.partyStatus !== undefined || targetSalary()) return;
    const parts = [new URL(tab.url).origin, target.section || '', target.kind, target.label];
    if (target.ownerType) parts.push(target.ownerType);
    const key = await signature(parts);
    if (version !== preferenceVersion) return;
    preferenceKey = key;
    drawCandidates();
  }
  async function savePreference(key, group, item) {
    const section = group.section || group.title;
    const hash = await signature([section, item.key || item.label]);
    if (!key || key !== preferenceKey) return;
    const prefs = storedPreferences().filter(p => p.key !== key);
    try { localStorage.setItem(prefStore, JSON.stringify([...prefs,{ key, hash }].slice(-80))); }
    catch { return; }
    drawCandidates();
  }
  let lastResult = null;
  let diagnostic = null;
  let batchRetry = false;
  let skipToken = '';
  let taskRunning = false;
  let currentTaskId = null;
  let completionShown = null;
  let taskSequence = 0;
  let taskCheckTimer;
  let revision = 0;
  let refreshTimer;

  function showTarget(next) {
    if (target && next && JSON.stringify(target) === JSON.stringify(next)) return;
    if (target?.id !== next?.id) {
      clearNotices();
    }
    target = next;
    void refreshPreference();
    const box = el('quickTarget');
    const restricted = tab && (!tab.url || ContentReady.isRestrictedUrl(tab.url));
    box.classList.toggle('has-target', Boolean(next));
    for (const list of document.querySelectorAll('.sidebar-quick-results')) list.dataset.copyOnly = String(Boolean(restricted));
    box.querySelector('strong').textContent = next ? '填入目标 · ' + next.label : restricted ? '复制后粘贴' : '先选一个网页字段';
    box.querySelector('span').textContent = next ? [next.row, next.kind].filter(Boolean).join(' · ') : restricted
      ? '此页面可从资料速查复制后粘贴。' : '点网页输入框查看候选，或按模块找资料。';
    drawCatalog();
  }

  function sidebarView(view) {
    document.querySelector('.container').dataset.view = view;
    for (const button of document.querySelectorAll('[data-sidebar-view]')) {
      button.setAttribute('aria-pressed', String(button.dataset.sidebarView === view));
    }
    window.scrollTo(0, 0);
  }

  function makeElement(tag, text, className) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function makeButton(text, action) {
    const node = makeElement('button', text);
    node.type = 'button';
    node.addEventListener('click', action);
    return node;
  }

  function directoryName(group) {
    if (group.section === 'workExperience') return isInternshipRecord(group.entry) ? '实习经历' : '工作经历';
    return group.heading || group.title;
  }

  const normalize = value => String(value ?? '').normalize('NFKC').toLowerCase().trim();
  const fieldName = value => normalize(value).replace(/[\s:：*（）()·_-]/g, '');
  const aliases = [
    ['项目职责', '项目中职责', '我的职责', '本人职责', '个人职责', '职责分工'],
    ['学校', '学校名称', '毕业院校', '毕业学校', '院校名称'],
    ['生日', '出生日期', '出生年月日', '出生年月', 'birthday', 'dateofbirth', 'dob'],
    ['电子邮箱', '邮箱', 'email', 'emailaddress'],
    ['手机号', '手机号码', '联系电话', '移动电话', 'mobile', 'phone'],
    ['姓名', '真实姓名', '本人姓名', 'fullname'],
    ['项目成果', '项目成效', '项目业绩'], ['项目描述', '项目介绍', '项目简介', '项目背景'],
    ['项目角色', '担任角色'], ['专业名称', '所学专业', '专业']
  ];

  function clearNotices() {
    quickReceipt = null;
    el('quickNotice').textContent = '';
    el('quickBrowseNotice').textContent = '';
  }

  function actionNotice(button) {
    return el(button.closest('#quickResults') ? 'quickBrowseNotice' : 'quickNotice');
  }

  function targetSalary() {
    return target && resolveSalaryField(currentProfile?.jobIntention, target.label, target.fieldType);
  }

  function recommended(groups) {
    if (!target) return [];
    const salary = targetSalary();
    if (salary) {
      const group = groups.find(g => g.title === '求职意向' && !g.copyOnly);
      return group && salary.value ? [{...group, items: [{label: target.label, val: String(salary.value), salaryForTarget: true}]}] : [];
    }
    // A generic phone/name label inside a contact group belongs to that person.
    // Use the same owner-specific detection as automatic fill after a fresh click.
    const emergency = {emergencyPhone:'紧急联系人 · 电话', emergencyContact:'紧急联系人 · 姓名', emergencyRelation:'紧急联系人 · 关系'};
    const labels = (target.ownerType ? [emergency[target.fieldType] || FIELD_LABELS[target.fieldType]] :
      [target.label, FIELD_LABELS[target.fieldType]]).filter(Boolean).map(fieldName);
    if (target.partyStatus !== undefined) {
      const source = politicalMembership(currentProfile?.basicInfo?.politicalStatus);
      if (!source || (target.partyStatus !== null && politicalMembership(target.partyStatus) !== source)) return [];
      labels.splice(0, labels.length, fieldName(FIELD_LABELS[membershipDateKey(source)]));
    }
    const equivalents = new Set(labels);
    for (const names of aliases) {
      if (names.some(name => equivalents.has(name))) names.forEach(name => equivalents.add(name));
    }
    const candidates = [];
    for (const group of groups) {
      if (group.copyOnly || (target.section && group.section !== target.section)) continue;
      // With no record context, prefer personal fields over same-named family fields.
      if (!target.section && group.section === 'familyMembers' && !/家庭|家属|亲属/.test(target.label)) continue;
      const items = group.items.filter(item => !item.copyOnly && (
        (target.key && target.section) ? item.key === target.key : equivalents.has(fieldName(item.label))
      ));
      if (items.length) candidates.push({ ...group, items });
    }
    const identity = Object.entries(target.identity || {}).filter(([, value]) => normalize(value));
    if (target.section && identity.length) {
      const matches = candidates.filter(group => identity.every(([key, value]) =>
        normalize(group.entry?.[key]) === normalize(value)));
      if (matches.length === 1) return [matches[0], ...candidates.filter(group => group !== matches[0])];
    }
    return candidates;
  }

  function valueRow(group, item) {
    const row = makeElement('article', '', 'sidebar-value');
    row.append(makeElement('h3', item.label));
    const value = makeElement('p', item.val);
    if (item.block || item.val.length > 100 || item.val.includes('\n')) {
      const preview = makeElement('p', item.val, 'sidebar-snippet');
      const details = document.createElement('details');
      details.className = 'sidebar-full-text';
      details.append(makeElement('summary', '查看全文'), value);
      row.append(preview, details);
    } else {
      row.append(value);
    }
    const controls = makeElement('div', '', 'sidebar-value-actions');
    if (!group.copyOnly && !item.copyOnly && (!targetSalary() || item.salaryForTarget)) {
      const write = makeButton('填入', () => writeValue(item, write, group));
      write.dataset.write = '';
      write.disabled = !target || taskRunning;
      write.setAttribute('aria-label', '填入' + item.label);
      controls.append(write);
    }
    const copy = makeButton('复制', async () => {
      const notice = actionNotice(copy);
      clearNotices();
      try {
        await navigator.clipboard.writeText(item.val);
        notice.textContent = '已复制' + item.label;
      } catch {
        notice.textContent = '复制失败，可以选中资料文字手动复制。';
      }
    });
    copy.setAttribute('aria-label', '复制' + item.label);
    controls.append(copy);
    row.append(controls);
    return row;
  }

  function recordContents(group) {
    const body = document.createDocumentFragment();
    for (const item of group.items) body.append(valueRow(group, item));
    if (group.entry && group.section === target?.section && !group.copyOnly) {
      const preview = makeButton('预览整条', () => previewEntry(group, actionNotice(preview)));
      preview.dataset.write = '';
      preview.className = 'sidebar-preview-entry';
      preview.disabled = taskRunning;
      body.append(preview);
    }
    return body;
  }

  function renderRecord(group, collapse) {
    if (collapse && group.entry) {
      const record = makeElement('details', '', 'sidebar-record');
      record.open = group.recordKey === openRecord;
      const summary = makeElement('summary', group.title);
      record.append(summary);
      if (record.open) record.append(recordContents(group));
      summary.addEventListener('click', event => {
        event.preventDefault();
        openRecord = record.open ? '' : group.recordKey;
        drawDirectory();
        const summaryAfter = [...el('quickResults').querySelectorAll('details[data-record-key]')]
          .find(node => node.dataset.recordKey === group.recordKey)?.querySelector('summary');
        summaryAfter?.focus({ preventScroll: true });
        summaryAfter?.scrollIntoView({ block: 'nearest' });
      });
      record.dataset.recordKey = group.recordKey;
      return record;
    }
    const record = makeElement('section', '', 'sidebar-record');
    const header = document.createElement('header');
    const title = group.entry ? directoryName(group) + ' · ' + group.title : group.title;
    const heading = document.createElement('h2');
    if (group.entry) {
      const select = makeButton(title, () => {
        browseModule = directoryName(group);
        openRecord = group.recordKey;
        el('quickSearch').value = '';
        drawDirectory();
        const summary = el('quickResults').querySelector('.sidebar-record[open] > summary');
        summary?.focus({ preventScroll: true });
        summary?.scrollIntoView({ block: 'nearest' });
      });
      select.className = 'sidebar-open-record';
      select.title = '展开并连续使用这条资料';
      heading.append(select);
    } else {
      heading.textContent = title;
    }
    header.append(heading);
    record.append(header, recordContents(group));
    return record;
  }

  function drawCandidates() {
    const list = el('quickCandidates');
    const candidates = recommended(Object.values(catalog).flat());
    list.replaceChildren(...candidates.map(group => renderRecord(group, false)));
    const key = preferenceKey, pref = key && storedPreferences().find(p => p.key === key);
    if (pref && !targetSalary()) {
      const box = makeElement('section', '', 'sidebar-record');
      const forget = makeButton('忘记此关联', () => {
        localStorage.setItem(prefStore, JSON.stringify(storedPreferences().filter(p => p.key !== key)));
        drawCandidates();
      });
      box.append(makeElement('strong','本站记住的资料字段'), forget);
      // A remembered field never identifies a person or a record. Present each matching record for manual choice.
      const groups = Object.values(catalog).flat().filter(g => !g.copyOnly && (!target?.section || g.section === target.section));
      void Promise.all(groups.map(async group => {
        const items = await Promise.all(group.items.filter(i => !i.copyOnly).map(async item =>
          await signature([group.section || group.title, item.key || item.label]) === pref.hash ? item : null));
        return {...group, items:items.filter(Boolean)};
      })).then(groups => {
        if (preferenceKey !== key || !box.isConnected) return;
        for (const group of groups.filter(g => g.items.length)) box.append(renderRecord(group,false));
      });
      list.prepend(box);
    }
    if (target && !candidates.length) {
      list.append(makeElement('p', targetSalary()?.reason === 'salary_unit_unconfirmed'
        ? '薪资单位或周期未确认，请核对网页要求。下方仍可复制原始资料。'
        : '当前简历没有匹配的资料，可在下方搜索或浏览。', 'sidebar-empty'));
    }
    list.scrollTop = 0;
  }

  function drawCatalog() {
    drawCandidates();
    drawDirectory();
  }

  function drawDirectory() {
    const list = el('quickResults');
    const query = normalize(el('quickSearch').value);
    const tokens = query.split(/\s+/).filter(Boolean);
    const searchTerms = tokens.map(token => aliases.find(names => names.includes(fieldName(token))) || [token]);
    const groups = Object.values(el('quickAll').checked ? fullCatalog : catalog).flat();
    const fragment = document.createDocumentFragment();
    const matches = tokens.length ? groups.map(group => {
      const context = normalize(directoryName(group) + ' ' + group.title);
      // A record-name-only search yields a compact result. Its heading opens all fields.
      if (group.entry && tokens.every(token => context.includes(token))) {
        const label = group.items.find(item => item.val === group.title) || group.items[0];
        return { ...group, items: [label] };
      }
      const items = group.items.filter(item => {
        const text = context + ' ' + normalize(item.label) + ' ' + normalize(item.val);
        return searchTerms.every(terms => terms.some(term => text.includes(term)));
      });
      return { ...group, items };
    }).filter(group => group.items.length) : [];
    el('quickBrowse').hidden = !query && !browseModule;
    if (query) {
      for (const group of matches) fragment.append(renderRecord(group, false));
      if (!matches.length) fragment.append(makeElement('p', '没有找到相关资料。试试项目简称或字段名。', 'sidebar-empty'));
    } else if (browseModule) {
      fragment.append(makeElement('h2', browseModule, 'sidebar-module-title'));
      const visible = groups.filter(group => directoryName(group) === browseModule);
      for (const group of visible) fragment.append(renderRecord(group, true));
      if (!visible.length) fragment.append(makeElement('p', '这个模块没有可用资料。', 'sidebar-empty'));
    } else {
      const modules = new Map();
      for (const group of groups) {
        const name = directoryName(group);
        modules.set(name, (modules.get(name) || 0) + (group.entry ? 1 : group.items.length));
      }
      const directory = makeElement('div', '', 'sidebar-directory');
      for (const [name, count] of modules) {
        const button = makeButton(name, () => {
          browseModule = name;
          drawDirectory();
          el('quickBrowse').focus({ preventScroll: true });
        });
        button.dataset.quickModule = name;
        button.append(makeElement('span', String(count)));
        directory.append(button);
      }
      fragment.append(modules.size ? directory : makeElement('p', '当前简历还没有可用资料。', 'sidebar-empty'));
    }
    list.replaceChildren(fragment);
  }

  function samePage(a, b) {
    return Boolean(a && b && a.id === b.id && a.url === b.url);
  }

  async function previewEntry(group, notice) {
    if (previewSession) return;
    clearNotices();
    const session = {};
    previewSession = session;
    const selected = target;
    const origin = tab;
    const sourceRevision = catalogRevision;
    try {
      if (!selected || !samePage(origin, await getActiveTab()) || selected !== target) return;
      const message = {url: origin.url, targetId:selected.id, profileId:currentProfile?.id};
      const preview = await sendTabMessage(origin.id, { ...message, action: 'sidePanelPreviewEntry', section: group.section, entry: group.entry }, 5000);
      if (preview?.error) throw new Error(preview.error);
      if (!preview?.token || selected !== target || !samePage(origin, tab)) return;
      const dialog = el('quickEntryPreview');
      dialog.returnValue = '';
      dialog.querySelector('p').textContent = `${group.title} → ${preview.row}。保留网页已有内容。`;
      dialog.querySelector('ul').replaceChildren(...preview.fields.map(field => {
        const item = document.createElement('li');
        item.textContent = `${field.label} · ${field.keep ? '保留网页已有值' : field.value}`;
        return item;
      }));
      const accepted = await new Promise(resolve => {
        // A native close event can arrive after the next dialog has opened. Read
        // the clicked submitter (or Escape) at the moment this session is closed.
        const events = new AbortController();
        const finish = (event, write) => {
          event.preventDefault();
          events.abort();
          dialog.close();
          if (!write) previewSession = null;
          resolve(write);
        };
        dialog.addEventListener('submit', event => finish(event, event.submitter?.value === 'write'), { signal: events.signal });
        dialog.addEventListener('cancel', event => finish(event, false), { signal: events.signal });
        dialog.showModal();
      });
      if (!accepted) return;
      if (!samePage(origin, await getActiveTab()) || selected !== target || sourceRevision !== catalogRevision) {
        throw new Error('网页目标或简历资料已变化，请重新预览。');
      }
      const outcome = await sendTabMessage(origin.id, { ...message, action: 'sidePanelApplyEntry', token: preview.token }, 30000);
      if (!samePage(origin, tab) || selected?.id !== target?.id || sourceRevision !== catalogRevision) return;
      if (outcome?.error) throw new Error(outcome.error);
      notice.textContent = `已填入 ${outcome.filled} 项，${outcome.pending} 项待核对。`;
    } catch (error) {
      if (samePage(origin, tab) && selected?.id === target?.id && sourceRevision === catalogRevision)
        notice.textContent = friendlyTabError(error);
    } finally {
      if (previewSession === session) previewSession = null;
    }
  }

  async function writeValue(item, button, group) {
    const selected = target;
    const sourceTab = tab;
    const sourceProfile = currentProfile?.id;
    const sourceRevision = catalogRevision;
    const notice = actionNotice(button);
    clearNotices();
    button.disabled = true;
    try {
      const active = await getActiveTab();
      if (!samePage(sourceTab, active) || selected !== target || !selected) throw new Error('目标已切换，请重新点击要填写的字段。');
      if (!sourceProfile || sourceRevision !== catalogRevision) throw new Error('简历已变化，请重新选择资料。');
      const result = await sendTabMessage(active.id, {
        action: 'sidePanelFillField', url: active.url, targetId: selected.id, value: item.val, profileId:sourceProfile
      }, 8000);
      if (!samePage(sourceTab, tab) || sourceProfile !== currentProfile?.id) return;
      if (!target && ['target-invalid','target-removed'].includes(result?.reason)) {
        notice.textContent = '网页字段或所属记录已变化，没有填入。请重新点选目标。';
        return;
      }
      if (selected.id !== target?.id) return;
      notice.textContent = result?.filled ? `已将「${item.label}」填入「${result.label}」。`
        : result?.reason === 'task-running' ? '请等当前填入任务结束，再补填这个字段。'
        : result?.reason === 'needs-full-date' ? '这个字段需要完整日期。请在「我的简历」补上具体日后重试。'
        : ['value_reset','selection_unconfirmed'].includes(result?.reason) ? '网页没有保留刚填入的值，请手动核对。'
        : result?.reason === 'validation_failed' ? '网页未接受这个值，请检查格式或字数限制。'
        : FILL_REASON_TEXT[result?.reason] || '这个字段未能填入。请重新选择字段，或复制后手动填写。';
      if (result?.filled && result.writeId) {
        quickReceipt = {id:result.writeId, notice, text:notice.textContent};
        notice.textContent = `正在核对「${item.label}」的填入结果，请稍候。`;
      }
      if (quickReceipt && preferenceKey && group && (!selected.section || selected.section === group.section)) {
        const key = preferenceKey;
        const receipt = quickReceipt;
        const remember = makeButton('在本站记住此关联', async () => {
          if (receipt !== quickReceipt || selected.id !== target?.id || key !== preferenceKey) return;
          try {
            const check = await sendTabMessage(active.id, {action:'confirmQuickAssociation', id:receipt.id}, 3000);
            if (receipt !== quickReceipt) return;
            if (!check?.retained) {
              finishQuickNotice({id:receipt.id, status:'reset'});
              return;
            }
            await savePreference(key,group,item);
            remember.remove();
          } catch (error) {
            if (receipt === quickReceipt) notice.textContent = friendlyTabError(error);
          }
        });
        remember.disabled = true;
        receipt.remember = remember;
        notice.append(' ', remember);
      }
    } catch (error) {
      notice.textContent = friendlyTabError(error);
    } finally {
      button.disabled = !target || taskRunning;
    }
  }

  function finishQuickNotice(message) {
    const receipt = quickReceipt;
    if (!receipt || receipt.id !== message.id) return;
    if (message.status === 'confirmed') {
      receipt.notice.textContent = receipt.text;
      if (receipt.remember) {
        receipt.remember.disabled = false;
        receipt.notice.append(' ', receipt.remember);
      }
    } else {
      receipt.notice.textContent = message.status === 'edited' ? '已在网页手动修改此字段。' :
        message.status === 'superseded' ? '' : '网页没有保留刚填入的值，请手动核对。';
      quickReceipt = null;
    }
  }

  function clearResult() {
    lastResult = null;
    diagnostic = null;
    el('issueNotice').textContent = '';
    el('fillResultCounts').hidden = true;
    el('diagnosticPreview').hidden = true;
    if (el('diagnosticDialog').open) el('diagnosticDialog').close();
    el('sidebarResult').hidden = true;
    el('sidebarDetails').hidden = true;
    el('sidebarDetails').open = false;
  }

  function showDetails(origin, result) {
    if (!samePage(origin, tab)) return;
    const reasons = FILL_REASON_TEXT;
    const rows = (result.results || []).filter(row => ['needs_review', 'failed'].includes(row.status));
    const mentioned = new Set(rows.map(row => row.label));
    const notes = (result.manualFields || []).filter(note => note && !mentioned.has(note));
    const skipped = rows.filter(row => row.reason === 'user_skipped').length;
    const counts = el('fillResultCounts');
    counts.hidden = false;
    counts.textContent = [`已填入 ${result.filledCount || 0}`, `原值无需修改 ${result.skippedCount || 0}`,
      `需核对 ${rows.length - skipped}`, skipped ? `手动跳过 ${skipped}` : ''].filter(Boolean).join(' · ');
    const safeKinds = ['select', 'date', 'textarea', 'field'];
    const safeRules = ['sectionAlias','globalAlias','dateHint','extendedExact','patternExact','patternFuzzy','autocomplete','inputType',
      'unresolved_owner','ambiguous_alias','ambiguous_date','userCorrection'];
    const stage = reason => {
      if (['dropdown_not_open','dropdown_not_opened','option_list_unavailable','dropdown_timeout'].includes(reason)) return 'open_list';
      if (['option_not_found','dropdown_no_match','dropdown_ambiguous','virtual_search_incomplete','dropdown_loading_timeout'].includes(reason)) return 'match_option';
      if (['selection_unconfirmed','value_reset','target_replaced','control_replaced','validation_failed','existing_value_invalid','manual_confirmation_required'].includes(reason)) return 'verify';
      if (['unresolved_owner','record_ambiguous','unrecognized_field','ambiguous_alias','ambiguous_date','low_confidence'].includes(reason)) return 'identify';
      if (reason === 'no_profile_value') return 'source';
      return 'unknown';
    };
    diagnostic = {version: 1, build: chrome.runtime.getManifest?.()?.version_name || chrome.runtime.getManifest?.()?.version || 'development', hostname: new URL(origin.url).hostname,
      durationMs: Number.isFinite(result.durationMs) ? result.durationMs : null,
      filled: result.filledCount || 0, kept: result.skippedCount || 0, pending: rows.length,
      fields: rows.map(row => ({kind: safeKinds.includes(row.kind) ? row.kind : 'unknown',
        required: row.required === true, durationMs: Number.isFinite(row.durationMs) ? Math.round(row.durationMs) : null,
        via: safeRules.includes(row.via) ? row.via : 'unknown', stage: stage(row.reason),
        reason: Object.hasOwn(reasons, row.reason) ? row.reason : 'unknown'}))};
    el('diagnosticPreview').hidden = false;
    const details = el('sidebarDetails');
    const wasHidden = details.hidden;
    details.hidden = !rows.length && !notes.length;
    details.querySelector('summary').textContent = `待处理字段（${rows.length + notes.length}）`;
    if (!details.hidden && (wasHidden || !result.revision)) details.open = true;
    const totals = new Map(), seen = new Map();
    const rowKey = row => JSON.stringify([row.context || '', row.label]);
    for (const row of rows) totals.set(rowKey(row), (totals.get(rowKey(row)) || 0) + 1);
    const entries = rows.map(row => {
      const key = rowKey(row), nth = (seen.get(key) || 0) + 1;
      seen.set(key, nth);
      const name = [row.context, row.label, totals.get(key) > 1 ? `第 ${nth} 处` : ''].filter(Boolean).join(' · ');
      const item = document.createElement('li');
      item.append(makeElement('strong', (row.required ? '必填 · ' : '') + name));
      item.append(makeElement('span', reasons[row.reason] || '请在网页核对此项'));
      const actions = makeElement('div', '', 'issue-actions');
      if (row.locatable) for (const [op, title] of [['locate', '定位'], ['quick', '资料速查'], ['retry', '重试此项']]) {
        if (op === 'retry' && !row.retryable) continue;
        if (op === 'quick' && ['manual_confirmation_required','required_attachment_missing','attachment_upload_failed'].includes(row.reason)) continue;
        const button = makeButton(title, async () => {
          if (taskRunning || !samePage(origin, await getActiveTab())) return;
          button.disabled = true;
          const notice = el('issueNotice');
          try {
            const reply = await sendTabMessage(origin.id, {action: 'panelIssueAction', operation: op, id: row.id,
              requestId: result.requestId, url: origin.url, profileId: currentProfile?.id}, 11000);
            if (!samePage(tab, origin)) return;
            if (!reply?.success) throw new Error(reply?.error || '当前字段不可用。');
            if (op === 'quick') sidebarView('quick');
            notice.textContent = op === 'retry' ? '该项已重新填入并核对。' : '已定位到网页字段。';
          } catch (error) { if (samePage(tab, origin)) notice.textContent = friendlyTabError(error); }
          finally { button.disabled = false; }
        });
        button.dataset.operation = op;
        actions.append(button);
      }
      item.append(actions);
      return {item, required: row.required};
    });
    const retry = el('retryPending');
    const retryable = rows.filter(row => row.locatable && row.retryable);
    retry.hidden = retryable.length < 2;
    retry.disabled = batchRetry;
    retry.onclick = async () => {
      if (batchRetry || taskRunning) return;
      batchRetry = true; retry.disabled = true;
      let repaired = 0;
      try {
        for (const row of retryable) {
          if (!samePage(origin, tab) || !samePage(origin, await getActiveTab()) ||
              currentProfile?.id !== result.profileId || !completionShown?.startsWith(result.requestId + '/')) break;
          const response = await sendTabMessage(origin.id, {action:'panelIssueAction', operation:'retry', id:row.id,
            requestId:result.requestId, url:origin.url, profileId:currentProfile.id}, 11000);
          if (response?.cancelled) break;
          if (response?.success) repaired++;
        }
        if (samePage(origin, tab)) el('issueNotice').textContent = `此次重试已核对 ${repaired} 项，其余请在清单中查看。`;
      } catch (error) {
        if (samePage(origin, tab)) el('issueNotice').textContent = friendlyTabError(error);
      } finally { batchRetry = false; retry.disabled = false; }
    };
    entries.sort((a,b) => Number(!!b.required) - Number(!!a.required));
    details.querySelector('ul').replaceChildren(...entries.map(e => e.item), ...notes.map(note => makeElement('li', note)));
  }

  function rememberResult(origin, usedProfileId) {
    if (!samePage(origin, tab)) return;
    lastResult = { tab: { id: origin.id, url: origin.url }, profileId: usedProfileId };
    el('sidebarResult').hidden = false;
  }

  function setTaskState(message) {
    if (message.sequence && message.sequence < taskSequence) return;
    taskSequence = message.sequence || 0;
    clearTimeout(taskCheckTimer);
    const changed = taskRunning !== Boolean(message.running);
    taskRunning = Boolean(message.running);
    currentTaskId = message.taskId;
    skipToken = message.skipToken || '';
    el('sidebarSkip').disabled = !skipToken;
    el('sidebarTaskControls').hidden = !taskRunning;
    el('sidebarPause').textContent = message.paused ? '继续填入' : '暂停';
    el('sidebarPause').title = message.blocked ? '处理完网页弹窗后继续' : '';
    const undo = el('sidebarUndo');
    undo.hidden = taskRunning || !message.undoId;
    undo.dataset.taskId = message.undoId || '';
    if (changed) {
      for (const button of document.querySelectorAll('#sidebarPageActions button')) button.disabled = taskRunning;
      for (const button of document.querySelectorAll('.sidebar-quick-results [data-write]')) button.disabled = !target || taskRunning;
    }
    if (taskRunning) {
      if (el('taskFeedback').classList.contains('is-loading')) hideTaskFeedback();
      const progress = el('fillProgress');
      if (message.total > 0) {
        progress.max = message.total;
        progress.value = message.done;
      } else progress.removeAttribute('value');
      const stages = { structure: '正在检查经历条目', declarations: '正在核对声明', site: '正在填写网站字段',
        fields: '正在填写', supplement: '正在核对填写结果', ai: '正在处理 AI 问题' };
      el('fillProgressText').textContent = message.blocked ? '网页弹出了登录或确认框，处理后点击继续。'
        : message.paused ? '填写已暂停' : message.slow ? '网页仍在处理，可继续等待或取消。'
        : [stages[message.stage] || '正在准备填写', message.total ? `${message.done}/${message.total}` : '', message.label].filter(Boolean).join(' · ');
      if (!message.paused && tab) taskCheckTimer = setTimeout(verifyTask, 15000, tab, message.requestId, true);
    }
    const completionKey = message.completion && `${message.completion.requestId}/${message.completion.revision || 0}`;
    if (completionKey && completionShown !== completionKey) {
      completionShown = completionKey;
      showFillCompletion(tab, message.completion);
    }
  }

  async function verifyTask(origin, requestId, slow = false) {
    const connectionRevision = revision;
    try {
      const state = await sendTabMessage(origin.id, { action: 'queryFillTaskState' }, 3000);
      if (connectionRevision !== revision || !samePage(tab, origin) || state?.url !== tab.url || state.sequence < taskSequence) return;
      if (requestId && state.requestId !== requestId) {
        if (!state.running) showTaskFeedback('warning', '网页没有收到本轮任务，可以重新开始填写。');
        return;
      }
      setTaskState({ ...state, slow });
    } catch (error) {
      if (connectionRevision !== revision || !samePage(origin, tab)) return;
      if (error.name === 'TimeoutError') {
        if (taskRunning) el('fillProgressText').textContent = '网页暂未回应，可继续等待或取消。';
        else showTaskFeedback('warning', '网页暂未回应，正在核对本轮填写。');
        clearTimeout(taskCheckTimer);
        taskCheckTimer = setTimeout(verifyTask, 15000, origin, requestId, true);
      } else showTaskFeedback('warning', friendlyTabError(error));
    }
  }

  function resetConnection() {
    el('pageFitToggle').hidden = true;
    displayRegionChoice(null);
    completionShown = null;
    const oldPort = port;
    port = null;
    oldPort?.disconnect();
    showTarget(null);
    setTaskState({ running: false });
    clearNotices();
  }

  function refresh({ changedPage = false } = {}) {
    const nextRevision = ++revision;
    clearTimeout(refreshTimer);
    if (changedPage) {
      tab = null;
      pageSummary = null;
      setPageStatus('checking');
      clearResult();
      resetConnection();
      hideTaskFeedback();
    }
    refreshTimer = setTimeout(() => connect(nextRevision), 80);
  }

  async function confirmFillPage(origin) {
    if (samePage(origin, tab)) return true;
    if (!samePage(origin, await getActiveTab())) return false;
    clearTimeout(refreshTimer);
    await connect(++revision);
    return samePage(origin, tab) && samePage(origin, await getActiveTab());
  }

  async function connect(version) {
    setPageStatus('checking');
    try {
      const currentTab = await getActiveTab();
      if (version !== revision) return;
      if (!samePage(tab, currentTab)) {
        clearResult();
        tab = currentTab;
        resetConnection();
      }
      if (!currentTab.url) {
        setPageStatus('restricted');
        return;
      }
      const outcome = await ContentReady.ensureContentReady({
        url: currentTab.url,
        sendPing: () => pingContentScript(currentTab.id),
        inject: () => injectContentScriptsIntoTab(currentTab.id),
        onEvent: event => { if (version === revision) handleReadyEvent(event); }
      });
      if (version !== revision) return;
      updatePageStatusFromOutcome(outcome);
      if (!outcome.ok) {
        resetConnection();
        return;
      }
      if (port) return;
      const connection = chrome.tabs.connect(tab.id, { name: 'yanyu-side-panel', frameId: 0 });
      port = connection;
      connection.onMessage.addListener(message => {
        if (port !== connection || message.url !== tab?.url) return;
        if (message.kind === 'pageFit') {
          el('pageFitToggle').hidden = !message.status;
          el('pageFitToggle').textContent = message.status === 'fitted' ? '恢复网页大小' : '适应网页宽度';
        }
        if (message.kind === 'regionSelection') displayRegionChoice(message.selection);
        if (message.kind === 'pageSummary') {
          pageSummary = message.summary;
          setPageStatus('ready');
        }
        if (message.kind === 'target') showTarget(message.target);
        if (message.kind === 'quickWrite') finishQuickNotice(message);
        if (message.kind === 'task') setTaskState(message);
        if (message.kind === 'regionResult' && message.count > 0) {
          showTaskFeedback('success', `选区填入完成，已写入 ${message.count} 个字段。`);
          rememberResult(tab, message.profileId);
        }
      });
      connection.onDisconnect.addListener(() => {
        const error = chrome.runtime.lastError;
        if (port !== connection) return;
        resetConnection();
        setPageStatus('needs-action', error ? '无法连接到网页' : '网页连接已断开');
      });
      // A panel opened in a regular extension tab has no effect on the job page layout.
      chrome.tabs.getCurrent().then(ownTab => {
        if (!ownTab && connection === port) connection.postMessage({ kind: 'nativePanel' });
      }).catch(() => {});
    } catch (error) {
      if (version !== revision) return;
      if (!error.reason) setPageStatus('needs-action', error.message);
    }
  }

  async function controlTask(action) {
    const origin = tab, taskId = currentTaskId, token = skipToken;
    try {
      if (!samePage(origin, await getActiveTab())) return;
      const reply = await sendTabMessage(origin.id, { action, taskId, token }, 3000);
      if (samePage(origin, tab) && action === 'skipFillField' && !reply?.success) {
        showToast('当前字段已处理，或此步骤不能单独跳过。');
      }
      if (samePage(origin, tab) && action === 'pauseFill' && !reply?.success && reply?.paused) {
        showTaskFeedback('warning', '请先处理或关闭网页弹窗，再继续填写。');
      }
    } catch (error) {
      showTaskFeedback('warning', friendlyTabError(error));
    }
  }

  let regionToken = '';

  function displayRegionChoice(selection) {
    const box = el('regionChoice');
    const select = el('regionEntry');
    regionToken = selection?.token || '';
    box.hidden = !regionToken;
    select.replaceChildren();
    el('regionApply').disabled = true;
    if (!regionToken) return;
    el('regionChoiceCount').textContent = `已框选 ${selection.fields} 个空白字段`;
    select.add(new Option('请选择资料条目', ''));
    for (const category of selection.categories) {
      const group = document.createElement('optgroup');
      group.label = category.name;
      for (const item of category.items) {
        const option = new Option(item.summary || category.name, String(item.idx));
        option.dataset.category = category.key;
        group.append(option);
      }
      select.append(group);
    }
    box.scrollIntoView({ block: 'nearest' });
    select.focus({ preventScroll: true });
  }

  async function finishRegionChoice(cancel) {
    const origin = tab;
    const token = regionToken;
    const option = el('regionEntry').selectedOptions[0];
    if (!token || (!cancel && !option?.dataset.category)) return;
    el('regionApply').disabled = true;
    try {
      if (!samePage(origin, await getActiveTab()) || token !== regionToken) return;
      const result = await sendTabMessage(origin.id, { action: cancel ? 'cancelRegionSelection' : 'selectRegionEntry',
        token, url: origin.url, category: option?.dataset.category, idx: Number(option?.value) }, 3000);
      if (!result?.success && token === regionToken) {
        displayRegionChoice(null);
        showTaskFeedback('warning', '选区已变化，请重新框选。');
      }
    } catch (error) {
      if (token === regionToken) {
        el('regionApply').disabled = !option?.dataset.category;
        showTaskFeedback('warning', friendlyTabError(error));
      }
    }
  }

  function bind() {
    el('pageFitToggle').onclick = () => port?.postMessage({ kind: 'togglePageFit', url: tab?.url });
    el('regionEntry').onchange = () => { el('regionApply').disabled = !el('regionEntry').value; };
    el('regionApply').onclick = () => finishRegionChoice(false);
    el('regionDismiss').onclick = () => finishRegionChoice(true);
    for (const button of document.querySelectorAll('[data-sidebar-view]')) {
      button.onclick = () => sidebarView(button.dataset.sidebarView);
    }
    el('quickSearch').addEventListener('input', drawDirectory);
    el('quickAll').addEventListener('change', drawDirectory);
    el('quickBrowse').onclick = () => {
      browseModule = '';
      openRecord = '';
      el('quickSearch').value = '';
      drawDirectory();
      el('quickResults').querySelector('button')?.focus({ preventScroll: true });
    };
    el('sidebarPause').onclick = () => controlTask('pauseFill');
    el('sidebarSkip').onclick = () => controlTask('skipFillField');
    el('diagnosticPreview').onclick = () => {
      if (!diagnostic) return;
      el('diagnosticDialog').querySelector('pre').textContent = JSON.stringify(diagnostic, null, 2);
      el('diagnosticDialog').showModal();
    };
    el('diagnosticSave').onclick = () => {
      const blob = new Blob([el('diagnosticDialog').querySelector('pre').textContent], {type: 'application/json'});
      const url = URL.createObjectURL(blob), link = document.createElement('a');
      link.href = url; link.download = 'easyoffer-fill-diagnostic.json'; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    el('sidebarCancel').onclick = () => controlTask('cancelFill');
    el('sidebarUndo').onclick = async event => {
      const origin = tab, button = event.currentTarget;
      const taskId = button.dataset.taskId;
      button.disabled = true;
      try {
        if (!samePage(origin, await getActiveTab())) return;
        const result = await sendTabMessage(origin.id, { action: 'undoFillText', taskId }, 3000);
        if (!samePage(origin, tab)) return;
        if (!result?.success) showTaskFeedback('warning', result?.error || '这轮填写已失效。');
        else {
          clearResult();
          const changed = result.changed ?? result.kept;
          const kept = (changed ? `，${changed} 个字段已改动或移除` : '') +
            (result.rejected ? `，网页未保留 ${result.rejected} 个恢复值` : '');
          showTaskFeedback('info', `已恢复 ${result.restored} 个文本字段${kept}。下拉、日期和新增条目请自行核对。`);
        }
      } catch (error) {
        if (samePage(origin, tab)) showTaskFeedback('warning', friendlyTabError(error));
      } finally { button.disabled = false; }
    };
    el('captureResultBtn').onclick = event => captureCurrentJob(event, lastResult);
    el('highlightBtn').onclick = async () => {
      try {
        const active = await getActiveTab();
        const outcome = await sendTabTaskWithReady(active, { action: 'toggleFieldHighlights' }, 5000);
        if (samePage(tab, active)) showToast(outcome.response?.highlighted ? '已开启字段高亮' : '已关闭字段高亮');
      } catch (error) {
        showToast(friendlyTabError(error), 'warning');
      }
    };
    chrome.tabs.onActivated.addListener(info => {
      if (tab && info.windowId !== tab.windowId) return;
      refresh({ changedPage: true });
    });
    chrome.tabs.onUpdated.addListener((id, change, updated) => {
      if (!updated.active || (tab && id !== tab.id)) return;
      if (change.status === 'loading' || change.url) refresh({ changedPage: true });
      if (change.status === 'complete') refresh();
    });
    chrome.storage.onChanged.addListener((changes, area) => {
      const change = changes.jobAutofillData;
      if (area !== 'local' || !change?.newValue) return;
      const current = change.newValue;
      const previous = change.oldValue;
      const theme = current.settings?.uiTheme;
      if (theme && theme !== previous?.settings?.uiTheme) applyTheme(theme);
      const active = data => data?.profiles?.find(p => p.id === data.activeProfileId);
      const directory = data => data?.profiles?.map(p => [p.id, p.name]);
      if (JSON.stringify(directory(current)) === JSON.stringify(directory(previous)) &&
          JSON.stringify(active(current)) === JSON.stringify(active(previous))) return;
      void loadProfiles().then(updateStatus);
    });
    drawCatalog();
  }

  return { bind, refresh, clearResult, showDetails, rememberResult, verifyTask, confirmFillPage, isTaskRunning: () => taskRunning, profileChanged() {
    catalogRevision++;
    if (catalogProfileId !== currentProfile?.id) {
      catalogProfileId = currentProfile?.id;
      browseModule = '';
      openRecord = '';
      el('quickSearch').value = '';
      clearNotices();
    }
    const profile = profileForFilling(currentProfile);
    catalog = quickReferenceCatalog(profile);
    fullCatalog = quickReferenceCatalog(currentProfile);
    for (const [category, groups] of Object.entries(fullCatalog)) {
      for (const group of groups) {
        const available = catalog[category]?.find(candidate => candidate.section === group.section &&
          candidate.title === group.title && (!group.section || JSON.stringify(candidate.entry) === JSON.stringify(group.entry)));
        group.copyOnly = !available;
        if (available && !group.section) {
          for (const item of group.items) item.copyOnly = !available.items.some(candidate => candidate.label === item.label && candidate.val === item.val);
        }
      }
    }
    drawCatalog();
    if (!tab) refresh();
  }, isCurrentPage: origin => samePage(origin, tab) };
})();
