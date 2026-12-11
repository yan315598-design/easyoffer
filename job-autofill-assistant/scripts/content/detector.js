// ============================================================================
// Capybara 网申助手 content script —— detector.js
// 字段识别（证据评分）：FIELD_PATTERNS / FIELD_ALIASES / SECTION_SHORT_ALIASES 规则层 + 证据与置信度输出
// 本目录各文件按 manifest content_scripts 顺序在同一隔离世界全局作用域中执行；
// 跨文件引用在运行时解析，模块内顶层 const/let 统一为 var 以支持扩展重注入。
// ============================================================================

'use strict';
function hintKey(s) {
  return String(s || '')
    .toLowerCase()
    .replace(/[*＊]/g, '')
    .replace(/必填项未填写|必填|选填/g, '')
    .replace(/[\s:：\-_/|（）()【】\[\]·]+/g, '')
    .trim();
}

var  FIELD_ALIASES = [
  ['fullName', ['真实姓名', '中文姓名', '本人姓名', '姓名', 'fullname', 'yourname']],
  ['phone', ['手机号码', '联系电话', '手机号', '电话号码', '移动电话', '手机', '电话', 'mobilephone', 'phonenumber', 'mobile', 'phone', 'tel']],
  ['email', ['电子邮箱', '联系邮箱', '常用邮箱', '邮箱地址', '邮件', '邮箱', 'email', 'e-mail', 'mail']],
  ['gender', ['性别', 'gender', 'sex']],
  ['birthDate', ['出生日期', '出生年月', '出生时间', '生日', 'birthday', 'birthdate', 'dateofbirth']],
  ['idCard', ['身份证号', '身份证', '证件号码', '证件号', 'idcard']],
  ['politicalStatus', ['政治面貌', '党派', '政治']],
  ['ethnicity', ['民族']],
  ['hometown', ['籍贯']],
  ['sourcePlace', ['生源地']],
  ['registeredAddress', ['户口所在地', '户籍所在地', '户口地', '户籍地', '户籍']],
  ['graduationDate', ['预计毕业时间', '毕业时间', '毕业年月', '毕业年份']],
  ['maritalStatus', ['婚姻状况', '婚姻情况', '婚否', 'maritalstatus']],
  ['currentCity', ['现居住城市', '现居住地', '目前所在地', '现所在地', '现居地', '现住地']],
  ['emergencyContact', ['紧急联系人姓名', '紧急联络人', '紧急联系人']],
  ['emergencyRelation', ['与本人关系', '紧急联系人关系', '联系人关系']],
  ['emergencyPhone', ['紧急联系人电话', '紧急联系人手机', '紧急联系电话']],
  ['expectedCity', ['期望工作地点', '意向工作地点', '期望城市', '意向城市', '期望工作地']],
  ['expectedPosition', ['期望职位', '期望岗位', '意向岗位', '求职岗位', '目标职位', '应聘职位', '求职意向']],
  ['expectedSalary', ['期望薪资', '期望月薪', '薪资要求', '期望年薪']],
  ['availableDate', ['最快到岗', '到岗时间', '可入职时间']],
  ['referralCode', ['内推码', '推荐码', '伯乐码', 'referralcode']],
  ['referrerName', ['内推人姓名', '内部推荐人姓名', 'referrername']],
  ['recruitSource', ['了解招聘信息的渠道', '招聘渠道', '信息来源', '获知渠道', '渠道来源']],
  ['yearsOfWork', ['工作经验', '工作年限', '工作年数']],
  ['willingToTravel', ['是否愿意出差', '是否接受出差', '出差意愿', '驻外意愿']],
  ['cet4', ['英语四级', '四级成绩', '四级', 'cet4']],
  ['cet6', ['英语六级', '六级成绩', '六级', 'cet6']],
  ['ielts', ['雅思成绩', '雅思', 'ielts']],
  ['toefl', ['托福成绩', '托福', 'toefl']],
  ['otherLanguages', ['其他外语', '第二外语', '小语种', '外语能力']],
  ['awards', ['获奖经历', '竞赛获奖', '荣誉奖项', '奖项', '荣誉']],
  ['certificates', ['资格证书', '职业证书', '证书名称', '所获证书']],
  ['certificateCode', ['证书编号', '资格证编号']],
  ['certificateIssuer', ['颁发机构', '发证机构']],
  ['certificateDate', ['取得日期', '获证日期', '发证日期']],
  ['certificateExpiryDate', ['有效期至', '证书有效期']],
  ['familyName', ['家庭成员姓名', '家属姓名', '亲属姓名', '成员姓名', '父亲姓名', '母亲姓名', '配偶姓名']],
  ['familyRelation', ['亲属关系', '家庭成员关系', '与家庭成员关系']],
  ['familyEmployer', ['家庭成员工作单位', '亲属工作单位', '家属工作单位']],
  ['familyPosition', ['家庭成员职务', '亲属职务', '家属职务']],
  ['familyPhone', ['家庭成员电话', '亲属联系电话', '家属电话', '亲属电话', '成员电话']],
  ['school', ['最高学历院校', '毕业学校', '毕业院校', '就读院校', '学校名称', '院校名称', 'school', 'university']],
  ['college', ['所属学院', '院系名称', '学院', '院系']],
  ['major', ['所学专业', '专业名称', '专业', 'major']],
  ['degree', ['最高学历', '学历层次', '学历']],
  ['academicDegree', ['学位', 'academicdegree']],
  ['secondMajor', ['第二专业', '辅修专业']],
  ['degreeType', ['培养方式', '学习形式', '学历类型']],
  ['schoolType', ['院校层次', '学校层次', '院校类别', '学校类型']],
  ['gpa', ['平均绩点', 'gpa', '绩点', '平均分']],
  ['rank', ['专业排名', '成绩排名', '班级排名', '排名']],
  ['courses', ['主修课程', '核心课程', '专业课程']],
  ['eduStartDate', ['入学时间', '入学年份', '入学年月', '就读开始']],
  ['eduEndDate', ['毕业时间', '预计毕业', '就读结束']],
  ['company', ['实习单位', '工作单位', '公司名称', '单位名称', '公司', '单位']],
  ['department', ['所属部门', '实习部门', '部门', '业务线']],
  ['position', ['担任职位', '实习岗位', '职位名称', '职务']],
  ['workCity', ['实习地点', '工作地点', '工作城市']],
  ['workStartDate', ['入职时间', '入职年月', '实习开始', '工作开始']],
  ['workEndDate', ['离职时间', '离职年月', '实习结束', '工作结束']],
  ['workDescription', ['实习职责', '工作职责', '工作内容', '工作描述', '主要工作', '岗位职责']],
  ['workAchievements', ['工作成果', '量化成果', '实习产出', '主要业绩', '核心贡献']],
  ['workType', ['工作性质', '实习类型', '雇佣类型']],
  ['projectName', ['项目名称', '项目名']],
  ['projectRole', ['项目中角色', '担任角色', '项目角色']],
  ['projectStartDate', ['项目开始', '项目起始']],
  ['projectEndDate', ['项目结束', '项目截止']],
  ['techStack', ['技术栈', '关键技术', '使用技术', '开发技术', '核心技术', '所用技术']],
  ['projectUrl', ['项目链接', '作品链接', '作品集链接', '在线地址', '演示地址']],
  ['projectResponsibilities', ['项目中职责', '项目职责', '个人职责', '主要职责', '负责内容', '个人分工']],
  ['projectAchievements', ['项目成果', '项目业绩', '主要成果', '项目产出']],
  ['projectDescription', ['项目描述', '项目背景', '项目简介', '项目介绍', '项目内容', '项目概述', '详细信息']],
  ['skills', ['专业技能', '技能特长', '个人技能', '技能']],
  ['introduction', ['自我介绍', '个人简介', '自我评价', '个人评价', '开放问答题', '开放题']],
  ['location', ['居住地址', '通信地址', '联系地址', '所在地', '地址']],
  ['city', ['城市']],
  ['github', ['github']],
  ['linkedin', ['linkedin', '领英']],
  ['resume', ['简历附件', '附件简历', 'resume', '简历']],
  ['paperName', ['论文名称', '文章名、书名', '学术论文', '论文题目']],
  ['paperPublisher', ['期刊/会议或出版社', '期刊名称', '发表期刊', '出版社', '发布渠道', '刊物、出版社', '发表刊物']],
  ['paperDate', ['论文发表时间', '论文发表日期', '发表时间', '发表日期']],
  ['paperAuthorOrder', ['作者顺序', '作者排名']],
  ['paperRole', ['担当角色', '担任角色']],
  ['paperAbstract', ['论文摘要', '内容摘要']],
  ['paperUrl', ['论文链接']],
  ['patentName', ['专利名称', '发明名称', '实用新型名称']],
  ['patentInventor', ['专利人', '发明人', '第一发明人']],
  ['patentDate', ['专利取得日期', '专利获得时间']],
  ['patentDescription', ['专利说明', '专利描述']],
  ['patentUrl', ['专利链接']]
];

