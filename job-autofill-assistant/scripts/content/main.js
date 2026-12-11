// ============================================================================
// Capybara 网申助手 content script —— main.js
// 入口：初始化、消息监听（fillForm/cancelFill 等）、全局 API 与测试钩子
// 本目录各文件按 manifest content_scripts 顺序在同一隔离世界全局作用域中执行；
// 跨文件引用在运行时解析，模块内顶层 const/let 统一为 var 以支持扩展重注入。
// ============================================================================

'use strict';

// 幂等状态：popup / 后台 action 的 ensureContentReady 会在"明确无接收端"时按 manifest
// 完整列表补注脚本；chrome.scripting.executeScript 的重注入与首次注入共享同一隔离世界，
// 因此标记必须挂在"仅在缺失时创建"的 globalThis 哨兵对象上——
// 直接 var xxx = false 会在二次执行时被重新赋值，导致重复注册。
var contentMainState = globalThis.__CAPYBARA_CONTENT_MAIN_STATE__;
if (!contentMainState) {
  contentMainState = { listenerBound: false, initDone: false };
  globalThis.__CAPYBARA_CONTENT_MAIN_STATE__ = contentMainState;
}
var contentMainVersion = globalThis.chrome?.runtime?.getManifest?.()?.version_name || globalThis.chrome?.runtime?.getManifest?.()?.version || 'development';

function publishSidePanel(message) {
  for (const port of contentMainState.sidePanelPorts || []) {
    try { port.postMessage({ ...message, url: location.href }); } catch { /* Panel already closed. */ }
  }
}

function getFillPageSummary() {
  const fields = new Set(discoverFillFields(document, contentMainState.watchSummaryRoot));
  if (contentMainState.pageObserver) contentMainState.summaryFields = fields;
  return describeFillPage(fields.size);
}

