// ============================================================================
// Background Service Worker
// 处理跨页面消息和数据管理
// ============================================================================

// 导入storage manager（在service worker中需要用importScripts）
importScripts('profile-schema.js', 'attachments.js', 'storage.js', 'resume-parser.js', 'content-ready.js', 'backup-directory.js');

console.log('[易offer] Background Service Worker 已启动');

// 初始化存储
const storageReady = storageManager.initialize();
storageReady.then(() => {
  console.log('[易offer] 存储初始化完成');
}).catch((error) => {
  console.error('[易offer] 存储初始化失败，后续消息将返回结构化错误', error?.message || error);
});

// ============================================================================
// 工具栏图标：优先打开浏览器侧栏，旧入口使用页内悬浮助手。
// ----------------------------------------------------------------------------
// manifest 配置 default_popup 时由 popup 承载入口，不能再注册 onClicked；
// 仅在未配置 default_popup 时保留 onClicked 回退，点击唤出页面右下角助手。
// 连通性只沿用 content-ready 的严格编排：仅在"明确无接收端"时补注；超时或
// message port closed 一律不盲注入。任务（showDock）只发送一次；同一 tab
// 的快速连点在首次流程结束前直接忽略。
// ============================================================================

const ACTION_MANIFEST = chrome.runtime.getManifest();
const ACTION_HAS_DEFAULT_POPUP = Boolean(ACTION_MANIFEST.action?.default_popup);
const nativePanelBehavior = ACTION_MANIFEST.side_panel && chrome.sidePanel?.setPanelBehavior
  ? chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).then(() => true, error => {
    console.warn('[易offer] 无法开启原生侧栏:', error.message);
    return false;
  })
  : Promise.resolve(false);
const ACTION_DEFAULT_TITLE = ACTION_MANIFEST.action?.default_title ||
  ACTION_MANIFEST.name || '易offer 网申填写助手';
const ACTION_ERROR_RESET_MS = 5000;
const DOCK_TASK_TIMEOUT_MS = 5000;
const actionClicksInFlight = new Set();
const actionFeedbackTimers = new Map();

// 仅在 manifest 未配置 default_popup 时注册回退入口，避免与 popup 重复触发。
if (!ACTION_HAS_DEFAULT_POPUP) {
  chrome.action.onClicked.addListener(async (clickedTab) => {
    if (await nativePanelBehavior) return;
    const tabId = clickedTab && Number.isInteger(clickedTab.id) ? clickedTab.id : null;
    if (ACTION_MANIFEST.side_panel && chrome.sidePanel?.open && tabId !== null) {
      try {
        await chrome.sidePanel.open({ tabId });
        clearActionFailure(tabId);
      } catch (error) {
        showActionFailure(tabId, error.message);
      }
      return;
    }
    if (tabId !== null) {
      startActionClick(clickedTab, tabId);
      return;
    }
    void resolveActiveTabAndStart();
  });
}

/** 同步占位 in-flight，保证同一 tabId 的快速连点不会并发补注/发送。 */
function startActionClick(tab, tabId) {
  if (actionClicksInFlight.has(tabId)) return;
  actionClicksInFlight.add(tabId);
  void handleActionClick(tab)
    .finally(() => actionClicksInFlight.delete(tabId));
}

async function resolveActiveTabAndStart() {
  try {
    const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
    const tab = tabs && tabs[0];
    if (!tab || !Number.isInteger(tab.id)) {
      console.warn('[易offer] 未找到可用的活动标签页');
      return;
    }
    startActionClick(tab, tab.id);
  } catch (error) {
    console.warn('[易offer] 读取活动标签页失败:', error?.message || error);
  }
}

async function handleActionClick(tab) {
  const tabId = tab.id;
  try {
    await showDockForTab(tab);
    clearActionFailure(tabId);
  } catch (error) {
    showActionFailure(tabId, error?.message || String(error));
  }
}