var  SECTION_SHORT_ALIASES = {
  edu: [
    ['school', ['学校', '院校', '高校', '名称']],
    ['major', ['专业']],
    ['degree', ['学历', '层次']],
    ['academicDegree', ['学位']],
    ['secondMajor', ['第二专业', '辅修专业']],
    ['college', ['学院', '院系']],
    ['eduStartDate', ['开始时间', '开始日期', '起始时间', '入学']],
    ['eduEndDate', ['结束时间', '结束日期', '截止时间', '毕业']]
  ],
  work: [
    ['company', ['公司', '单位', '企业', '名称']],
    ['position', ['职位', '岗位', '职务']],
    ['workDescription', ['内容', '描述', '职责', '介绍']],
    ['workStartDate', ['开始时间', '开始日期', '起始时间']],
    ['workEndDate', ['结束时间', '结束日期', '截止时间']]
  ],
  project: [
    ['projectName', ['名称', '项目']],
    ['projectDescription', ['内容', '描述', '介绍', '简介', '概述', '详细信息']],
    ['projectResponsibilities', ['职责', '负责']],
    ['projectRole', ['角色', '担任', '职务']],
    ['projectStartDate', ['开始时间', '开始日期', '起始时间']],
    ['projectEndDate', ['结束时间', '结束日期', '截止时间']]
  ],
  family: [
    ['familyName', ['姓名', '名称']],
    ['familyRelation', ['关系', '与本人关系']],
    ['familyEmployer', ['工作单位', '单位']],
    ['familyPosition', ['职务', '职位']],
    ['familyPhone', ['联系电话', '电话', '手机']]
  ],
  certificate: [
    ['certificates', ['证书名称', '名称']],
    ['certificateCode', ['证书编号', '编号']],
    ['certificateIssuer', ['颁发机构', '发证机构', '机构']],
    ['certificateDate', ['取得日期', '发证日期', '日期']],
    ['certificateExpiryDate', ['有效期至', '有效期']]
  ],
  paper: [
    ['paperName', ['论文名称', '文章名', '书名', '名称']],
    ['paperPublisher', ['期刊', '出版社', '会议', '发表渠道', '刊物']],
    ['paperDate', ['发表时间', '发表日期', '出版时间', '日期', '时间']],
    ['paperAuthorOrder', ['作者顺序', '作者排名']],
    ['paperRole', ['担当角色', '担任角色', '角色']],
    ['paperAbstract', ['摘要', '内容摘要', '论文摘要']],
    ['paperUrl', ['链接', '论文链接', 'url']]
  ],
  patent: [
    ['patentName', ['专利名称', '名称']],
    ['patentInventor', ['专利人', '发明人', '第一发明人']],
    ['patentDate', ['取得日期', '获得时间', '日期', '时间']],
    ['patentDescription', ['说明', '专利说明', '描述']],
    ['patentUrl', ['链接', '专利链接', 'url']]
  ]
};

function scoreAliasHit(hint, key, words) {
  if (!hint || !key) return 0;
  if (hint === key) return 1000 + key.length;
  if (key.length <= 2 || (/^[a-z]+$/.test(key) && !words.has(key))) return 0;
  if (hint.startsWith(key) || hint.endsWith(key)) return 600 + key.length * 12;
  if (hint.includes(key)) return 300 + key.length * 12;
  return 0;
}