function describeFillPage(count) {
  // Some resume editors start with empty repeatable sections, or just a resume attachment.
  const hasResumeForm = count > 0 || [...document.querySelectorAll('input[type="file"]')].some(node =>
    !node.disabled && !outsideApplicationScope(node) && attachmentSlot(node) &&
    (isElementTrulyVisible(node) || isElementTrulyVisible(node.parentElement))) ||
    repeatModules().some(module => repeatAddControl(module, []));
  const summary = { fillableCount: count, hasResumeForm };
  if (!hasResumeForm) {
    const frames = [...document.querySelectorAll('iframe')].filter(frame => !frame.contentDocument &&
      !outsideApplicationScope(frame) && isElementTrulyVisible(frame) && frame.getBoundingClientRect().height >= 100);
    if (frames.length) {
      summary.embeddedCount = frames.length;
      if (frames.length === 1 && /^https?:\/\//i.test(frames[0].src)) summary.embeddedUrl = frames[0].src;
    }
  }
  return summary;
}

function publishPageSummary(summary) {
  if (!contentMainState.sidePanelPorts?.size) return;
  summary ||= getFillPageSummary();
  if (contentMainState.lastPageSummary?.fillableCount === summary.fillableCount &&
      contentMainState.lastPageSummary?.hasResumeForm === summary.hasResumeForm &&
      contentMainState.lastPageSummary?.embeddedCount === summary.embeddedCount &&
      contentMainState.lastPageSummary?.embeddedUrl === summary.embeddedUrl) return;
  contentMainState.lastPageSummary = summary;
  publishSidePanel({ kind: 'pageSummary', summary });
}

function observeFillPageSummary() {
  if (contentMainState.pageObserver) return;
  const dirty = new Set(), observers = new Map();
  const interesting = 'input,select,textarea,iframe,button,label,[role],[aria-haspopup],[contenteditable],[data-profile-section],h1,h2,h3,h4';
  const ignored = '[id^="job-autofill-"],[role="listbox"]';
  const frameFor = root => { try { return root.defaultView?.frameElement; } catch { return null; } };
  const parent = node => node.parentNode || node.host || (node.nodeType === 9 && frameFor(node)) || null;
  const inside = (node, scopes) => {
    for (; node; node = parent(node)) if (scopes.has(node)) return true;
    return false;
  };
  const onPage = node => {
    // Documents of old iframe navigations can still report isConnected.
    for (let root = node?.getRootNode(); root; root = node?.getRootNode()) {
      if (root === document) return true;
      node = root.host || frameFor(root);
      if (!node || (!root.host && node.contentDocument !== root)) return false;
    }
    return false;
  };
  let removed = false;
  let timer;
  const schedule = () => {
    if (timer) return;
    timer = setTimeout(() => {
      timer = null;
      if (activeFillTask?.running) { schedule(); return; }
      const fields = contentMainState.summaryFields;
      if (!fields || dirty.has(document) || dirty.has(document.documentElement) || dirty.has(document.body)) {
        publishPageSummary();
      } else {
        // Forget the previous contents of changed subtrees, then discover just their new fields.
        for (const field of fields) if (inside(field, dirty) || (removed && !onPage(field))) fields.delete(field);
        for (const node of dirty) {
          if (!onPage(node) || inside(parent(node), dirty)) continue;
          let host = node, visible = true;
          while (host) {
            if (host.closest?.('[hidden],[inert],[role="listbox"]')) { visible = false; break; }
            const root = host.getRootNode();
            host = root.host || frameFor(root);
            if (host?.tagName === 'IFRAME' && !isElementTrulyVisible(host)) { visible = false; break; }
          }
          if (visible) for (const field of discoverFillFields(node, contentMainState.watchSummaryRoot)) fields.add(field);
        }
        publishPageSummary(describeFillPage(fields.size));
      }
      if (removed) for (const [root, stop] of observers) if (!onPage(root)) { stop(); observers.delete(root); }
      dirty.clear(); removed = false;
    }, 220);
  };
  const relevant = node => node?.nodeType === 1 && !node.closest(ignored) &&
    (node.matches(interesting) || node.shadowRoot || node.childElementCount > 0);
  const handle = mutations => {
    for (const m of mutations) {
      if (m.target.closest?.(ignored)) continue;
      if (m.target.nodeName === 'STYLE' || m.target.nodeName === 'HEAD') { dirty.add(document); continue; }
      if (m.type === 'attributes') {
        if (relevant(m.target)) dirty.add(m.target);
      } else {
        for (const node of m.addedNodes) if (relevant(node)) dirty.add(node);
        for (const node of m.removedNodes) if (relevant(node)) removed = true;
        // Some widgets switch the inner input or change a label inside the same wrapper.
        const wrapper = m.target.closest?.('label,[role="combobox"],[aria-haspopup="listbox"],button,h1,h2,h3,h4');
        if (wrapper) {
          dirty.add(wrapper);
          if (wrapper.control) dirty.add(wrapper.control);
        }
      }
    }
    if (dirty.size || removed) schedule();
  };
  contentMainState.watchSummaryRoot = root => {
    if (observers.has(root)) return;
    const observer = new MutationObserver(handle);
    observer.observe(root, {childList: true, subtree: true, attributes: true,
      attributeFilter: ['disabled', 'readonly', 'hidden', 'inert', 'aria-hidden', 'aria-disabled', 'class', 'style', 'type','role','aria-haspopup','contenteditable','required','aria-required']});
    const loaded = event => { if (event.target.tagName === 'IFRAME') { dirty.add(event.target); removed = true; schedule(); } };
    root.addEventListener('load', loaded, true);
    observers.set(root, () => { observer.disconnect(); root.removeEventListener('load', loaded, true); });
  };
  contentMainState.watchSummaryRoot(document);
  contentMainState.pageObserver = () => {
    for (const stop of observers.values()) stop();
    observers.clear(); dirty.clear(); contentMainState.summaryFields = null;
    contentMainState.watchSummaryRoot = null;
    clearTimeout(timer);
    contentMainState.pageObserver = null;
  };
}

function publishSidePanelTarget() {
  if (!contentMainState.sidePanelPorts?.size) return;
  const selected = getFillTarget();
  const context = sidePanelRow(selected);
  const field = context?.row.fields.find(item => item.input === selected?.el);
  const detection = field?.detection || (selected?.el.isConnected && detectField(selected.el));
  const owned = selected?.el.isConnected && fieldOwnerHint(selected.el, getElementFeatures(selected.el));
  const target = selected?.el.isConnected && selected.url === location.href
    ? { id: selected.id, label: selected.label, kind: selected.kindName, section: context?.module.section,
        key: field?.key, row: context?.label,
        ownerType: owned ? detection?.fieldType || 'unknown' : undefined,
        fieldType: detection?.confidence >= FIELD_WRITE_MIN_CONFIDENCE ? detection.fieldType : undefined,
        identity: context ? Object.fromEntries(repeatRowIdentity(context.module, context.row)
          .map(({ key, actual }) => [key, actual])) : undefined }
    : null;
  if (target?.label === '加入党派时间' && selected.el.closest('.form-item--phoenix')) {
    target.partyStatus = beisenPartyStatus(selected.el.closest('.ux-standard-form'));
  }
  publishSidePanel({ kind: 'target', target });
}

function sidePanelRow(target) {
  if (!target?.el?.isConnected || target.url !== location.href || typeof repeatModules !== 'function') return null;
  for (const module of repeatModules()) {
    if (!module.root.contains(target.el)) continue;
    const { rows } = repeatRows(module);
    const row = rows.find(row => row.root.contains(target.el));
    if (row) return { module, row, label: `${module.label || '当前模块'} · 第 ${rows.indexOf(row) + 1} 条` };
  }
  return null;
}

function previewSidePanelRow(request, target) {
  contentMainState.rowPreview = null;
  const context = sidePanelRow(target);
  const entry = request.entry;
  if (!context || context.module.section !== request.section || !entry || typeof entry !== 'object' ||
      !repeatProfileEntries(context.module, { [request.section]: [entry] }).length) return { error: '请在网页选中同类条目中的一个字段。' };
  const identity = context.row.fields.filter(field => context.module.identity.includes(field.key) && fieldHasValue(field.input));
  if (identity.some(field => {
    const existing = repeatControlValue(field.input);
    const expected = repeatFieldValue(entry, field.key);
    return existing && !optionTextEquals(existing, expected);
  })) return { error: '这条网页记录已有不同的身份信息，请先核对或选一条空记录。' };
  const fields = context.row.fields.flatMap(({ input, detection, key }) => {
    const value = repeatFieldValue(entry, key);
    if (!key || detection.confidence < FIELD_WRITE_MIN_CONFIDENCE || !['string', 'number'].includes(typeof value) ||
        !String(value).trim() || !resolveFillTarget(input)) return [];
    return [{ input, key, value, label: fillTargetLabelOf(input), keep: fieldHasValue(input) }];
  });
  if (!fields.some(field => !field.keep)) return { error: '该条目没有可填的空白字段。' };
  const token = globalThis.crypto.randomUUID();
  contentMainState.rowPreview = { token, targetId: target.id, root: context.row.root, module: context.module, fields, entry,
    identity: repeatRowIdentity(context.module, context.row).map(({key,actual}) => [key,actual]) };
  return { token, row: context.label, fields: fields.map(({ label, value, keep }) => ({ label, value, keep })) };
}

async function applySidePanelRow(request, target) {
  const preview = contentMainState.rowPreview;
  if (!preview || preview.token !== request.token || preview.targetId !== target.id) return { error: '预览已失效，请重新选择目标。' };
  contentMainState.rowPreview = null;
  const { root, module, fields } = preview;
  const sameRecord = () => {
    if (!root.isConnected || request.url !== location.href) return false;
    const current = sidePanelRow(target);
    if (!current || current.row.root !== root || current.module.root !== module.root) return false;
    const identity = repeatRowIdentity(module, current.row);
    return preview.identity.every(([key,actual]) => identity.some(field => field.key === key && field.actual === actual)) &&
      (!identity.length || repeatIdentityMatches(module, current.row, [preview.entry]).length === 1);
  };
  if (!sameRecord()) return {error:'网页记录已变化，请重新预览后再填写。'};
  const task = startActiveFillTask('quick-entry', 'incremental');
  if (!task) return { error: '请等当前填写任务结束。' };
  task.profileId = request.profileId;
  task.panelOwned = true;
  const signal = task.controller.signal;
  const writes = [];
  let filled = 0;
  let pending = 0;
  try {
    for (const field of fields) {
      if (field.keep) continue;
      await waitForFillCheckpoint(task);
      if (signal.aborted || getFillTarget()?.id !== target.id || !sameRecord() ||
          !root.contains(field.input) || !resolveFillTarget(field.input) || fieldHasValue(field.input) ||
          repeatFieldKey(module.section, detectField(field.input)?.fieldType) !== field.key ||
          fillTargetLabelDrifted(field.label, fillTargetLabelOf(field.input))) { pending++; continue; }
      task.quickWriteTarget = field.input;
      try {
        if (await fillField(field.input, field.value, { signal, task })) writes.push(field);
        else pending++;
      } finally {
        task.quickWriteTarget = null;
      }
    }
    filled = (await settleFillWrites(writes.map(field => ({...field, valid:() => sameRecord() && root.contains(field.input) &&
      !fillTargetLabelDrifted(field.label, fillTargetLabelOf(field.input))})), task)).length;
    pending += writes.length - filled;
    if (filled) rememberPageFillSource(request.profileId, request.url);
    return { filled, pending };
  } finally {
    finishActiveFillTask(task);
  }
}

function publishSidePanelTask() {
  if (!contentMainState.sidePanelPorts?.size) return;
  publishSidePanel({ kind: 'task', ...sidePanelTaskState() });
}

// DOM references, matching evidence and the previous attempted value stay in the
// content script. The panel receives only a short-lived handle for this run.
function panelFieldToken(node) {
  if (!node) return '';
  const ids = contentMainState.fieldIds ||= new WeakMap();
  if (!ids.has(node)) ids.set(node, String(contentMainState.nextFieldId = (contentMainState.nextFieldId || 0) + 1));
  return ids.get(node);
}

function panelPendingRow(run, row, index, proof) {
  const field = row.element;
  const anchor = field && run.anchors.get(field);
  const required = Boolean(field?.required || field?.closest?.('[aria-required="true"],.is-required,.ant-form-item-required') ||
    field?.closest?.('.form-item--phoenix,.ant-form-item,.el-form-item')?.querySelector('.form-item__required,.ant-form-item-required'));
  const info = {id: String(index), label: row.label || '未命名字段', context: anchor?.label || '',
    required, kind: field?.tagName === 'SELECT' || field?.getAttribute('role') === 'combobox' || (field && isSelectWidget(field))
      ? 'select' : field?.tagName === 'TEXTAREA' ? 'textarea' : field?.type === 'date' || field?.type === 'month' ? 'date' : field ? 'field' : 'unknown',
    status: row.status, reason: row.reason,
    durationMs: Number.isFinite(row.durationMs) && row.durationMs >= 0 ? Math.round(row.durationMs) : null,
    via: ['sectionAlias','globalAlias','dateHint','extendedExact','patternExact','patternFuzzy','autocomplete','inputType',
      'unresolved_owner','ambiguous_alias','ambiguous_date','userCorrection'].includes(row.via) ? row.via : 'unknown'};
  info.locatable = Boolean(field?.isConnected || proof);
  info.retryable = Boolean(field?.isConnected && !proof && !field.closest('.ant-picker-range') &&
    (typeof row.value === 'string' || typeof row.value === 'number') && String(row.value).trim() &&
    row.confidence >= FIELD_WRITE_MIN_CONFIDENCE && fillIssueCanRetry(row.reason));
  run.issueEntries.set(info.id, {info, row, proof, anchor, owner:field?.isConnected ? snapshotFieldOwner(field) : null,
    label: field?.isConnected ? fillTargetLabelOf(field) : ''});
  return info;
}

function panelIssueField(entry, written) {
  const field = entry.row.element;
  if (entry.proof) {
    const item = beisenCurrentItem(entry.proof, {});
    if (!item) return null;
    if (!item.contains(field)) return item.querySelector('input:not([type=hidden]),textarea,select,.phoenix-select');
  }
  if (!field?.isConnected || (entry.owner && !matchesFieldOwner(field, entry.owner)) ||
      fillTargetLabelDrifted(entry.label, fillTargetLabelOf(field))) return null;
  if (entry.anchor) {
    const context = sidePanelRow({el:field,url:location.href});
    if (!context || context.row.root !== entry.anchor.root) return null;
    const identity = repeatRowIdentity(context.module, context.row);
    const describe = fields => JSON.stringify(fields.map(({key,actual}) => [key,actual]));
    if (describe(identity) !== entry.anchor.identity &&
        (written === undefined || !identity.some(item => item.input === field) ||
         describe(identity.filter(item => item.input !== field)) !== entry.anchor.identity ||
         !verifyFieldWrite(field,written))) return null;
  }
  return field;
}

async function panelProfileDigest(profile) {
  if (!profile) return '';
  const {resumeFile, attachments, attachmentContents, ...source} = profile;
  const data = profileForFilling(source);
  delete data.lastUsedAt;
  delete data.updatedAt;
  // Canonicalise keys. Storage normalisation may reorder properties on a timestamp-only update.
  const stable = (_key, value) => value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.keys(value).sort().map(key => [key, value[key]])) : value;
  const canonical = JSON.stringify(data, stable);
  if (!crypto.subtle) return canonical;
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical));
  return Array.from(new Uint8Array(digest)).join('.');
}