async function showDockForTab(tab) {
  const outcome = await ContentReady.runTabTask({
    url: tab.url || tab.pendingUrl || '',
    sendPing: () => pingContentScript(tab.id),
    inject: () => injectContentScriptsIntoTab(tab.id),
    sendTask: () => sendTabMessage(tab.id, { action: 'showDock' }, DOCK_TASK_TIMEOUT_MS)
  });
  if (!outcome.ok) throw new Error(outcome.message);

  const response = outcome.response;
  if (!response || response.success !== true || response.visible !== true) {
    throw new Error(response?.error || '悬浮助手未能显示，请刷新页面后重试');
  }
  return response;
}

/** contentPing 短超时；超时/通道错误都交给 ContentReady 分类，不在这里补注。 */
function pingContentScript(tabId) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      reject(new Error('contentPing 等待页面应答超时'));
    }, ContentReady.PING_TIMEOUT_MS);

    try {
      chrome.tabs.sendMessage(tabId, { action: 'contentPing' }, (response) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message || '消息通道错误'));
          return;
        }
        resolve(response);
      });
    } catch (error) {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        reject(error);
      }
    }
  });
}

/** 按 manifest 的 content_scripts 完整顺序补注：CSS 先，JS 逐个执行。 */
async function injectContentScriptsIntoTab(tabId) {
  const plan = ContentReady.buildScriptPlan(chrome.runtime.getManifest());
  for (const cssFile of plan.cssFiles) {
    await chrome.scripting.insertCSS({ target: { tabId }, files: [cssFile] });
  }
  for (const jsFile of plan.jsFiles) {
    await chrome.scripting.executeScript({ target: { tabId }, files: [jsFile] });
  }
}

/** 发送一次消息并等待页面应答；超时只失败，不触发补注或重发。 */
function sendTabMessage(tabId, message, timeoutMs) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      reject(new Error('等待页面响应超时'));
    }, timeoutMs);

    try {
      chrome.tabs.sendMessage(tabId, message, (response) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message || '消息通道错误'));
          return;
        }
        resolve(response);
      });
    } catch (error) {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        reject(error);
      }
    }
  });
}

/** 失败反馈：badge + tooltip 显示原因，短暂保留后恢复默认。 */
function showActionFailure(tabId, message) {
  const reason = String(message || '助手未能启动').replace(/\s+/g, ' ').trim().slice(0, 120);
  try {
    chrome.action.setBadgeBackgroundColor({ tabId, color: '#dc2626' }, () => { void chrome.runtime.lastError; });
    chrome.action.setBadgeText({ tabId, text: '!' }, () => { void chrome.runtime.lastError; });
    chrome.action.setTitle({ tabId, title: `${ACTION_DEFAULT_TITLE}：${reason}` }, () => { void chrome.runtime.lastError; });
  } catch (error) {
    console.warn('[易offer] 写入 action 失败提示失败:', error?.message || error);
  }

  const previous = actionFeedbackTimers.get(tabId);
  if (previous) clearTimeout(previous);
  const timer = setTimeout(() => {
    actionFeedbackTimers.delete(tabId);
    clearActionFailure(tabId);
  }, ACTION_ERROR_RESET_MS);
  actionFeedbackTimers.set(tabId, timer);
}

function clearActionFailure(tabId) {
  const timer = actionFeedbackTimers.get(tabId);
  if (timer) clearTimeout(timer);
  actionFeedbackTimers.delete(tabId);
  try {
    chrome.action.setBadgeText({ tabId, text: '' }, () => { void chrome.runtime.lastError; });
    chrome.action.setTitle({ tabId, title: ACTION_DEFAULT_TITLE }, () => { void chrome.runtime.lastError; });
  } catch { /* 标签页可能已关闭 */ }
}