function rankFieldAliases(hint, table, raw) {
  // Keep original word boundaries: the letters “tel” also occur in “Candidate Location”.
  const tokens = String(raw || '').replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().match(/[a-z]+/g) || [];
  const words = new Set(tokens.flatMap((_, i) => [1,2,3,4].map(n => tokens.slice(i, i+n).join(''))));
  let normalized = normalizedAliasTables.get(table);
  if (!normalized) {
    normalized = table.map(([type, keys]) => [type, keys.map(hintKey)]);
    normalizedAliasTables.set(table, normalized);
  }
  return normalized.map(([type, keys]) => ({ type, score: Math.max(...keys.map(key => scoreAliasHit(hint, key, words))) }))
    .filter(hit => hit.score > 0).sort((a, b) => b.score - a.score);
}

var normalizedAliasTables = new WeakMap();

// ============================================================================
// 证据评分：输出 fieldType + confidence + evidence
// 先排除敏感字段，再使用分区和可见标签。标准语义优先于泛用的 name/id。
// 每层命中携带置信度；低置信（< FIELD_WRITE_MIN_CONFIDENCE）不写入。
// ============================================================================

var FIELD_EVIDENCE_CONFIDENCE = {
  mokaLabel: 0.95,    // Moka 站点 label 精确映射
  dateHint: 0.9,      // 起止/开始/结束时间 + section 上下文
  sectionAlias: 0.9,  // 分区短别名（section 上下文 + 别名表）
  extendedExact: 0.95,
  globalAlias: 0.95,  // 全局别名表（精确/前缀/包含分级计分）
  patternExact: 0.9,  // FIELD_PATTERNS 精确正则（label/placeholder/name/id 整段命中）
  patternFuzzy: 0.6, // FIELD_PATTERNS 泛化正则（仅 label 部分命中）
  autocomplete: 0.9,  // autocomplete 标准 token 精确命中
  inputType: 0.9
};
var FIELD_WRITE_MIN_CONFIDENCE = 0.7;

// autocomplete 标准 token → fieldType（HTML 规范词；只认整段 token 精确匹配，禁止模糊扩展）
var AUTOCOMPLETE_TOKEN_MAP = {
  name: 'fullName', 'full-name': 'fullName', 'given-name': 'firstName',
  'family-name': 'lastName', 'additional-name': 'middleName',
  email: 'email', tel: 'phone', 'tel-national': 'phone',
  bday: 'birthDate', sex: 'gender', gender: 'gender',
  organization: 'company', 'organization-title': 'position',
  'street-address': 'street', 'address-line1': 'street',
  'address-level1': 'state', 'address-level2': 'city',
  city: 'city', country: 'country', 'country-name': 'country',
  'postal-code': 'zipCode', url: 'website'
};

// 敏感 autocomplete token：密码/验证码/银行卡类永不识别（比旧版只查 type=password 更严）
var SENSITIVE_AUTOCOMPLETE_TOKENS = new Set([
  'current-password', 'new-password', 'one-time-code', 'otp', 'cc-number', 'cc-csc', 'cc-exp', 'cc-exp-month', 'cc-exp-year', 'sms-otp'
]);

function unsupportedQualifiedField(label) {
  const text = hintKey(label);
  return /(?:单位|公司|企业|学校|院校|雇主)(?:的|详细|联系|办公|通讯|通信|所在)*地址/.test(text) ||
    /(?:备用|备选|第二|学校|校园|单位|公司)(?:的|联系|电子)*(?:邮箱|邮件地址)/.test(text);
}

function educationGpaForInput(input, entry) {
  const source = String(entry?.gpa ?? '').trim();
  if (!source) return '';
  const label = getClosestLabelText(input) || '';
  const wrapper = input.closest?.('.ant-form-item,.el-form-item,.form-group,label') || input.parentElement;
  const description = String(input.getAttribute('aria-describedby') || '').split(/\s+/)
    .map(id => id && (input.getRootNode?.() || document).getElementById?.(id)?.textContent).join(' ');
  const nearby = wrapper?.querySelectorAll('input:not([type=hidden]),select,textarea').length === 1
    ? wrapper.textContent : '';
  const hint = [label, input.placeholder, description, nearby, input.getAttribute('data-unit')].join(' ').normalize('NFKC');
  const max = /(?:满分(?:为)?\s*[:：]?\s*|out of\s+|\/\s*)(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:分制|点制|分满分|point scale)/i.exec(hint);
  const targetScale = /百分制|百分(?:比|数)|百分满分|%|percentage/i.test(hint) ? 100 :
    Number(max?.[1] || max?.[2] || (input.type === 'number' && input.max) || 0);
  const parts = /^(\d+(?:\.\d+)?)\s*(?:\/\s*(\d+(?:\.\d+)?))?$/.exec(source);
  const scale = /^\s*(\d+(?:\.\d+)?)\s*(?:分(?:制)?)?\s*$/.exec(String(entry.gpaScale ?? ''));
  const inlineScale = Number(parts?.[2] || 0), savedScale = Number(scale?.[1] || 0);
  if (inlineScale && savedScale && inlineScale !== savedScale) return '';
  const sourceScale = inlineScale || savedScale;
  if (targetScale && targetScale !== sourceScale) return '';
  if (!targetScale && /平均分|平均成绩|average (?:grade|score|mark)/i.test(label) && !/绩点|gpa/i.test(hint) && sourceScale !== 100) return '';
  if (parts && sourceScale && +parts[1] > sourceScale) return '';
  return targetScale || input.type === 'number' ? parts?.[1] || '' : source;
}

function phoneNumberForInput(input, number) {
  const nationalOnly = String(input.getAttribute('autocomplete') || '').toLowerCase().split(/\s+/).includes('tel-national') ||
    /本地号码|国内号码|national number/i.test(getClosestLabelText(input));
  return nationalOnly && /^\s*(?:\+|00)/.test(String(number || '')) ? '' : number;
}