function guardFillProfileChange(notice) {
  if(activeFillTask?.running && activeFillTask.profileId &&
    (activeFillTask.profileId !== notice.activeProfileId || notice.changed)) cancelActiveFillTask();
}
function watchProfileChanges() {
  if(contentMainState.profilePort || !globalThis.chrome?.runtime?.connect) return;
  try {
    const port=chrome.runtime.connect({name:'easyoffer-profile-events'});
    contentMainState.profilePort=port;
    port.onMessage.addListener(handleProfileNotice);
    port.onDisconnect.addListener(()=>{
      if(contentMainState.profilePort!==port) return;
      contentMainState.profilePort=null;
      // A stopped worker cannot establish whether an in-flight result still belongs to this profile.
      if(activeFillTask?.running && activeFillTask.profileId) cancelActiveFillTask();
    });
  } catch { /* A disconnected extension cannot start a new background operation. */ }
}
async function actOnPanelIssue(request) {
  const run = contentMainState.panelRun;
  if (activeFillTask?.running || !run?.completion || run.url !== location.href || request.url !== run.url ||
      request.requestId !== run.requestId || !run.completion.results?.some(row => row.id === request.id)) {
    return {error: '任务或网页已变化，请重新填写。'};
  }
  const entry = run.issueEntries.get(request.id);
  const input = entry && panelIssueField(entry);
  if (input && ['required_attachment_missing','attachment_upload_failed'].includes(entry.row.reason)) {
    const anchor = attachmentFocusAnchor(input);
    if (!anchor || request.operation !== 'locate') return {error:'请在网页选择必填附件。'};
    anchor.scrollIntoView({block:'center',inline:'nearest'});
    anchor.focus({preventScroll:true});
    return {success:true};
  }
  if (!input || !isElementTrulyVisible(input)) return {error: '网页已更换该字段，请重新扫描。'};
  if (request.operation === 'quick' && entry.row.reason === 'manual_confirmation_required') {
    return {error: '请在网页核对后亲自确认。'};
  }
  if (request.operation === 'locate' || request.operation === 'quick') {
    input.scrollIntoView({block: 'center', inline: 'nearest'});
    input.focus({preventScroll: true});
    const selected = setFillTargetFromElement(input);
    if (request.operation === 'quick' && !selected) return {error: '已定位到网页，请手动选择该控件。'};
    if (request.operation === 'quick') run.selectedIssue = {id: request.id, targetId: getFillTarget().id};
    return {success: true};
  }
  if (request.operation !== 'retry' || !entry.info.retryable || request.profileId !== run.profileId) return {error: '当前资料已变化，请使用速查。'};
  const active = await runtimeSend({action: 'getActiveProfile'}, 3000);
  if (!active?.profile || active.profile.id !== run.profileId || !await run.profileDigest ||
      await panelProfileDigest(active.profile) !== await run.profileDigest || activeFillTask?.running ||
      run !== contentMainState.panelRun || run.url !== location.href || panelIssueField(entry) !== input ||
      !resolveFillTarget(input) || fieldHasValue(input) || detectField(input)?.fieldType !== entry.row.fieldType) {
    return {error: '字段已有内容或资料已变化，请在网页核对后使用速查。'};
  }
  const task = startActiveFillTask('retry', 'incremental');
  if (!task) return {error: '另一个任务正在进行。'};
  task.url = run.url;
  task.profileId = run.profileId;
  task.currentLabel = entry.info.label;
  task.undo = lastFillUndo?.url === task.url ? new Map(lastFillUndo.entries) : new Map();
  const controller = task.controller;
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    if (!(await fillField(input, entry.row.value, {signal: controller.signal, task}))) {
      return {cancelled: controller.signal.aborted, error: '重试后网页仍未接受该值，可以用资料速查或手动选择。'};
    }
    const kept = await settleFillWrites([{input, value:entry.row.value, valid:() =>
      !controller.signal.aborted && location.href === run.url && panelIssueField(entry, entry.row.value) === input}], task);
    if (!kept.length) return {cancelled: controller.signal.aborted, error: '网页未保留本次选择，请手动核对。'};
    resolvePanelIssue(run, entry);
    rememberPageFillSource(run.profileId, run.url);
    return {success: true};
  } finally { clearTimeout(timer); finishActiveFillTask(task); }
}