// 数据操作串行执行；导出/导入先等待编辑页保存，避免与队列互相等待。
let dataMessageQueue = Promise.resolve();
// Only pages where the user opened the assistant receive invalidations. Never send the storage snapshot.
const profileWatchers = new Set();
chrome.runtime.onConnect?.addListener(port=>{
  if(port.name!=='easyoffer-profile-events' || !port.sender?.tab) return;
  profileWatchers.add(port);
  port.onDisconnect.addListener(()=>profileWatchers.delete(port));
});
function notifyProfileEditors(change) {
  if(!change || !profileWatchers.size) return;
  const next=change.newValue, old=change.oldValue, id=next?.activeProfileId;
  const before=old?.profiles?.find(p=>p.id===id), after=next?.profiles?.find(p=>p.id===id);
  const comparable=p=>{if(!p)return '';const {lastUsedAt,updatedAt,createdAt,...fields}=p;return JSON.stringify(fields,
    (_k,v)=>v && typeof v==='object' && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);};
  const message={activeProfileId:after?id:null,changed:comparable(before)!==comparable(after),theme:next?.settings?.uiTheme};
  for (const port of profileWatchers) {try{port.postMessage(message);} catch {profileWatchers.delete(port);} }
}
let snapshotTimer;
let snapshotRevision = 0;
chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local' || (!changes.jobAutofillData && !changes.yanyuSubmissionsV1)) return;
  notifyProfileEditors(changes.jobAutofillData);
  snapshotRevision++;
  clearTimeout(snapshotTimer);
  snapshotTimer = setTimeout(() => void queueDataMessage({ action: 'writeSnapshot', automatic: true }).catch(console.warn), 1800);
});

async function writeBackupSnapshot(automatic) {
  const revision = snapshotRevision;
  const previous = (await chrome.storage.local.get('easyofferBackupStatus')).easyofferBackupStatus || {};
  const handle = await backupDirectory.get();
  if (!handle && automatic) return { success: true };
  try {
    if (!handle || await handle.queryPermission({ mode: 'readwrite' }) !== 'granted') throw new Error('请重新选择备份目录并授权');
    const data = await storageManager.exportData();
    const filename = await backupDirectory.write(handle, data);
    await backupDirectory.trim(handle, await backupDirectory.retention(handle));
    await chrome.storage.local.set({ easyofferBackupStatus: { filename, directory: handle.name, completedAt: new Date().toISOString(), dirty: revision !== snapshotRevision } });
    return { success: true, filename };
  } catch (error) {
    await chrome.storage.local.set({ easyofferBackupStatus: { ...previous, dirty: true, error: error.message } });
    return { success: false, error: error.message };
  }
}

function queueDataMessage(request, sender) {
  dataMessageQueue = dataMessageQueue.catch(() => {}).then(() => storageReady).then(() => new Promise(resolve => {
    dispatchMessage(request, sender, resolve);
  }));
  return dataMessageQueue;
}

async function handleDataAfterEditorSave(request, sender) {
  const contexts = await chrome.runtime.getContexts({ contextTypes: ['TAB'] });
  const editors = contexts.filter(context => context.documentUrl?.split('#')[0] === chrome.runtime.getURL('options/options.html'));
  let result;
  try {
    for (const editor of editors) {
      const response = await chrome.runtime.sendMessage({ action: 'flushProfileEditor', documentId: editor.documentId, importing: request.action === 'importData' });
      if (!response?.success) throw new Error(response?.error || '资料编辑页保存未完成，请保存后重试');
    }
    result = await queueDataMessage(request, sender);
    return result;
  } finally {
    if (request.action === 'importData') {
      await Promise.allSettled(editors.map(editor => chrome.runtime.sendMessage({
        action: 'finishProfileImport', documentId: editor.documentId, success: !!result?.success
      })));
    }
  }
}

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (['flushProfileEditor', 'finishProfileImport'].includes(request.action)) return false;
  if (request.action === 'getEditorIdentity') { sendResponse({ documentId: sender.documentId }); return false; }
  if (['aiGenerate', 'cancelAiGenerate', 'parseResume'].includes(request.action)) return dispatchMessage(request, sender, sendResponse);
  const needsSavedEditor = ['exportData', 'importData', 'writeSnapshot'].includes(request.action) ||
    (request.action === 'addProfile' && !!request.sourceProfileId);
  const result = needsSavedEditor ? handleDataAfterEditorSave(request, sender) : queueDataMessage(request, sender);
  result.then(sendResponse).catch(error => sendResponse({ success: false, error: error.message }));
  return true;
});