function highestEducationEntry(entries) {
  const ranks = [
    /高中|中专|中学|high school/i,
    /大专|专科|associate(?:'s)?(?: degree)?/i,
    /本科|学士|bachelor|undergraduate|^b\.?\s*(?:s(?:c)?|a|eng)\.?$/i,
    /硕士|master|^m\.?\s*(?:s(?:c)?|a|eng|b\.?a)\.?$/i,
    /博士|doctor(?:al|ate| of)|\bph\.?\s*d\.?\b/i
  ];
  const ranked = entries.map(entry => {
    const level = String(entry.degree || entry.academicDegree || '').normalize('NFKC').trim();
    const matches = ranks.map((pattern, rank) => pattern.test(level) ? rank : -1).filter(rank => rank >= 0);
    return matches.length === 1 ? matches[0] : -1;
  });
  if (ranked.includes(-1)) return null;
  const highest = Math.max(...ranked);
  const candidates = entries.filter((_, index) => ranked[index] === highest);
  return candidates.length === 1 ? candidates[0] : null;
}

function resumeDocumentType(info) {
  return info?.idCardType || (/^(?:\d{15}|\d{17}[\dXx])$/.test(String(info?.idCard || '').trim()) ? '身份证' : '');
}

function documentNumberTypeMatches(input, sourceType, typeInputs) {
  const label = getClosestLabelText(input) || '';
  const explicit = /护照|passport/i.test(label) ? '护照' : /身份证号|居民身份证|national id/i.test(label) ? '身份证' : '';
  const matches = value => !!sourceType && (fieldOptionEquals('证件类型', value, sourceType) ||
    [value, sourceType].every(type => /^(?:护照|passport)$/i.test(type)));
  if (explicit && !matches(explicit)) return false;
  const local = documentTypeCompanion(input);
  if (local) return matches(local.tagName === 'SELECT' ? (local.value && local.selectedOptions[0]?.text) : widgetSelectCurrentValue(local));
  const root = input.getRootNode?.() || input.ownerDocument || document;
  const candidates = typeInputs || [...(input.form || root).querySelectorAll('select,input,[role="combobox"]')].filter(type =>
    /^(证件类型|证件种类|document type|id type)$/i.test(getClosestLabelText(type)) ||
    ['idCardType','extended:basicInfo:idCardType'].includes(detectField(type)?.fieldType));
  const types = candidates.filter(type => type.isConnected !== false && (type.getRootNode?.() || type.ownerDocument || document) === root &&
    type.form === input.form && isElementTrulyVisible(type));
  if (!types.length) return true;
  let group = input.parentElement;
  while (group && !types.some(type => group.contains(type))) group = group.parentElement;
  const companions = group ? types.filter(type => group.contains(type)) : [];
  if (!companions.length) return false;
  const selected = companions.filter(type => type.type !== 'radio' || type.checked);
  if (selected.length !== 1) return false;
  const type = selected[0];
  const shown = type.tagName === 'SELECT' ? (type.value && type.selectedOptions[0]?.text) :
    type.type === 'radio' ? getClosestLabelText(type) : isSelectWidget(type) ? widgetSelectCurrentValue(type) : type.value;
  return matches(shown);
}

function documentTypeCompanion(input) {
  const row = input.closest('.tec-form-item,.ant-form-item,.el-form-item,.form-group,.form-item');
  if (!row) return null;
  const controls = [...row.querySelectorAll('select,[role="combobox"],.tec-select__input,.el-select input,.ant-select input')];
  const choices = controls.filter(el => !controls.some(other => other !== el && el.contains(other)));
  if (choices.length !== 1) return null;
  const numberInputs = [...row.querySelectorAll('input:not([type=hidden])')].filter(el =>
    el !== choices[0] && !el.closest('.el-select,.ant-select') && !choices[0].contains(el));
  return numberInputs.length === 1 && (input === choices[0] || input === numberInputs[0]) ? choices[0] : null;
}

// Constrained fields share the same source and validation in rule-based and model-assisted mappings.
function constrainedMapping(input, detection, section, entry) {
  const type = detection?.fieldType;
  if (!type) return null;
  if ((type === 'unknown' && detection.via === 'unresolved_owner') || /^highest(?:Degree|School|Major|Graduation)$/.test(type)) return { value: '' };
  if (type === 'age') return { key:'age', value:section === 'basicInfo' ? computeAgeFromBirthDate(entry.birthDate, new Date()) : '' };
  if (type === 'phone') return { key:'phone', value:section === 'basicInfo' ? phoneNumberForInput(input, entry.phone) : '' };
  if (type === 'gpa') return { key: 'gpa', value: section === 'education' ? educationGpaForInput(input, entry) : '' };
  if (type === 'idCard') {
    return { key: 'idCard', value: section === 'basicInfo' && documentNumberTypeMatches(input, resumeDocumentType(entry)) ? entry.idCard : '' };
  }
  if (['country','nationality','extended:basicInfo:nationality'].includes(type)) {
    const key = type === 'country' ? 'country' : 'nationality';
    return { key, value: section === 'basicInfo' ? entry[key] : '' };
  }
  if (/^extended:patents:(applicationDate|grantDate)$/.test(type)) {
    const key = type.split(':')[2];
    return { key, value: section === 'patents' ? entry[key] : '' };
  }
  return null;
}

// 采集识别证据（来源 + 片段 + 权重），命中时随结果返回供结果面板/日志展示
function collectFieldEvidence(element, features) {
  const evidence = [];
  const push = (source, snippet, weight) => {
    const text = snippet === undefined || snippet === null ? '' : String(snippet).trim();
    if (text) evidence.push({ source, snippet: text.slice(0, 60), weight });
  };
  push('label', features.label, 1.0);
  push('aria-label', element.getAttribute ? element.getAttribute('aria-label') : '', 0.95);
  push('aria-labelledby', element.getAttribute ? element.getAttribute('aria-labelledby') : '', 0.95);
  push('autocomplete', element.getAttribute ? element.getAttribute('autocomplete') : '', 0.9);
  push('FormItem/placeholder', features.placeholder, 0.8);
  push('name/id', `${features.name} ${features.id}`.trim(), 0.7);
  push('section', features.section, 0.8);
  return evidence;
}

/**
 * 证据评分字段识别。
 * @param {Element} element 表单控件
 * @returns {{fieldType: string, confidence: number, via: string, evidence: Array}|null}
 *   via 为命中的规则层；confidence < FIELD_WRITE_MIN_CONFIDENCE 时调用方不应写入
 */
function detectField(element) {
  if (!element) return null;
  const features = getElementFeatures(element);
  if (isIgnoredInput(element, features)) return null;
  if (/^(自我评价|求职目标|游戏经历|编程语言|ai工具使用经历|爱好特长|优势不足)$/.test(features.label)) return null;

  // autocomplete 敏感 token 硬排除（整段 token 精确比对）
  const autocompleteAttr = element.getAttribute ? (element.getAttribute('autocomplete') || '') : '';
  const acTokens = autocompleteAttr.toLowerCase().split(/\s+/).filter(Boolean);
  if (acTokens.some((token) => SENSITIVE_AUTOCOMPLETE_TOKENS.has(token))) return null;

  features.section = nearestSectionKind(element);
  const finish = (fieldType, via, confidence, candidates = []) => {
    if (!fieldType) return null;
    if ((element.type === 'email' && ['fullName', 'phone', 'familyName', 'familyPhone', 'emergencyContact', 'emergencyPhone'].includes(fieldType)) ||
        (element.type === 'tel' && ['email', 'fullName', 'familyName', 'emergencyContact'].includes(fieldType))) {
      return { fieldType: 'unknown', via: 'ambiguous_alias', confidence: 0, candidates: [fieldType],
        evidence: collectFieldEvidence(element, features) };
    }
    return {
      fieldType: fieldType,
      confidence: confidence ?? FIELD_EVIDENCE_CONFIDENCE[via] ?? 0.75, candidates,
      via: via,
      evidence: collectFieldEvidence(element, features)
    };
  };

  const qualifier = fieldOwnerHint(element, features);
  const referralLabel = String(features.label || features.placeholder || '').normalize('NFKC').trim();
  if (/^(?:证件号码?|身份证号(?:码)?)$/.test(referralLabel) && documentTypeCompanion(element) === element) {
    return finish('idCardType', 'sectionAlias');
  }
  const phonePart = [features.label, features.placeholder, features.name, features.id].filter(Boolean).join(' ');
  if (acTokens.some(token => ['tel-country-code','tel-area-code','tel-extension','tel-local','tel-local-prefix','tel-local-suffix'].includes(token)) ||
      /区号|分机|dial(?:l?ing)?[ _-]*code|(?:area|calling)[ _-]*code|(?:phone|tel)[ _-]*(?:ext(?:ension)?|prefix|suffix)|\bextension\b/i.test(phonePart) ||
      element.type === 'tel' && /country[ _-]*code/i.test(phonePart)) {
    return finish('unknown', 'unresolved_owner', 0);
  }
  if (/^(?:专利|patent)/i.test(referralLabel) || features.section === 'patent') {
    if (/申请(?:日|时间)|filing\s*date|application\s*date/i.test(referralLabel)) return finish('extended:patents:applicationDate', 'extendedExact');
    if (/授权(?:日|时间)|grant(?:ed)?\s*date/i.test(referralLabel)) return finish('extended:patents:grantDate', 'extendedExact');
  }
  if (/^(?:现居(?:住)?|居住|所在|当前居住)(?:国家|国)(?:[／/]?地区)?$|^country of residence$|^residence country$/i.test(referralLabel)) return finish('country', 'globalAlias');
  if (/^(?:护照号(?:码)?|passport\s*(?:number|no\.?))$/i.test(referralLabel)) return finish('idCard', 'globalAlias');
  if (unsupportedQualifiedField(referralLabel)) return finish('unknown', 'unresolved_owner', 0);
  const mentionsCode = /内推码|推荐码|伯乐码|referral\s*code/i.test(referralLabel);
  const mentionsPerson = /(?:内推人|推荐人|推荐员工|referrer)\s*(?:的?姓名|名字|name)?/i.test(referralLabel);
  if (mentionsCode && mentionsPerson && /或|\/|\bor\b/i.test(referralLabel)) return finish('unknown', 'ambiguous_alias', 0);
  if (!mentionsCode && /^(?:公司|企业|内部)?(?:内推人|推荐员工)(?:的?姓名|名字)?$|^(?:内部)?推荐人(?:的?姓名|名字)?$|^referrer(?:['’]s)?\s*(?:full\s*)?name$/i.test(referralLabel) &&
      !(/^(?:推荐人|推荐人姓名)$/.test(referralLabel) && ['work','project'].includes(features.section))) {
    return finish('referrerName', 'globalAlias');
  }
  if (!qualifier && isMokaForm() && element.closest('[class*="apply-field-"]')) {
    if (/^(年|月)$/.test(element.placeholder || '')) return null;
    const label = features.label;
    const block = element.closest('[data-nav-id]')?.getAttribute('data-nav-id');
    if (block === 'block-practiceInfo' && label === '工作职责') return finish('workDescription', 'mokaLabel');
    // Multi-part Moka phone controls also contain a dialing-code picker.
    if (label === '手机号码') {
      const box = element.closest('[class*="apply-field-"]');
      const ownNumber = /手机|手机号|电话号码/.test(element.placeholder || '') || element.type === 'tel';
      if ((element.placeholder || '').includes('区号') || element.tagName === 'SELECT' ||
          isWidgetSelectTrigger(element) || (!ownNumber && box.querySelectorAll('input:not([type=hidden]),select').length > 1)) return null;
    }
    const mapped = {
      姓名: 'fullName', 手机号码: 'phone',
      邮箱: 'email', 性别: 'gender', '出生日期 (年龄)': 'birthDate',
      最高学历: 'highestDegree', 籍贯: 'hometown', '当前所在城市（市）': 'currentCity',
      推荐码: 'referralCode', 学校名称: 'school', 专业名称: 'major', 学历: 'degree',
      公司名称: 'company', 职位名称: 'position', 项目名称: 'projectName',
      项目描述: 'projectDescription', 项目中职责: 'projectResponsibilities', 作品集链接: 'portfolioLinks'
    }[label];
    if (mapped) return finish(mapped, 'mokaLabel');
  }

  const labelHint = String(features.label || '');
  const hint = hintKey(/起止|开始结束/.test(labelHint) && features.placeholder && /开始|结束|start|end/i.test(features.placeholder)
    ? features.placeholder : (features.label || features.placeholder)).replace(/^请(?:输入|填写)(?:您的|你的)?/, '');
  const section = features.section;
  const rawLabel = String(features.label || '').trim();
  if (/^(?:(?:期望|预期|期待|意向|目前|当前)(?:月薪|年薪|待遇|工资|薪资|薪酬)|薪资(?:要求|期望)|(?:expected|desired|current)\s+(?:(?:monthly|annual|yearly)\s+)?salary)/i.test(rawLabel) &&
      !/币种|金额单位|结算周期|薪资周期/.test(rawLabel)) {
    return finish(/^(?:目前|当前|current)/i.test(rawLabel) ? 'currentSalary' : 'expectedSalary', 'globalAlias');
  }
  if (rawLabel === '加入党派时间' && element.closest('.form-item--phoenix')) {
    return finish(membershipDateKey(beisenPartyStatus(element.closest('.ux-standard-form'))), 'extendedExact');
  }
  const tableField = duoyiTableField(element);
  if (tableField) return finish(tableField.type, 'sectionAlias');
  const tecItem = element.closest('.tec-form-item');
  const tecSelect = element.matches('.tec-select__input');
  if (tecItem && tecSelect && /^(证件号|证件号码)$/.test(rawLabel) && tecItem.querySelector('.tec-input__inner')) {
    return finish('idCardType', 'sectionAlias');
  }
  if (tecItem && rawLabel === 'im联系方式' && tecItem.querySelector('.tec-select__input') && tecItem.querySelector('.tec-input__inner')) {
    if (tecSelect) return finish('imContactType', 'sectionAlias');
    if (element.matches('.tec-input__inner')) return finish('imContactAccount', 'sectionAlias');
  }
  if (tecItem && (rawLabel === '宣讲城市' || rawLabel === '工作地点' && section !== 'work' ||
      element.type === 'radio' && /^(微博|知乎|豆瓣|小红书|b站)地址$/.test(rawLabel))) return null;
  // Remove only interaction guidance, preserving meaningful qualifiers such as “最高学历（专业）”.
  const semanticLabel = rawLabel.replace(/[（(](?:选项延迟|搜索后选择|输入后搜索|可多选|单选|必填|选填)[^）)]*[）)]\s*$/i, '').trim();
  const recordField = {
    '最高学历': 'highestDegree', '最高学历学校': 'highestSchool', '最高学历院校': 'highestSchool',
    '最高学历专业': 'highestMajor', '最高学历毕业日期': 'highestGraduation', '最高学历毕业时间': 'highestGraduation',
    '技能证书': 'certificates', '证书名称': 'certificates', '竞赛名称': 'extended:awards:name',
    '荣誉名称': 'extended:awards:name', '竞赛获奖等级': 'extended:awards:grade', '竞赛获奖时间': 'extended:awards:date',
    '技能类别': 'skillName', '技能名称': 'skillName', '国家地区': 'country', '国家/地区': 'country', '国家／地区': 'country'
  }[semanticLabel];
  if (recordField) return finish(recordField, 'sectionAlias');
  if (/^(掌握程度|熟练程度)$/.test(rawLabel)) {
    if (section === 'skill') return finish('skillProficiency', 'sectionAlias');
    if (section !== 'language') return null;
  }

  // OfferLink 基础信息中的地址是独立语义，不能进入学校名称、家庭成员或通用地址规则。
  const directAddress = {
    '详细地址': 'street',
    '家庭地址': 'extended:basicInfo:homeAddress',
    '家庭现居地址': 'extended:basicInfo:homeAddress',
    '家庭所在地区': 'extended:basicInfo:homeProvince',
    '家庭所在城市': 'extended:basicInfo:homeCity',
    '家庭所在区县': 'extended:basicInfo:homeDistrict',
    '出生地': 'extended:basicInfo:birthPlace',
    '出生地点': 'extended:basicInfo:birthPlace',
    '童年时所在城市': 'extended:basicInfo:childhoodCity',
    '当前所在地': 'currentCity',
    '现居住地': 'currentCity',
    '学校所在地区': 'extended:education:schoolProvince',
    '学校所在城市': 'extended:education:schoolCity',
    '学校所在区县': 'extended:education:schoolDistrict'
  }[rawLabel];
  if (directAddress) return finish(directAddress, 'extendedExact');

  if (typeof isOfferLinkResumeForm === 'function' && isOfferLinkResumeForm() && !section) {
    const offerLinkField = {
      '工作经验': 'yearsOfWork',
      '了解招聘信息的渠道': 'recruitSource',
      '是否接受岗位调剂': 'extended:jobIntention:acceptAdjustment',
      '是否接受调剂': 'extended:jobIntention:acceptAdjustment',
      '期望城市（多选）': 'expectedCity'
    }[rawLabel];
    if (offerLinkField) return finish(offerLinkField, 'extendedExact');
  }

  // 在明确分区内，扩展字段的精确 label 优先于共享日期和本人字段别名。
  const extendedSection = {
    edu: 'education', work: 'workExperience', project: 'projects', family: 'familyMembers',
    certificate: 'certificates', paper: 'papers', patent: 'patents', campus: 'campusPositions', training: 'trainings',
    language: 'languageCertificates', award: 'awards', campusActivity: 'campusActivities'
  }[section];
  if (extendedSection && features.label && typeof EXTENDED_MAPPINGS !== 'undefined') {
    const key = EXTENDED_MAPPINGS[extendedSection]?.[hintKey(features.label) === '起止日期' || hintKey(features.label) === '起止时间'
      ? features.placeholder : rawLabel];
    if (key) return finish(`extended:${extendedSection}:${key}`, 'extendedExact');
  }
  // Person qualifiers take precedence over email/tel types, autocomplete and suffix aliases.
  if (qualifier) {
    const key = hintKey(qualifier);
    const phone = /电话|手机|联系方式|phone|mobile|tel/.test(key);
    const email = /邮箱|邮件|email/.test(key);
    const name = /姓名|名字|name/.test(key);
    if (/父亲|母亲|配偶|亲属|家属|家庭成员|familymember/.test(key)) {
      if (email) return finish('unknown', 'unresolved_owner', 0);
      if (phone) return finish('familyPhone', 'sectionAlias');
      if (name) return finish('familyName', 'sectionAlias');
      if (/工作单位|雇主|employer/.test(key)) return finish('familyEmployer', 'sectionAlias');
      if (/职务|职位|position/.test(key)) return finish('familyPosition', 'sectionAlias');
      if (/关系|relation/.test(key)) return finish('familyRelation', 'sectionAlias');
      if (/年龄|age/.test(key)) return finish('familyAge', 'sectionAlias');
    }
    if (/紧急|emergency/.test(key)) {
      if (email) return finish('unknown', 'unresolved_owner', 0);
      if (phone) return finish('emergencyPhone', 'sectionAlias');
      if (/关系|relation/.test(key)) return finish('emergencyRelation', 'sectionAlias');
      if (name || /^(紧急联系人|紧急联络人|emergencycontact)$/.test(hintKey(features.label || features.placeholder))) return finish('emergencyContact', 'sectionAlias');
    }
    if (/导师|指导老师|advisor|supervisor/.test(key) && (name || /^(导师|指导老师)$/.test(key)) && section === 'edu')
      return finish('extended:education:advisor', 'sectionAlias');
    if (/证明人|推荐人|referee|reference/.test(key) && ['work','project'].includes(section) && !email) {
      const target = phone ? 'referencePhone' : name ? 'referenceName' : '';
      if (target) return finish('extended:' + extendedSection + ':' + target, 'sectionAlias');
    }
    if (!/内推码|推荐码|referralcode/.test(key)) return finish('unknown', 'unresolved_owner', 0);
  }

  if (hint && /起止时间|起止日期|开始结束/.test(hint)) {
    if (section === 'campus' || section === 'campusActivity' || section === 'training') return null;
    if (section === 'work') return finish('workDateRange', 'dateHint');
    if (section === 'project') return finish('projectDateRange', 'dateHint');
    if (section === 'edu') return finish('eduDateRange', 'dateHint');
    return finish('unknown', 'ambiguous_date', 0, ['eduDateRange', 'workDateRange', 'projectDateRange']);
  }
  if (hint && /开始时间|开始日期|起始时间|起始日期/.test(hint)) {
    if (section === 'work') return finish('workStartDate', 'dateHint');
    if (section === 'project') return finish('projectStartDate', 'dateHint');
    if (section === 'edu') return finish('eduStartDate', 'dateHint');
    if (section === 'certificate') return finish('certificateDate', 'dateHint');
  }
  if (hint && /结束时间|结束日期|截止时间|截止日期/.test(hint)) {
    if (section === 'work') return finish('workEndDate', 'dateHint');
    if (section === 'project') return finish('projectEndDate', 'dateHint');
    if (section === 'edu') return finish('eduEndDate', 'dateHint');
    if (section === 'certificate') return finish('certificateExpiryDate', 'dateHint');
  }

  if (/^(开始|起始|结束|截止)(时间|日期)$/.test(hint))
    return finish('unknown', 'ambiguous_date', 0);

  const aliasDetection = (table, via) => {
    const ranked = rankFieldAliases(hint, table, features.label || features.placeholder);
    if (!ranked.length) return null;
    const top = ranked[0];
    if (ranked[1]?.score === top.score) return finish('unknown', 'ambiguous_alias', 0,
      ranked.filter(hit => hit.score === top.score).map(hit => hit.type));
    if (top.type === 'gpa' && section !== 'edu' && !/gpa|绩点|平均分/i.test(rawLabel)) return null;
    return finish(top.type, via, top.score >= 1000 ? undefined : top.score >= 600 ? 0.77 : 0.6, [top.type]);
  };
  const familyHint = /家庭成员|家属|亲属|直系|父亲姓名|母亲姓名|配偶姓名|家人姓名|familymember|relativename/.test(hint);
  if (hint) {
    const scoped = SECTION_SHORT_ALIASES[familyHint ? 'family' : section];
    if (scoped) {
      const hit = aliasDetection(scoped, 'sectionAlias');
      if (hit) return hit;
    }
    const global = aliasDetection(FIELD_ALIASES, 'globalAlias');
    if (global) {
      if (global.confidence < 0.9 && !global.via.startsWith('ambiguous') && typeof EXTENDED_MAPPINGS !== 'undefined') {
        const exact = Object.entries(EXTENDED_MAPPINGS).filter(([, map]) => Object.hasOwn(map, rawLabel))
          .map(([section, map]) => 'extended:' + section + ':' + map[rawLabel]);
        if (exact.length === 1) return finish(exact[0], 'extendedExact');
        if (exact.length > 1) return finish('unknown', 'ambiguous_alias', 0, exact);
      }
      return global;
    }
  }

  const patterns = Object.entries(FIELD_PATTERNS);
  const isGpaField = section === 'edu' || /gpa|绩点|平均分/i.test(rawLabel);
  const exactMatch = (...texts) => {
    for (const text of texts.filter(Boolean)) {
      for (const [fieldType, [exact]] of patterns) {
        if ((fieldType !== 'gpa' || isGpaField) && exact?.test(text)) return fieldType;
      }
    }
    return null;
  };
  const visibleMatch = exactMatch(features.label, features.placeholder);
  if (visibleMatch) return finish(visibleMatch, 'patternExact');

  // 扩展资料精确 label 在核心精确规则之后、模糊规则之前执行，既保持旧协议，又避免泛匹配误伤。
  if (features.label && typeof EXTENDED_MAPPINGS !== 'undefined') {
    const label = String(features.label).trim();
    const candidates = Object.entries(EXTENDED_MAPPINGS).filter(([, map]) => Object.hasOwn(map, label))
      .map(([section, map]) => 'extended:' + section + ':' + map[label]);
    if (candidates.length === 1) return finish(candidates[0], 'extendedExact');
    if (candidates.length > 1) return finish('unknown', 'ambiguous_alias', 0, candidates);
  }

  // 标准语义优先于复用的 name/id（例如联系方式使用 name="contact"）。
  for (const token of acTokens) {
    const mapped = AUTOCOMPLETE_TOKEN_MAP[token];
    if (mapped) return finish(mapped, 'autocomplete');
  }
  if (element.type === 'email') return finish('email', 'inputType');
  if (element.type === 'tel') return finish('phone', 'inputType');
  const identifierMatch = exactMatch(features.name, features.id);
  if (identifierMatch) return finish(identifierMatch, 'patternExact');

  for (const [fieldType, [, fuzzy]] of patterns) {
    if (fieldType === 'phone' && !/手机|电话|\b(?:phone|telephone|tel|mobile)\b/i.test(rawLabel)) continue;
    if ((fieldType !== 'gpa' || isGpaField) && features.label && fuzzy?.test(features.label)) return finish(fieldType, 'patternFuzzy');
  }
  return null;
}

// 兼容旧调用：仅返回 fieldType
function matchFieldType(element) {
  const detection = detectField(element);
  return detection?.confidence >= FIELD_WRITE_MIN_CONFIDENCE ? detection.fieldType : null;
}

function fieldOwnerHint(element, features) {
  const owner = /父亲|母亲|配偶|家属|亲属|家庭成员|familymember|导师|指导老师|推荐人|证明人|紧急联系人|紧急联络人|紧急联系|联络人|联系人|supervisor|advisor|referee|reference(?:contact|person|name|email|phone)|emergency.?contact/i;
  const label = [features.label, features.placeholder, features.name, features.id].filter(Boolean).join(' ');
  // A name/id can describe the owner even if the visible label is just “邮箱”.
  if (/亲属回避|是否有亲属|亲属.*(?:任职|在职|在本公司|在我司)|relatives?.*employ/i.test(features.label || '')) return '';
  if (owner.test(label)) return label.trim();
  const group = element.closest?.('fieldset,section,[role="group"],[data-title]');
  const title = group?.getAttribute('aria-label') || group?.getAttribute('data-title') ||
    group?.querySelector(':scope > legend,:scope > h2,:scope > h3,:scope > [role="heading"],:scope > .section-title')?.textContent;
  if (/家庭成员|亲属|家属/.test(title || '') && !/姓名|邮箱|手机|电话|职位|职务|关系|工作单位|年龄|email|phone|name/i.test(label)) return '';
  return owner.test(title || '') ? title + ' ' + label : '';
}

function classifySectionTitle(text) {
  const t = String(text || '').replace(/\s+/g, '').slice(0, 24);
  if (!t || t.length > 18) return '';
  const english = { education: 'edu', educationhistory: 'edu', workexperience: 'work', internships: 'work',
    employmenthistory: 'work', projects: 'project', awards: 'award', competitionawards: 'award', otherhonors: 'award',
    skills: 'skill', technicalskills: 'skill', certificates: 'certificate', languages: 'language',
    familymembers: 'family', publications: 'paper', patents: 'patent', training: 'training' }[t.toLowerCase()];
  if (english) return english;
  if (/家庭成员|家庭情况|家属信息|亲属信息|直系亲属|家庭信息/.test(t)) return 'family';
  if (/英语能力|外语能力|语言能力|语言证书|英语水平/.test(t)) return 'language';
  if (/获奖经历|奖惩情况|荣誉奖项|奖项荣誉|获奖情况|竞赛获奖|竞赛奖励|其他荣誉|奖学金证书/.test(t)) return 'award';
  if (/在校职务|干部任职|学生干部|社团职务|校园职务/.test(t)) return 'campus';
  if (/^(校园活动|校园活动经历|校内实践)$/.test(t)) return 'campusActivity';
  if (/培训经历|培训信息|培训课程|职业培训/.test(t)) return 'training';
  if (/资格证书|职业证书|证书信息|所获证书|技能证书/.test(t)) return 'certificate';
  if (/^(it技能|技能|技能特长|专业技能)$/i.test(t)) return 'skill';
  if (/教育经历|教育背景|教育信息|学习经历|学历信息/.test(t) || (/教育|学历|院校/.test(t) && !/最高学历/.test(t))) return 'edu';
  if (/项目经历|项目经验|项目信息/.test(t) || (/项目/.test(t) && !/项目名称|项目角色|项目描述|项目职责|项目成果/.test(t))) return 'project';
  if (/工作经历|实习经历|工作经验|任职经历|工作信息|实习信息/.test(t) || /^(实习|工作|任职)$/.test(t)) return 'work';
  if (/出生|生日/.test(t)) return 'birth';
  if (/论文|论著|发表论文|学术论文|论文著作/.test(t)) return 'paper';
  if (/专利|发明专利|实用新型|知识产权/.test(t)) return 'patent';
  return '';
}

function nearestSectionKind(el) {
  if (typeof isOfferLinkResumeForm === 'function' && isOfferLinkResumeForm()) {
    const section = el?.closest?.('.form-section[id]');
    if (section && Object.hasOwn(OFFERLINK_RESUME_SECTIONS, section.id)) {
      return OFFERLINK_RESUME_SECTIONS[section.id][1] || '';
    }
  }
  const explicit = el?.closest?.('[data-profile-section]')?.getAttribute('data-profile-section');
  const explicitKind = {
    education: 'edu', workExperience: 'work', projects: 'project', familyMembers: 'family',
    certificates: 'certificate', languageCertificates: 'language', awards: 'award', campusPositions: 'campus',
    trainings: 'training', campusActivities: 'campusActivity', papers: 'paper', patents: 'patent', skills: 'skill'
  }[explicit || ''];
  if (explicitKind) return explicitKind;

  let node = el;
  for (let i = 0; i < 8 && node; i++) {
    let prev = node.previousElementSibling;
    while (prev) {
      // 前面的 label/其他输入框只是字段线索，不是分区标题；继续向上寻找真正的模块标题。
      const isFormRow = prev.matches?.('input,textarea,select,label,button') || !!prev.querySelector?.('input,textarea,select,[role="combobox"]');
      const kind = isFormRow ? '' : classifySectionTitle(prev.textContent);
      if (kind) return kind;
      if (!isFormRow && prev.matches?.('h1,h2,h3,h4,h5,legend,[role="heading"],.section-title,.layout-title')) return '';
      prev = prev.previousElementSibling;
    }
    const selfKind = classifySectionTitle(node.getAttribute && node.getAttribute('data-title'));
    if (selfKind) return selfKind;
    if (node.matches?.('section,fieldset,form,[role="group"]')) break;
    node = node.parentElement;
  }

  // A heading in a separate form/card, even if visually above this control, is not evidence of ownership.
  return '';
}