function resolvePanelIssue(run, entry, value = entry.row.value) {
  const id = entry?.info.id;
  const pending = run?.completion?.results?.find(row => row.id === id);
  if (!pending || run !== contentMainState.panelRun) return;
  if (entry.proof) {
    const row = run.beisenRows.find(row => row.proof === entry.proof);
    if (!row) return;
    const item = beisenCurrentItem(row.proof, {});
    if (!item) return;
    row.status = 'filled';
    row.reason = '';
    row.proof.retained = false;
    row.proof.expected = beisenCommittedResultValue(item,row.proof.label);
    row.edited = false;
    reconcileBeisenTextResult(run);
    return;
  }
  run.otherCounts[pending.status]--;
  run.otherCounts.filled++;
  run.otherDetails = run.otherDetails.filter(row => row.id !== id);
  run.completion.results = run.completion.results.filter(row => row.id !== id);
  const count = pending.status === 'failed' ? 'failedCount' : 'reviewCount';
  run.completion[count] = Math.max(0, (run.completion[count] || 0) - 1);
  run.completion.filledCount++;
  run.completion.revision = (run.completion.revision || 0) + 1;
  if (run.lateWrites) observeCommittedPanelWrite(run, {...entry.row,status:'filled',value}, Number(id));
}

// Job drafts use the latest retained write in this document. A pending quick write
// is checked again when the user requests a draft during site validation.
function pageFillSource(profileId, url) {
  contentMainState.sourceSequence = (contentMainState.sourceSequence || 0) + 1;
  return {profileId, url, sequence:contentMainState.sourceSequence};
}

function rememberPageFillSource(profileId, url, source = null) {
  if (!profileId || url !== location.href) return;
  source ||= pageFillSource(profileId, url);
  if (!contentMainState.fillSource || source.sequence > contentMainState.fillSource.sequence) {
    contentMainState.fillSource = source;
  }
}

function pageFillProfileId() {
  let latest = contentMainState.fillSource;
  if (latest?.url !== location.href) latest = null;
  for (const write of contentMainState.quickWrites?.values() || []) {
    if (write.source.url === location.href && (!latest || write.source.sequence > latest.sequence) &&
        fillWriteRetained(write)) latest = write.source;
  }
  return latest?.profileId || '';
}