const pendingAiRequests = new Map();
const aiRevision = {signature:null, id:null};
const aiSignature = s => JSON.stringify([...aiConnectionParts(s || {}), !!s?.aiEnabled, s?.aiSmartFill !== false]);
chrome.storage.onChanged.addListener((changes,area) => {
  const change = changes.jobAutofillData;
  if (area !== 'local' || !change) return;
  if (change.oldValue?.activeProfileId !== change.newValue?.activeProfileId ||
      aiSignature(change.oldValue?.settings) !== aiSignature(change.newValue?.settings)) {
    aiRevision.signature = null;
    for (const controller of pendingAiRequests.values()) controller.abort();
  }
});
function currentAiRevision(settings) {
  const signature = aiSignature(settings);
  if (aiRevision.signature !== signature) Object.assign(aiRevision, {signature, id:crypto.randomUUID()});
  return aiRevision.id;
}
async function checkAiIntent(request, optionsPage = false) {
  await storageReady;
  const data = await storageManager.loadAll(false);
  const settings = data.settings || {};
  const {purpose, profileId} = request;
  const allowed = optionsPage ? ['model_list','connection_test','resume_parse','hr_greeting'] : ['field_match','open_question','region_match'];
  if (!allowed.includes(purpose) || !settings.aiApiKey || !settings.aiEnabled && purpose !== 'model_list' ||
      ['field_match','region_match'].includes(purpose) && settings.aiSmartFill === false) throw new Error('当前设置未授权此项 AI 操作');
  if (AI_PROFILE_PURPOSES.has(purpose) && (!profileId || data.activeProfileId !== profileId || !data.profiles?.some(p => p.id === profileId)))
    throw new Error('当前简历已更换或删除，请重新开始');
  const hasExpectedSettings = optionsPage && Array.isArray(request.expectedSettings);
  if ((hasExpectedSettings && JSON.stringify(aiConnectionParts(settings, purpose)) !== JSON.stringify(request.expectedSettings)) ||
      (!hasExpectedSettings || request.aiRevision) && request.aiRevision !== currentAiRevision(settings))
    throw new Error('模型或凭证已更换，请重新开始');
  return settings;
}
function aiRequestKey(sender,id) {
  return typeof id === 'string' && id.length > 0 && id.length <= 96
    ? JSON.stringify([sender?.tab?.id ?? null,sender?.frameId ?? null,sender?.documentId ?? null,id]) : null;
}

function dispatchMessage(request, sender, sendResponse) {
  console.log('[易offer] 收到消息:', request.action);

  switch (request.action) {
    case 'saveAttachment':
    case 'getAttachment':
    case 'deleteAttachment':
    case 'getStorageInfo':
      handleAttachmentMessage(request).then(result => sendResponse({ success: true, ...result }))
        .catch(error => sendResponse({ success: false, error: error.message }));
      return true;

    case 'getActiveProfile':
      handleGetActiveProfile(sendResponse, request.forFilling === true || !!sender.tab);
      return true; // 异步响应

    case 'getAllProfiles':
      handleGetAllProfiles(sendResponse);
      return true;

    case 'addProfile':
      handleAddProfile(request.name, request.sourceProfileId, sendResponse);
      return true;

    case 'editResumeEntry':
      storageManager.editResumeEntry(request)
        .then(entries => sendResponse({ success: true, entries }))
        .catch(error => sendResponse({ success: false, error: error.message }));
      return true;

    case 'updateProfile':
      handleUpdateProfile(request.profileId, request.updates, sendResponse, request.changes);
      return true;

    case 'deleteProfile':
      handleDeleteProfile(request.profileId, sendResponse);
      return true;

    case 'setActiveProfile':
      handleSetActiveProfile(request.profileId, sendResponse);
      return true;

    case 'getUiTheme':
      storageManager.getSettings().then(s=>sendResponse({success:true,theme:s.uiTheme})).catch(()=>sendResponse({success:false}));
      return true;
    case 'getProfileNames':
      storageManager.loadAll(false).then(d=>sendResponse({success:true,activeProfileId:d.activeProfileId,
        profiles:d.profiles.map(p=>({id:p.id,name:p.name}))})).catch(()=>sendResponse({success:false}));
      return true;
    case 'getSettings':
      handleGetSettings(sendResponse, !!sender.tab && !String(sender.url||'').startsWith(chrome.runtime.getURL('')));
      return true;

    case 'updateSettings':
      handleUpdateSettings(request.settings, sendResponse);
      return true;

    case 'addEducation':
      handleAddEducation(request.profileId, sendResponse);
      return true;

    case 'deleteEducation':
      handleDeleteEducation(request.profileId, request.eduId, sendResponse);
      return true;

    case 'addWorkExperience':
      handleAddWorkExperience(request.profileId, sendResponse);
      return true;

    case 'deleteWorkExperience':
      handleDeleteWorkExperience(request.profileId, request.workId, sendResponse);
      return true;

    case 'addProject':
      handleAddProject(request.profileId, sendResponse);
      return true;

    case 'deleteProject':
      handleDeleteProject(request.profileId, request.projectId, sendResponse);
      return true;

    case 'exportData':
      handleExportData(sendResponse, request.options, request.transfer === true);
      return true;

    case 'previewBackup':
      readBackupMessage(request).then(data => storageManager.previewBackup(data)).then(preview => sendResponse({ success: true, preview }),
        error => sendResponse({ success: false, error: error.message }));
      return true;

    case 'writeSnapshot':
      writeBackupSnapshot(request.automatic).then(sendResponse, error => sendResponse({ success: false, error: error.message }));
      return true;

    case 'importData':
      handleImportData(request, sendResponse, request.options);
      return true;

    case 'parseResume':
      if (!String(sender?.url || '').startsWith(chrome.runtime.getURL('options/')) ||
          request.purpose !== 'resume_parse' || !/^data:[^,]+,/i.test(request.fileData || '')) {
        sendResponse({success:false,error:'请从当前简历编辑页发起解析'}); return true;
      }
      handleParseResume(request, sendResponse, aiRequestKey(sender,request.requestId));
      return true;

    case 'validateAiIntent':
      if (!String(sender?.url || '').startsWith(chrome.runtime.getURL('options/'))) {
        sendResponse({success:false,error:'请求来源不正确'}); return true;
      }
      checkAiIntent(request,true).then(settings => sendResponse({success:true, aiRevision:currentAiRevision(settings)}),
        e => sendResponse({success:false,error:e.message}));
      return true;

    case 'openOptions': {
      const section = ['date', 'controls', 'entries', 'ai'].includes(request.article)
        ? 'help-' + request.article : request.page === 'profile' ? 'profile-overview' : '';
      if (section) {
        chrome.tabs.create({ url: chrome.runtime.getURL(`options/options.html#${section}`) })
          .then(() => sendResponse({ success: true }), error => sendResponse({ success: false, error: error.message }));
        return true;
      }
      chrome.runtime.openOptionsPage();
      sendResponse({ success: true });
      return true;
    }

    case 'cancelAiGenerate':
      pendingAiRequests.get(aiRequestKey(sender,request.requestId))?.abort();
      sendResponse({success:true});
      return true;
    case 'aiGenerate':
      handleAiGenerate(request, sendResponse, aiRequestKey(sender,request.requestId));
      return true;

    default:
      sendResponse({ success: false, error: 'Unknown action' });
  }
}

// ============================================================================
// 消息处理函数
// ============================================================================