function watchQuickField(target, request) {
  const input = target.el;
  const writes = contentMainState.quickWrites ||= new Map();
  writes.get(input)?.finish('superseded');
  const id = crypto.randomUUID();
  const write = {id, input, value:request.value, owner:target.proof, widget:target.kind === 'widget',
    source:pageFillSource(request.profileId, request.url), targetId:target.id};
  const expires = Date.now() + 8000;
  const events = new AbortController();
  const edited = event => { if (event.isTrusted) write.finish('edited'); };
  for (const name of ['beforeinput','input','change']) input.addEventListener(name, edited, {signal:events.signal});
  const timer = setInterval(() => {
    if (request.url !== location.href || !fillWriteRetained(write)) write.finish('reset');
    else if (Date.now() >= expires) write.finish('confirmed');
  }, 600);
  write.finish = status => {
    clearInterval(timer);
    events.abort();
    writes.delete(input);
    write.status = status;
    if (status === 'confirmed' || (status === 'edited' && fillWriteRetained(write))) {
      rememberPageFillSource(request.profileId, request.url, write.source);
    }
    if (status !== 'confirmed' && contentMainState.lastQuickWrite === write) contentMainState.lastQuickWrite = null;
    publishSidePanel({kind:'quickWrite', id, targetId:target.id, status});
  };
  writes.set(input, write);
  contentMainState.lastQuickWrite = write;
  return id;
}

// Keep a short window for ordinary framework rollbacks after reporting the first result.
// A trusted edit retires just that write. Rechecking never writes to the field.
function observeCommittedPanelWrite(run, row, index) {
  if (!row.element?.isConnected || row.value == null) return;
  run.lateWrites.set(row.element, {row,index,owner:snapshotFieldOwner(row.element)});
  run.lateUntil = Date.now() + 8000;
}

function reconcilePanelWrites(run) {
  if (!run?.completion || !run.lateWrites?.size || run.url !== location.href) return false;
  let changed = false;
  for (const [input, {row,index,owner}] of run.lateWrites) {
    if (fillWriteRetained({input, value:row.value, owner})) continue;
    run.lateWrites.delete(input);
    row.status = 'needs_review';
    row.reason = matchesFieldOwner(input,owner) ? input.getAttribute('data-easyoffer-write-reason') || 'value_reset' : 'target_replaced';
    const info = panelPendingRow(run, row, index);
    run.issueEntries.get(info.id).owner = owner;
    if (row.reason === 'target_replaced') info.retryable = info.locatable = false;
    run.otherCounts.filled--;
    run.otherCounts.needs_review++;
    run.otherDetails.push(info);
    run.completion.filledCount--;
    run.completion.reviewCount = (run.completion.reviewCount || 0) + 1;
    run.completion.results.push(info);
    changed = true;
  }
  if (changed) run.completion.revision = (run.completion.revision || 0) + 1;
  if (Date.now() >= run.lateUntil) run.lateWrites.clear();
  return changed;
}

// A React form can roll back a controlled input after the fill task has finished.
// Value-property changes need no DOM mutation. Only a verified original write can
// change status. Never send its committed value or row identity to the side panel.
function reconcileBeisenTextResult(run) {
  if (!run?.completion || run.url !== location.href || !run.beisenRows?.length) return false;
  const cache = {};
  const byItem = new Map();
  const totals = {...run.otherCounts};
  const details = [...run.otherDetails];
  for (const row of run.beisenRows) {
    const item = beisenCurrentItem(row.proof, cache);
    if (!row.edited && row.proof.expected != null) {
      row.reason = beisenResultStatus(row.proof, item);
      row.status = row.reason ? 'needs_review' : row.proof.retained ? 'skipped_has_value' : 'filled';
    }
    const key = item || row.proof.item;
    const previous = byItem.get(key);
    if (!previous || beisenResultRank(row) > beisenResultRank(previous)) byItem.set(key, row);
  }
  for (const {info, status, reason} of byItem.values()) {
    totals[status] = (totals[status] || 0) + 1;
    if (status === 'needs_review' || status === 'failed') details.push({...info, status, reason});
  }
  const result = run.completion;
  if (result.filledCount === totals.filled && result.reviewCount === totals.needs_review &&
      result.skippedCount === totals.skipped_has_value && result.failedCount === totals.failed &&
      JSON.stringify(result.results) === JSON.stringify(details)) return false;
  Object.assign(result, {filledCount: totals.filled, reviewCount: totals.needs_review, skippedCount: totals.skipped_has_value,
    failedCount: totals.failed, results: details, revision: (result.revision || 0) + 1});
  return true;
}

function watchBeisenTextResult(run) {
  if ((!run?.lateWrites?.size && !run?.beisenRows?.some(row => !row.edited && row.proof.expected != null)) ||
      run.textTimer || !contentMainState.sidePanelPorts?.size || run.url !== location.href) return;
  run.textTimer = setTimeout(() => {
    run.textTimer = null;
    if (contentMainState.panelRun !== run || activeFillTask?.running || !contentMainState.sidePanelPorts?.size) return;
    const updated = reconcilePanelWrites(run);
    if (reconcileBeisenTextResult(run) || updated) publishSidePanelTask();
    watchBeisenTextResult(run);
  }, 1200);
}

function sidePanelTaskState() {
  const task = activeFillTask;
  const run = contentMainState.panelRun;
  if (!task?.running && run?.completion) {
    reconcilePanelWrites(run);
    reconcileBeisenTextResult(run);
    watchBeisenTextResult(run);
  }
  contentMainState.taskRevision = (contentMainState.taskRevision || 0) + 1;
  return {
    sequence: contentMainState.taskRevision,
    running: Boolean(task?.running), paused: Boolean(task?.paused), blocked: Boolean(task?.blockingDialog),
    taskId: task?.id, done: task?.done || 0, total: task?.total || 0, label: task?.currentLabel || '', stage: task?.stage,
    skipToken: task?.running && !task.paused ? panelFieldToken(task.currentInput) : '',
    undoId: lastFillUndo?.url === location.href ? lastFillUndo.id : null,
    completion: !task?.running && run?.url === location.href ? run.completion : null,
    requestId: run?.url === location.href ? run.requestId : null
  };
}