async function handleAiGenerate(request, sendResponse, requestKey) {
  const {prompt, systemPrompt, maxTokens} = request;
  if (!requestKey || pendingAiRequests.has(requestKey)) { sendResponse({success:false,error:'AI 请求标识无效或重复'}); return; }
  const controller = new AbortController();
  if (requestKey) pendingAiRequests.set(requestKey,controller);
  const timer = setTimeout(()=>controller.abort(),90000);
  try {
    const validate = async () => { await checkAiIntent(request); controller.signal.throwIfAborted(); };
    const settings = bindAiIntent(await checkAiIntent(request), request.purpose, request.profileId, validate);
    const messages = [];
    if (systemPrompt) {
      messages.push({ role: 'system', content: systemPrompt });
    }
    messages.push({ role: 'user', content: prompt });
    const parsedTokens = Number(maxTokens);
    const tokenLimit = Math.min(parsedTokens && parsedTokens >= 1000 ? parsedTokens : 2000, 4000);
    const reply = await resumeParser.chat(settings, messages, {
      temperature: 0.3,
      maxTokens: tokenLimit,
      signal: controller.signal,
      enableThinking: false
    });
    await validate();
    sendResponse({ success: true, text: reply });
  } catch (error) {
    sendResponse({
      success: false,
      error: controller.signal.aborted ? 'AI 请求已结束' : error.message || 'AI 生成失败'
    });
  } finally {
    clearTimeout(timer);
    if (requestKey) pendingAiRequests.delete(requestKey);
  }
}