function startSidePanelFill(request) {
  if (request.url !== location.href) return { success: false, error: '页面已切换，请重新选择填写页面。' };
  if (activeFillTask?.running) return { success: false, error: '已有填写任务正在进行。' };
  const summary = getFillPageSummary();
  if (!summary.hasResumeForm) return { success: false, error: summary.embeddedCount
    ? '当前页的嵌入区域无法读取，请在原页打开表单。' : '未检测到网申表单，请先进入简历填写页。' };
  if (!contentMainState.beisenResultEditListenerBound) {
    contentMainState.beisenResultEditListenerBound = true;
    const stopCheckingEditedField = event => {
      const run = contentMainState.panelRun;
      if (!event.isTrusted || !run?.beisenRows || run.url !== location.href) return;
      if (event.type === 'beforeinput' || event.type === 'input' || event.type === 'change') {
        run.lateWrites?.delete(event.composedPath?.()[0] || event.target);
      } else if (event.type === 'click' || (event.type === 'keydown' && ['Enter', ' ', 'ArrowDown', 'ArrowUp'].includes(event.key))) {
        const shell = event.target.closest?.(QUICK_FIELD_SHELL);
        if (shell && run.lateWrites?.size) for (const input of run.lateWrites.keys()) if (shell.contains(input)) run.lateWrites.delete(input);
      }
      let item = event.target.closest?.('.form-item--phoenix');
      if (event.type === 'click' || event.type === 'keydown') {
        if (event.type === 'keydown' && !['Enter', ' '].includes(event.key)) return;
        const menu = event.target.closest?.('.phoenix-selectList__listItem,.phoenix-calendar-cell,.phoenix-calendar-month-panel-cell,.selector-footer-button');
        if (menu && run.openedWidget) item = run.openedWidget;
        else if (item && event.target.closest('.phoenix-select')) {
          run.openedWidget = item;
          return;
        } else if (!event.target.closest?.('.phoenix-radio')) {
          run.openedWidget = null;
          return;
        }
      }
      if (!item) return;
      const cache = {};
      for (const row of run.beisenRows) {
        if (row.edited || row.proof.expected == null || row.proof.label !== beisenLabel(item) ||
            beisenCurrentItem(row.proof, cache) !== item) continue;
        if (event.type === 'beforeinput' || event.type === 'click' || event.type === 'keydown') {
          row.reason = beisenResultStatus(row.proof, item);
          row.status = row.reason ? 'needs_review' : row.proof.retained ? 'skipped_has_value' : 'filled';
        }
        row.edited = true;
      }
    };
    for (const type of ['beforeinput', 'input', 'change', 'click', 'keydown']) document.addEventListener(type, stopCheckingEditedField, true);
  }
  const run = { requestId: request.requestId, profileId: request.profile.id, url: location.href,
    mode: request.mode, ai: Boolean(request.ai), completion: null, issueEntries: new Map(), startedAt: performance.now() };
  run.profileDigest = panelProfileDigest(request.profile).catch(() => '');
  contentMainState.panelRun = run;
  const work = run.ai ? aiStepByStepFill(request.profile)
    : fillForm(request.profile, { mode: run.mode, completeRows: request.completeRows === true });
  const task = activeFillTask;
  if (task) task.panelOwned = true;
  work.then(result => {
    // 侧栏只需要计数和核对提示，避免传输 DOM 元素或整份填写记录。
    const { filledCount, count, cancelled, error, manualFields, skippedCount, reviewCount, failedCount, aiConfigured } = result || {};
    run.completion = { filledCount: filledCount ?? count ?? 0, cancelled, error, manualFields,
      skippedCount, reviewCount, failedCount, aiConfigured, durationMs: Math.round(performance.now() - run.startedAt), results: [] };
    run.beisenRows = [];
    if (run.completion.filledCount) rememberPageFillSource(run.profileId, run.url);
    run.otherCounts = {filled: run.completion.filledCount, needs_review: reviewCount || 0,
      skipped_has_value: skippedCount || 0, failed: failedCount || 0};
    run.otherDetails = [];
    run.lateWrites = new Map();
    run.anchors = new WeakMap();
    for (const module of repeatModules()) {
      const {rows} = repeatRows(module);
      rows.forEach((row, index) => {
        const anchor = {root: row.root, label: `${module.label || '当前模块'} · 第 ${index + 1} 条`,
          identity: JSON.stringify(repeatRowIdentity(module,row).map(({key,actual}) => [key,actual]))};
        for (const {input} of row.fields) run.anchors.set(input,anchor);
      });
    }
    for (const [index, row] of (result?.results || []).entries()) {
      const {label, status, reason} = row;
      const proof = beisenResultProofs.get(row);
      const pending = status === 'needs_review' || status === 'failed';
      const info = (pending || proof) && panelPendingRow(run, row, index, proof);
      if (pending) run.completion.results.push(info);
      if (proof) {
        run.beisenRows.push({proof, info, label, status, reason});
        if (Object.hasOwn(run.otherCounts, status)) run.otherCounts[status]--;
      } else if (pending) run.otherDetails.push(info);
      else if (status === 'filled') observeCommittedPanelWrite(run, row, index);
    }
  }, error => {
    run.completion = error.name === 'AbortError' || task?.controller.signal.aborted
      ? { cancelled: true } : { error: error.message || String(error) };
  }).then(() => {
    Object.assign(run.completion, { requestId: run.requestId, mode: run.mode, ai: run.ai, profileId: run.profileId,
      undoable: task?.undo?.size || 0, completedAt: new Date().toISOString() });
    publishSidePanelTask();
  });
  return { success: true, accepted: true, requestId: run.requestId };
}

// ========================================================================
// 消息监听：main.js 一执行就注册（先于 init 的定时器/DOM 等待），
// 保证 popup 打开瞬间 contentPing 即可命中；扩展重注入时只注册一次。
// ========================================================================

function bindContentMessageListener() {
  if (contentMainState.listenerBound) return;
  contentMainState.listenerBound = true;

  contentMainState.sidePanelPorts = new Set();
  chrome.runtime.onConnect?.addListener(port => {
    if (port.name !== 'yanyu-side-panel') return;
    watchProfileChanges();
    watchSidebarPageWidth(port);
    contentMainState.sidePanelPorts.add(port);
    yanyuDockState.fallbackOpen = false;
    yanyuSetDockVisible(false, false, false);
    if (regionFillState?.phase === 'panel') showRegionEntryPanel();
    for (const id of ['job-autofill-copy-panel', 'job-autofill-ai-panel']) {
      const drawer = document.getElementById(id);
      if (drawer) drawer.style.display = 'none';
    }
    setFillTargetFromElement(document.activeElement);
    publishSidePanelTarget();
    contentMainState.lastPageSummary = null;
    observeFillPageSummary();
    publishPageSummary();
    publishSidePanelTask();
    port.onDisconnect.addListener(() => {
      contentMainState.sidePanelPorts.delete(port);
      if (!contentMainState.sidePanelPorts.size && regionFillState) exitRegionFillMode();
      if (!contentMainState.sidePanelPorts.size) {
        contentMainState.pageObserver?.();
        contentMainState.rowPreview = null;
        if (activeFillTask?.panelOwned) cancelActiveFillTask();
      }
    });
  });

  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (!request || typeof request.action !== 'string') return;

    if (request.action === 'selectRegionEntry' || request.action === 'cancelRegionSelection') {
      const state = regionFillState;
      const valid = state?.phase === 'panel' && state.panelToken && request.token === state.panelToken &&
        request.url === location.href && state.lastHref === location.href;
      if (valid && request.action === 'cancelRegionSelection') exitRegionFillMode();
      const success = valid && (request.action === 'cancelRegionSelection' ||
        applySelectedRegionEntry(state, request.category, request.idx));
      sendResponse({ success: Boolean(success) });
      return false;
    }

    // 连通性探测：init 未完成也应答，popup 只需确认脚本已就位
    if (request.action === 'contentPing') {
      sendResponse({
        success: true,
        ready: true,
        pageSummary: getFillPageSummary(),
        version: contentMainVersion,
        initialized: contentMainState.initDone
      });
      return false;
    }

    if (request.action === 'readJobPosting') {
      sendResponse({...readJobPosting(), usedProfileId:pageFillProfileId()});
      return false;
    }

    if (request.action === 'confirmQuickAssociation') {
      const write = contentMainState.lastQuickWrite;
      sendResponse({retained:Boolean(write && write.id === request.id && write.source.url === location.href &&
        write.targetId === getFillTarget()?.id && write.status === 'confirmed' && fillWriteRetained(write))});
      return false;
    }

    if (request.action === 'sidePanelFillField') {
      const target = getFillTarget();
      if (request.url !== location.href || target?.url !== location.href || target?.id !== request.targetId || activeFillTask?.running) {
        publishSidePanelTarget();
        sendResponse({ filled: false, reason: activeFillTask?.running ? 'task-running' : 'target-changed' });
        return false;
      }
      const run = contentMainState.panelRun;
      const issue = run?.selectedIssue?.targetId === request.targetId ? run.issueEntries.get(run.selectedIssue.id) : null;
      const task = startActiveFillTask('quick-field', 'incremental');
      task.profileId = request.profileId;
      task.panelOwned = true;
      task.quickWriteTarget = target.el;
      fillTargetWithCopyValue(request.value, task).then(result => {
        if (result.filled) result.writeId = watchQuickField(target, request);
        if (result.filled && issue && panelIssueField(issue, request.value) === target.el) resolvePanelIssue(run, issue, request.value);
        publishSidePanelTarget();
        sendResponse(result);
      }).catch(() => sendResponse({filled: false, reason: 'write-error'})).finally(() => finishActiveFillTask(task));
      return true;
    }
    if (request.action === 'sidePanelPreviewEntry' || request.action === 'sidePanelApplyEntry') {
      const target = getFillTarget();
      if (request.url !== location.href || !target?.el?.isConnected || target.url !== request.url ||
          target.id !== request.targetId || activeFillTask?.running) {
        sendResponse({ error: '网页目标已变化或正在填写，请重新选择。' });
        return false;
      }
      if (request.action === 'sidePanelPreviewEntry') {
        sendResponse(previewSidePanelRow(request, target));
        return false;
      }
      applySidePanelRow(request, target).then(sendResponse).catch(() => sendResponse({ error: '填写中断，请核对已写入的字段。' }));
      return true;
    }
    if (request.action === 'startSidePanelFill') {
      sendResponse(startSidePanelFill(request));
      return false;
    }
    if (request.action === 'panelIssueAction') {
      actOnPanelIssue(request).then(sendResponse).catch(() => sendResponse({error: '操作中断，请核对页面。'}));
      return true;
    }
    if (request.action === 'skipFillField') {
      const matches = request.taskId === activeFillTask?.id && request.token &&
        request.token === panelFieldToken(activeFillTask?.currentInput);
      sendResponse({success: Boolean(matches && skipActiveFillField())});
      return false;
    }
    if (request.action === 'queryFillTaskState') {
      sendResponse({ ...sidePanelTaskState(), url: location.href });
      return false;
    }
    if (request.action === 'undoFillText') {
      undoFillText(request.taskId).then(result => {
        if (result.success) {
          contentMainState.panelRun = null;
          publishSidePanelTask();
        }
        sendResponse(result);
      }).catch(() => sendResponse({success:false, error:'撤销已中断，请核对网页。'}));
      return true;
    }
    if (request.action === 'pauseFill') {
      const matches = !request.taskId || request.taskId === activeFillTask?.id;
      sendResponse({ success: matches && toggleActiveFillPause(), paused: Boolean(activeFillTask?.paused) });
      return false;
    }
    if (request.action === 'toggleFieldHighlights') {
      toggleFieldHighlights();
      sendResponse({ success: true, highlighted: isHighlightingFields });
      return false;
    }
    if (request.action === 'fillForm') {
      if (!request.sidePanel && typeof yanyuSetDockVisible === 'function') yanyuSetDockVisible(true, true);
      fillForm(request.profile, { mode: request.mode === 'incremental' ? 'incremental' : 'full', completeRows: request.completeRows === true }).then(result => {
        // 引擎的软失败（如"已有填充任务正在进行"）带 error 字段：如实返回 success:false
        if (result && result.error) {
          sendResponse({ success: false, error: result.error, cancelled: !!result.cancelled, result });
        } else {
          sendResponse({ success: true, result });
        }
      }).catch(err => {
        sendResponse({ success: false, error: err.message });
      });
      return true;
    }
    if (request.action === 'cancelFill') {
      sendResponse({ success: true, cancelled: (!request.taskId || request.taskId === activeFillTask?.id) && cancelActiveFillTask() });
      return false;
    }
    if (request.action === 'aiStepByStepFill') {
      aiStepByStepFill(request.profile).then(result => {
        if (result && result.error) {
          sendResponse({ success: false, error: result.error, result });
        } else {
          sendResponse({ success: true, result });
        }
      }).catch(err => {
        sendResponse({ success: false, error: err.message });
      });
      return true;
    }
    if (request.action === 'startRegionFill') {
      startRegionFillFlow().then(result => {
        if (!result || result.started !== true) {
          sendResponse({ success: false, error: result?.error || '选区填入未启动', result });
        } else {
          sendResponse({ success: true, result });
        }
      }).catch(err => {
        sendResponse({ success: false, error: err.message });
      });
      return true;
    }
    if (request.action === 'toggleDock') {
      const dock = document.getElementById('job-autofill-dock');
      const visible = dock ? dock.style.display === 'none' : true;
      yanyuSetDockVisible(visible, true);
      sendResponse({ success: true, visible });
      return false;
    }
    if (request.action === 'showDock') {
      // 已有选区流程时不重启/清空选区：只负责把同一个 dock host 显示出来。
      const regionState = typeof regionFillState !== 'undefined' ? regionFillState : null;
      yanyuDockState.fallbackOpen = true;
      let visible = yanyuSetDockVisible(true, true);
      if (visible && regionState?.phase === 'select') {
        document.getElementById('job-autofill-dock')?.setAttribute('data-region-active', 'true');
      } else if (visible && regionState?.phase === 'panel' && typeof yanyuShowRegionView === 'function') {
        visible = yanyuShowRegionView();
      }
      sendResponse(visible
        ? { success: true, visible: true }
        : { success: false, visible: false, error: '悬浮助手尚未就绪，请刷新网页后重试' });
      return false;
    }
  });
}