async function handleGetActiveProfile(sendResponse, forFilling = false) {
  try {
    const profile = await storageManager.getActiveProfile();
    sendResponse({ success: true, profile: forFilling ? profileForFilling(profile) : profile });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleGetAllProfiles(sendResponse) {
  try {
    const data = await storageManager.loadAll(false);
    sendResponse({
      success: true,
      profiles: data.profiles,
      activeProfileId: data.activeProfileId
    });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleAddProfile(name, sourceProfileId, sendResponse) {
  try {
    const profileId = await storageManager.addProfile(name, sourceProfileId);
    sendResponse({ success: true, profileId });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleUpdateProfile(profileId, updates, sendResponse, changes) {
  try {
    const result = await storageManager.updateProfile(profileId, updates, changes);
    if (!result) throw new Error('该简历已被删除，修改未保存。请先复制需要保留的内容。');
    sendResponse({ success: true, ...(result.values ? { values:result.values } : {}) });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleDeleteProfile(profileId, sendResponse) {
  try {
    const result = await storageManager.deleteProfile(profileId);
    sendResponse({ success: result });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleSetActiveProfile(profileId, sendResponse) {
  try {
    if (!await storageManager.setActiveProfile(profileId)) throw new Error('该简历已被删除，请选择其他简历。');
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleGetSettings(sendResponse, flagsOnly=false) {
  try {
    const settings = await storageManager.getSettings();
    sendResponse({ success:true, settings:flagsOnly ? {aiEnabled:!!settings.aiEnabled,aiSmartFill:settings.aiSmartFill,
      aiConfigured:!!settings.aiApiKey,aiRevision:currentAiRevision(settings),uiTheme:settings.uiTheme} : settings });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleUpdateSettings(settings, sendResponse) {
  try {
    await storageManager.updateSettings(settings);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleAddEducation(profileId, sendResponse) {
  try {
    await storageManager.addEducation(profileId);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleDeleteEducation(profileId, eduId, sendResponse) {
  try {
    await storageManager.deleteEducation(profileId, eduId);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleAddWorkExperience(profileId, sendResponse) {
  try {
    await storageManager.addWorkExperience(profileId);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleDeleteWorkExperience(profileId, workId, sendResponse) {
  try {
    await storageManager.deleteWorkExperience(profileId, workId);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleAddProject(profileId, sendResponse) {
  try {
    await storageManager.addProject(profileId);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleDeleteProject(profileId, projectId, sendResponse) {
  try {
    await storageManager.deleteProject(profileId, projectId);
    sendResponse({ success: true });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

function readBackupMessage(request) {
  return request.transferToken ? backupDirectory.openTransfer(request.transferToken).then(async file => {
    const decoder = new TextDecoder('utf-8', { fatal: true });
    const chunks = [];
    for (let offset=0; offset<file.size; offset+=1048576) {
      chunks.push(decoder.decode(await file.slice(offset,offset+1048576).arrayBuffer(), { stream:true }));
    }
    chunks.push(decoder.decode());
    return chunks.join('');
  }) : Promise.resolve(request.data);
}

async function handleExportData(sendResponse, options, transfer) {
  try {
    const data = await storageManager.exportData(options);
    if (transfer) sendResponse({ success: true, transferToken: await backupDirectory.stage(new Blob([data], { type: 'application/json' })) });
    else sendResponse({ success: true, data });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

async function handleImportData(request, sendResponse, options) {
  try {
    const result = await storageManager.importData(await readBackupMessage(request), options);
    sendResponse({ success: true, ...result });
  } catch (e) {
    sendResponse({ success: false, error: e.message });
  }
}

// AI简历解析
async function handleParseResume(request, sendResponse, requestKey) {
  const {fileData,fileName} = request;
  if (!requestKey || pendingAiRequests.has(requestKey)) { sendResponse({success:false,error:'AI 请求标识无效或重复'}); return; }
  const parser = new ResumeParser(), controller = new AbortController();
  pendingAiRequests.set(requestKey, controller);
  controller.signal.addEventListener('abort', () => parser.cancelActiveParse(), {once:true});
  const timer = setTimeout(() => controller.abort(), 90000);
  try {
    console.log('[简历解析] 开始解析:', fileName);

    // 获取AI设置
    const validate = async () => { const settings = await checkAiIntent(request, true); controller.signal.throwIfAborted(); return settings; };
    const settings = bindAiIntent(await validate(), 'resume_parse', request.profileId, validate);

    if (!settings.aiEnabled || !settings.aiApiKey) {
      sendResponse({
        success: false,
        error: 'AI_NOT_CONFIGURED',
        message: '请先在设置中配置AI API Key'
      });
      return;
    }

    // 将base64转换为Blob
    const response = await fetch(fileData, {signal: controller.signal});
    const blob = await response.blob();
    const file = new File([blob], fileName, { type: blob.type });

    // 优先让模型读取原始文件；接口不支持时由解析器自动提取文字重试
    try {
      await validate();
      const result = await parser.parseFileWithAI(file, settings);
      await validate();
      console.log('[简历解析] AI解析成功，输入模式:', result.inputMode);

      sendResponse({
        success: true,
        data: result.data,
        inputMode: result.inputMode,
        extractionMode: result.extractionMode || ''
      });
    } catch (error) {
      console.error('[简历解析] AI解析失败:', error);
      sendResponse({
        success: false,
        error: 'AI_PARSE_FAILED',
        message: error.message || 'AI解析失败，请重试'
      });
    }
  } catch (e) {
    console.error('[简历解析] 未知错误:', e);
    sendResponse({
      success: false,
      error: 'UNKNOWN_ERROR',
      message: e.message || '解析失败'
    });
  } finally {
    clearTimeout(timer);
    pendingAiRequests.delete(requestKey);
  }
}

// ============================================================================
// 投递历史处理函数
// ============================================================================

// 监听扩展安装/更新
chrome.runtime.onInstalled.addListener((details) => {
  if (details.reason === 'install') {
    console.log('[易offer] 首次安装');
    // 打开欢迎页面（可选）
    // chrome.tabs.create({ url: 'welcome.html' });
  } else if (details.reason === 'update') {
    console.log('[易offer] 更新到版本:', chrome.runtime.getManifest().version);
  }
});

async function handleAttachmentMessage(request) {
  await storageReady;
  if (request.action === 'getStorageInfo') return { info: await storageManager.getStorageInfo() };
  if (request.action === 'getAttachment') return { file: await storageManager.getAttachment(request.profileId, request.id) };
  const attachments = request.action === 'saveAttachment'
    ? await storageManager.saveAttachment(request.profileId, request.kind, request.file, request.replaceId)
    : await storageManager.deleteAttachment(request.profileId, request.kind, request.id);
  return { attachments };
}