// ========================================================================
// 初始化
// ========================================================================

function init() {
  if (contentMainState.initDone) return;
  contentMainState.initDone = true;

  console.log('[易offer] Content Script 已加载');

  const pageUrl = window.location || {href:'',hostname:'',pathname:'',hash:''};
  let timer, observedUrl = pageUrl.href;
  const markers = '.job-title,.job-name,.position-title,.position-name,.company-name,[data-job-title],[data-position-name],[class*="jobTitle"],[class*="positionTitle"],[itemtype*="JobPosting"],script[type="application/ld+json"]';
  const jobUrl = () => /(?:recruit|career|zhaopin|job|apply|position|campus)/i.test(pageUrl.hostname+pageUrl.pathname+pageUrl.hash);
  const schedule = () => { clearTimeout(timer); timer=setTimeout(cacheJobMetaFromPage,250); };
  const visit = () => {
    observedUrl=pageUrl.href;
    if (jobUrl() || document.querySelector?.(markers)) schedule();
    if (!usesNativeSidebar()) createFloatingButton();
  };
  visit();
  for (const type of ['pageshow','hashchange','popstate']) window.addEventListener(type,visit);
  if(window.MutationObserver && document.body) {
    new MutationObserver(mutations=>{
      if(observedUrl!==pageUrl.href) { visit(); return; }
      for (const m of mutations) {
        const host = m.target.nodeType===1 ? m.target : m.target.parentElement;
        if(host?.closest?.('#job-autofill-dock,[id^="job-autofill-"]')) continue;
        if(host?.closest?.(markers) || [...m.addedNodes].some(n=>n.nodeType===1 &&
            (n.matches(markers) || n.firstElementChild && n.querySelector(markers)))) {schedule(); break;}
      }
    }).observe(document.body,{childList:true,subtree:true,characterData:true});
  }
}

function handleProfileNotice(state) {
  guardFillProfileChange(state);
  if (regionFillState?.profile?.id && regionFillState.profile.id !== state?.activeProfileId) exitRegionFillMode();
  if (yanyuDockState.host) {
    if(state?.theme) applyFloatTheme(state.theme);
    if(yanyuDockState.profileMenuOpen) refreshProfilesMenu();
    const panel=document.getElementById('job-autofill-copy-panel');
    const copilot=document.getElementById('job-autofill-ai-panel');
    if (panel?.style.display==='flex' || copilot?.style.display==='flex') {
      const request=contentMainState.profileUiRevision=(contentMainState.profileUiRevision||0)+1;
      runtimeSend({action:'getActiveProfile',forFilling:true},8000).then(r=>{
        if(request!==contentMainState.profileUiRevision) return;
        currentActiveProfile=r?.profile||null;
        if (panel?.style.display==='flex' && currentActiveProfile) {
          const kw=panel.querySelector('#job-autofill-copy-search-input')?.value.trim();
          if(kw) renderSearchResults(currentActiveProfile,kw);
          else renderCopyChips(currentActiveProfile,panel.querySelector('.job-autofill-tab-btn.active')?.dataset.tab||'basic');
        }
      }).catch(()=>{});
    } else currentActiveProfile=null;
  }
}


// 供 node 端 test/run.mjs 做单测的钩子（页面逻辑不使用）
globalThis.__CAPYBARA_SMART_FILL_TEST_HOOKS__ = {
  smartFillMatchOptionText,
  detectField,
  waitFor,
  fillSelectWidget,
  fillSmartFillCascadeGroup,
  fillForm,
  cancelActiveFillTask,
  assignAiCatalog,
  matchFieldType,
  computeAgeFromBirthDate,
  getCopyItemsForCategory,
  normalizeSmartFillAiItem,
  collectSmartFillFields,
  resolveSmartFillField,
  aiSmartFill,
  isWidgetSelectTrigger,
  aiMappingPayload,
  validateSmartFillValue,
  fillField,
  setFillTargetFromElement,
  getFillTarget,
  fillTargetWithCopyValue,
  applyCopyItem,
  updateFillTargetBar,
  regionRectsIntersectionArea,
  regionControlOverlapRatio,
  regionDateSideOfLabel,
  regionFieldizeEntry,
  regionMatchRuleField,
  regionSplitDateRangeRefs,
  regionPanelCategories,
  collectRegionFields,
  collectYanyuRegionFields,
  regionFillApply,
  runRegionFill,
  startRegionFillFlow,
  isRegionFillRunning,
  aiStepByStepFill,
  enterRegionSelectMode,
  finishRegionSelect,
  exitRegionFillMode,
  isRegionFillActive
};

// 页面加载完成后初始化；监听器在 main.js 执行时即注册（早于 init 的任何等待）
bindContentMessageListener();
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init, { once: true });
} else {
  init();
}
