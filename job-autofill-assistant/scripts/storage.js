// ============================================================================
// 数据存储管理模块 - 优化版
// 基于参考项目的最佳实践，增加错误处理和性能优化
// ============================================================================

class StorageManager {
  constructor() {
    this.storageKey = 'jobAutofillData';
    this.saveDebounceTimer = null;
    this.saveDebounceDelay = 500; // 防抖延迟500ms
  }

  // 获取默认空资料模板
  getEmptyProfile() {
    const profile = {
      id: this.generateId(),
      name: '默认资料',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),

      // 基本信息
      basicInfo: {
        fullName: '',
        firstName: '',
        lastName: '',
        middleName: '',
        phone: '',
        phoneType: '', // Mobile, Home, Work
        email: '',
        gender: '',
        birthDate: '',
        idCard: '',

        // 背景与身份（国企/央企/体制内/大厂高频）
        politicalStatus: '', // 中共党员, 中共预备党员, 共青团员, 群众, 民主党派
        ethnicity: '',       // 民族 (如: 汉族)
        hometown: '',        // 籍贯 / 生源地 (如: 山东青岛)
        graduationDate: '',  // 毕业时间 (如: 2026-06)

        // 紧急联系人
        emergencyContact: '',
        emergencyPhone: '',
        emergencyRelation: '',

        // 地址信息
        address: '',      // 完整地址
        street: '',       // 街道
        city: '',         // 城市
        state: '',        // 省/州
        country: '',      // 国家
        zipCode: '',      // 邮编
        location: '',     // 简化地址

        // 社交链接
        linkedin: '',
        github: '',
        website: '',
        twitter: '',

        // 补充信息（国企/银行/大厂高频）
        maritalStatus: '',     // 婚姻状况 (未婚, 已婚, 离异)
        currentCity: '',       // 现居住城市 (如: 上海) — 与籍贯/户籍分离

        // 塔塔网申对齐扩展字段（键名与 profile-schema.js 保持一致；旧资料由 normalizeProfile 回填空串）
        englishName: '',               // 英文名
        wechat: '',                    // 微信号
        qq: '',                        // QQ号
        idCardType: '',                // 证件类型 (如: 身份证)
        bloodType: '',                 // 血型
        registeredAddressType: '',     // 户籍类型 (如: 居民户/农业户)
        religion: '',                  // 宗教信仰 (如: 无/佛教)
        honor: '',                     // 荣誉奖励
        specialSkills: '',             // 特长
        openToWork: '',                // 求职状态 (如: 求职中/在职)
        permanentResidencePermit: '',  // 居住证号
        jobSources: '',                // 招聘信息来源 (如: 官网/内推)
        foreignCitizenship: '',        // 是否取得外国国籍 (否)
        relativesEmployed: '',         // 亲属在目标单位任职 (否)
        yearsOfWork: '',               // 工作年限
        lastNamePinyin: '',            // 姓拼音
        firstNamePinyin: '',           // 名拼音
        namePinyinFull: ''             // 姓名全拼
      },

      // 求职意向与偏好
      jobIntention: {
        expectedCity: '',      // 期望城市 (如: 北京, 上海, 深圳)
        expectedPosition: '',  // 期望岗位 (如: 前端开发工程师)
        expectedSalary: '',    // 期望薪资
        availableDate: '',     // 到岗时间 (如: 随时到岗, 2026年7月)
        referralCode: '',      // 内推码。旧资料仍保留原始值。
        referrerName: '',
        recruitSource: '',     // 招聘渠道 (如: 校招官网, 内推, 牛客网, 同学推荐)
        willingToTravel: ''    // 是否愿意出差/驻外 (愿意, 不愿意, 视情况而定)
      },

      // 语言能力与成绩
      languageSkills: {
        cet4: '',              // 英语四级 (如: 580 或 通过)
        cet6: '',              // 英语六级 (如: 560 或 通过)
        ielts: '',             // 雅思成绩 (如: 7.5)
        toefl: '',             // 托福成绩 (如: 105)
        otherLanguages: ''     // 其他外语 (如: 日语N1)
      },

      // 家庭成员（华为/银行系/国企必填）
      familyMembers: [
        {
          id: this.generateId(),
          name: '',            // 成员姓名
          relation: '',        // 与本人关系 (父亲, 母亲, 配偶, 兄弟姐妹)
          employer: '',        // 工作单位
          position: '',        // 职务
          phone: ''            // 联系电话
        }
      ],

      // 荣誉与竞赛奖励
      awards: [
        {
          id: this.generateId(),
          name: '',            // 奖项名称 (如: 国家奖学金)
          level: '',           // 获奖级别 (国家级, 省部级, 校级, 院系级)
          date: ''             // 获奖时间 (如: 2024-11)
        }
      ],

      // 教育经历（可动态添加）
      education: [
        {
          id: this.generateId(),
          school: '',          // 学校全称
          college: '',         // 学院/院系 (如: 计算机学院)
          major: '',           // 专业全称
          degree: '',          // 学历 (大专/本科/硕士/博士)
          degreeType: '',      // 培养方式 (普通全日制统招, 非全日制, 留学生)
          schoolType: '',      // 院校层次 (985, 211, 双一流, 普通本科, 专科)
          startDate: '',       // 入学时间
          endDate: '',         // 毕业时间
          gpa: '',             // GPA成绩 (如: 3.8/4.0)
          rank: '',            // 专业排名 (如: 前5%, 1/120)
          courses: '',         // 主修核心课程
          description: ''
        }
      ],

      // 工作/实习经历
      workExperience: [
        {
          id: this.generateId(),
          company: '',         // 公司全称
          department: '',      // 所属部门 / 业务线
          position: '',        // 职位名称
          workType: '',        // 工作性质 (实习, 正式, 兼职)
          city: '',            // 工作城市
          startDate: '',       // 开始时间
          endDate: '',         // 结束时间 (或至今)
          description: '',     // 工作职责 (STAR原则)
          achievements: ''     // 核心量化成果 / 业务产出
        }
      ],

      // 项目经历
      projects: [
        {
          id: this.generateId(),
          name: '',            // 项目名称
          role: '',            // 担任角色
          projectType: '',     // 项目类型 (商业项目, 科研课题, 竞赛项目, 开源项目)
          techStack: '',       // 技术栈 / 关键工具 (如: React, Go, Redis)
          startDate: '',       // 开始时间
          endDate: '',         // 结束时间
          projectUrl: '',      // 项目链接 / Demo
          description: '',     // 项目描述 / 背景
          responsibilities: '',// 个人职责与难点攻关
          achievements: ''     // 项目成果 / 产出量化
        }
      ],

      // 可选经历模块：空数组不进入主导航，用户可按需添加
      campusPositions: [],
      campusActivities: [],
      trainings: [],
      languageCertificates: [],

      // 技能标签
      skills: [],

      // 证书（兼容旧版字符串数组）
      certificates: [
        {
          id: this.generateId(),
          name: '',            // 证书名称
          code: '',            // 证书编号
          issuer: '',          // 颁发机构
          date: '',            // 取得日期
          expiryDate: ''       // 有效期至
        }
      ],

      // 自我介绍模板
      introTemplates: {
        default: '',
        custom: []
      },

      // HR沟通打招呼自荐语（BOSS/智联速聊）
      hrGreeting: '',

      // 简历文件（base64或URL）
      resumeFile: null,
      resumeFileName: ''
    };
    return this.normalizeProfile(profile, profile);
  }

  // 生成唯一ID
  generateId() {
    return 'id_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
  }

  // 初始化存储（首次使用）
  async initialize() {
    try {
      // Promote the legacy nested list before normal writes drop it. The tracker uses
      // the same lock, so its newer canonical copy always wins, including an empty list.
      const migrate = async () => {
        const raw = await chrome.storage.local.get([this.storageKey, 'yanyuSubmissionsV1']);
        if (Array.isArray(raw[this.storageKey]?.submissions)) {
          await this.saveAll(raw[this.storageKey], Array.isArray(raw.yanyuSubmissionsV1) ? raw.yanyuSubmissionsV1 : raw[this.storageKey].submissions);
        }
      };
      try {
        if (globalThis.navigator?.locks) await navigator.locks.request('yanyu-submissions', migrate);
        else await migrate();
      } catch (error) {
        // Both keys are changed by one storage.set. Leave the legacy copy readable
        // for backup and allow the next initialize/save to retry the migration.
        console.warn('[存储] 投递记录迁移未完成，保留旧数据:', error.message);
      }
      const data = await this.loadAll(false);
      if (!data || !data.profiles || data.profiles.length === 0) {
        const defaultData = {
          version: '1.0.0', // 数据版本
          profiles: [this.getEmptyProfile()],
          activeProfileId: null,
          settings: {
            aiEnabled: false,
            aiProvider: 'deepseek',
            aiApiKey: '',
            aiApiUrl: '',
            aiModel: '',
            aiSmartFill: true,
            uiTheme: '',
            autoFillOnPageLoad: false,
            highlightFilledFields: true
          },
          createdAt: new Date().toISOString()
        };
        defaultData.activeProfileId = defaultData.profiles[0].id;
        await this.saveAll(defaultData);
        console.log('[存储] 初始化完成');
        return defaultData;
      }
      await this.migrateAttachments(data);
      console.log('[存储] 加载现有数据');
      return data;
    } catch (error) {
      console.error('[存储] 初始化失败:', error);
      throw error;
    }
  }

  // 加载所有数据 - 增强错误处理
  async loadAll(includeSubmissions = true) {
    return new Promise((resolve, reject) => {
      try {
        chrome.storage.local.get(includeSubmissions ? [this.storageKey, 'yanyuSubmissionsV1'] : this.storageKey, (result) => {
          if (chrome.runtime.lastError) {
            console.error('[存储] 加载失败:', chrome.runtime.lastError);
            reject(chrome.runtime.lastError);
            return;
          }

          const data = result[this.storageKey];
          if (data && Array.isArray(result.yanyuSubmissionsV1)) data.submissions = result.yanyuSubmissionsV1;

          // 数据校验
          if (data && this.validateData(data)) {
            const normalized = this.fixData(data);
            resolve(normalized);
          } else if (data) {
            console.warn('[存储] 数据格式异常，尝试修复');
            const fixed = this.fixData(data);
            resolve(fixed);
          } else {
            resolve(null);
          }
        });
      } catch (error) {
        console.error('[存储] 加载异常:', error);
        reject(error);
      }
    });
  }

  // 保存所有数据 - 增强错误处理和容量检测
  async saveAll(data, submissionRows) {
    if (Array.isArray(data.submissions) && !Array.isArray(submissionRows)) {
      const saveLegacy = async () => {
        const existing = await chrome.storage.local.get('yanyuSubmissionsV1');
        const { submissions, ...profilesOnly } = data;
        return this.saveAll(profilesOnly, Array.isArray(existing.yanyuSubmissionsV1) ? undefined : submissions);
      };
      return globalThis.navigator?.locks ? navigator.locks.request('yanyu-submissions', saveLegacy) : saveLegacy();
    }
    return new Promise((resolve, reject) => {
      try {
        // 添加更新时间戳
        data.updatedAt = new Date().toISOString();

        const { submissions: _legacy, ...profilesOnly } = data;
        chrome.storage.local.set({ [this.storageKey]: profilesOnly, ...(Array.isArray(submissionRows) ? { yanyuSubmissionsV1: submissionRows } : {}) }, () => {
          if (chrome.runtime.lastError) {
            console.error('[存储] 保存失败:', chrome.runtime.lastError);
            reject(chrome.runtime.lastError);
            return;
          }
          console.log('[存储] 保存成功');
          resolve();
        });
      } catch (error) {
        console.error('[存储] 保存异常:', error);
        reject(error);
      }
    });
  }

  // 防抖保存 - 避免频繁写入
  async saveAllDebounced(data) {
    this.latestDebouncedData = data;
    return new Promise((resolve, reject) => {
      this.pendingSaves = this.pendingSaves || [];
      this.pendingSaves.push({ resolve, reject });
      clearTimeout(this.saveDebounceTimer);
      this.saveDebounceTimer = setTimeout(async () => {
        const batch = this.pendingSaves;
        this.pendingSaves = [];
        const toSave = this.latestDebouncedData;
        try {
          const result = await this.saveAll(toSave);
          batch.forEach((p) => p.resolve(result));
        } catch (error) {
          batch.forEach((p) => p.reject(error));
        }
      }, this.saveDebounceDelay);
    });
  }

  // 数据验证
  validateData(data) {
    if (!data || typeof data !== 'object') return false;
    if (!Array.isArray(data.profiles)) return false;
    if (!data.settings || typeof data.settings !== 'object') return false;
    return true;
  }

  // 数据修复
  fixData(data) {
    if (!Array.isArray(data.profiles)) data.profiles = [];
    if (!data.settings || typeof data.settings !== 'object') data.settings = {};
    delete data.settings.ocrApiKey;
    // 旧数据没有 AI 智能补填开关，默认开启
    if (typeof data.settings.aiSmartFill !== 'boolean') data.settings.aiSmartFill = true;
    data.profiles = data.profiles.map(profile => this.normalizeProfile(profile));
    if (!data.activeProfileId && data.profiles.length > 0) {
      data.activeProfileId = data.profiles[0].id;
    }
    return data;
  }

  normalizeProfile(profile, template) {
    template = template || this.getEmptyProfile();
    for (const section of ['basicInfo', 'jobIntention', 'languageSkills', 'commonAnswers']) {
      profile[section] = { ...template[section], ...extendedDefaults(section), ...profile[section] };
    }
    profile.moduleConfig = resumeModuleConfig(profile);
    profile.basicInfo.homeAddress = familyResidence(profile.basicInfo).homeAddress;
    for (const key of ['gaokaoDate', 'gaokaoScore', 'gaokaoSubjects']) delete profile.basicInfo[key];
    profile.languageCertificates = profileLanguageEntries(profile);
    // 已迁移的成绩以卡片为准，删除卡片或修改成绩时不会重新导入旧值。
    for (const key of [...LEGACY_LANGUAGE_SCORES, 'otherLanguages']) delete profile.languageSkills[key];
    for (const section of profileListKeys) {
      profile[section] = (Array.isArray(profile[section]) ? profile[section] : []).map(item => ({
        ...template[section]?.[0], ...extendedDefaults(section), id: ['education', 'workExperience', 'projects'].includes(section) ? '' : this.generateId(),
        ...(typeof item === 'string' ? { name: item, code: '', issuer: '', date: '', expiryDate: '' } : item)
      }));
    }
    for (const section of ['education', 'workExperience', 'projects']) {
      const seen = new Set();
      const reserved = new Set(profile[section].map(item => String(item.id ?? '')).filter(Boolean));
      profile[section].forEach((item, index) => {
        item.id = String(item.id ?? '');
        if (!item.id || seen.has(item.id)) {
          let id = `legacy-${section}-${index + 1}`;
          while (reserved.has(id)) id += '-';
          item.id = id;
          reserved.add(id);
        }
        seen.add(item.id);
      });
    }
    const legacySkills = profile.skills;
    profile.skills = profileSkillEntries(profile);
    if (profile.skills.length) delete profile.basicInfo.specialSkillProficiency;
    profile.attachments = { resume: null, idPhoto: null, lifePhoto: null, works: [], ...profile.attachments };
    profile.introTemplates = { default: '', custom: [], ...profile.introTemplates };
    if (!profile.introTemplates.default && typeof legacySkills?.intro === 'string') profile.introTemplates.default = legacySkills.intro;
    if (!profile.skillAdvantage && typeof legacySkills?.advantage === 'string') profile.skillAdvantage = legacySkills.advantage;
    return profile;
  }

  // 获取当前激活的资料
  async getActiveProfile() {
    try {
      const data = await this.loadAll(false);
      if (!data || !data.activeProfileId) return null;
      const profile = data.profiles.find(p => p.id === data.activeProfileId);
      if (!profile) {
        console.warn('[存储] 未找到激活的资料，使用第一个');
        return data.profiles[0] || null;
      }
      return profile;
    } catch (error) {
      console.error('[存储] 获取激活资料失败:', error);
      return null;
    }
  }

  // 获取所有资料列表
  async getAllProfiles() {
    try {
      const data = await this.loadAll(false);
      return data?.profiles || [];
    } catch (error) {
      console.error('[存储] 获取资料列表失败:', error);
      return [];
    }
  }

  // 添加新资料
  async addProfile(name = '新资料', sourceProfileId) {
    const copiedAttachments = [];
    try {
      const data = await this.loadAll(false);
      const identity = this.getEmptyProfile();
      const source = sourceProfileId ? data.profiles.find(profile => profile.id === sourceProfileId) : null;
      if (sourceProfileId && !source) throw new Error('要复制的简历已不存在');
      const newProfile = source ? JSON.parse(JSON.stringify(source)) : identity;
      Object.assign(newProfile, {
        id: identity.id,
        name: typeof name === 'string' && name.trim() ? name.trim() : '新资料',
        createdAt: identity.createdAt,
        updatedAt: identity.updatedAt
      });
      if (source) {
        delete newProfile.lastUsedAt;
        newProfile.skills = newProfile.skills.map(item => ({ ...item, id: this.generateId() }));
        for (const section of profileListKeys) {
          newProfile[section] = newProfile[section].map(item => ({ ...item, id: this.generateId() }));
        }
        const refs = new Map();
        for (const ref of this.attachmentRefs(source)) {
          if (refs.has(ref.id)) continue;
          const file = await attachmentStore.get(ref.id);
          if (!file) throw new Error('原简历有附件无法读取');
          const copy = await this.writeAttachment(await attachmentStore.encode(file));
          copiedAttachments.push(copy.id);
          refs.set(ref.id, copy);
        }
        for (const kind of ['resume', 'idPhoto', 'lifePhoto']) {
          newProfile.attachments[kind] = refs.get(source.attachments[kind]?.id) || null;
        }
        newProfile.attachments.works = source.attachments.works.map(ref => refs.get(ref.id));
      }
      data.profiles.push(newProfile);
      data.activeProfileId = newProfile.id;
      await this.saveAll(data);
      console.log('[存储] 新增资料:', name);
      return newProfile.id;
    } catch (error) {
      await Promise.allSettled(copiedAttachments.map(id => attachmentStore.remove(id)));
      console.error('[存储] 添加资料失败:', error);
      throw error;
    }
  }

  async editResumeEntry({ profileId, section, operation, entryId, fields, previous, direction, neighborId }) {
    if (!['education', 'workExperience', 'projects'].includes(section) || !entryId) throw new Error('经历不存在');
    const data = await this.loadAll(false);
    const profile = data?.profiles.find(item => item.id === profileId);
    if (!profile) throw new Error('简历已移除');
    const entries = profile[section];
    const index = entries.findIndex(item => item.id === entryId);
    if (operation === 'add') {
      // The entry ID also makes a retry after a lost reply idempotent.
      if (index < 0) {
        if (profileDateRangeReversed(fields.startDate, fields.endDate)) throw new Error('结束时间不能早于开始时间');
        entries.push({ ...fields, id: entryId });
      }
    } else if (index < 0) {
      if (operation === 'delete') return entries;
      throw new Error('这条经历已移除，请重新打开简历');
    } else if (operation === 'edit') {
      const entry = entries[index];
      if (Object.keys(fields).some(key => (entry[key] ?? '') !== previous[key] && entry[key] !== fields[key])) {
        throw new Error('此字段已在其他页面修改，请保留需要的内容并重新打开简历');
      }
      const merged = { ...entry, ...fields, id: entryId };
      if (profileDateRangeReversed(merged.startDate, merged.endDate)) {
        throw new Error(`结束时间不能早于开始时间。当前已保存的区间为 ${entry.startDate} 至 ${entry.endDate}，请核对后保存。`);
      }
      entries[index] = merged;
    } else if (operation === 'delete') {
      entries.splice(index, 1);
    } else if (operation === 'move' && ['up', 'down'].includes(direction)) {
      const target = entries.findIndex(item => item.id === neighborId);
      if (target < 0) throw new Error('相邻经历已移除，请重新打开简历');
      if ((direction === 'up' && target < index) || (direction === 'down' && target > index)) {
        const [moved] = entries.splice(index, 1);
        const neighbor = entries.findIndex(item => item.id === neighborId);
        entries.splice(direction === 'up' ? neighbor : neighbor + 1, 0, moved);
      }
    } else {
      throw new Error('无效的经历操作');
    }
    profile.updatedAt = new Date().toISOString();
    await this.saveAll(data);
    return entries;
  }

  // 更新资料
  async updateProfile(profileId, updates, changes) {
    try {
      const data = await this.loadAll(false);
      const index = data.profiles.findIndex(p => p.id === profileId);
      if (index !== -1) {
        if (changes !== undefined) {
          if (!Array.isArray(changes)) throw new Error('简历修改格式不正确');
          if (!changes.length) return true;
          const profile = data.profiles[index];
          updates = {};
          for (const { path, value, before } of changes) {
            if (!Array.isArray(path) || !path.length || path.length > 5 ||
                path.some(key => typeof key !== 'string' || !key || ['__proto__','prototype','constructor'].includes(key)) ||
                ['id','createdAt','updatedAt','attachments','resumeFile','resumeFileName'].includes(path[0])) throw new Error('简历修改字段不正确');
            const old = path.reduce((obj, key) => obj?.[key], profile);
            if (JSON.stringify(old ?? null) !== JSON.stringify(before) && JSON.stringify(old) !== JSON.stringify(value)) {
              throw new Error('同一字段已在其他页面修改。当前输入仍在，请先复制要保留的内容，再重新打开简历。');
            }
            let parent = updates;
            let original = profile;
            for (const key of path.slice(0, -1)) {
              // Preserve unedited siblings, even for nested settings such as moduleConfig.enabled.
              if (!Object.hasOwn(parent, key) || parent[key] === original?.[key]) parent[key] = { ...original?.[key] };
              parent = parent[key];
              original = original?.[key];
            }
            parent[path.at(-1)] = value;
          }
        }
        updates.updatedAt = new Date().toISOString();
        const next = this.normalizeProfile(mergeProfile(data.profiles[index], updates));
        for (const section of ['education','workExperience','projects']) {
          if (!Object.hasOwn(updates, section)) continue;
          for (const row of next[section]) {
            if (!profileDateRangeReversed(row.startDate, row.endDate)) continue;
            const previous = data.profiles[index][section].find(item => item.id === row.id);
            if (previous?.startDate !== row.startDate || previous?.endDate !== row.endDate) throw new Error('结束时间不能早于开始时间');
          }
        }
        data.profiles[index] = next;
        await this.saveAll(data);
        console.log('[存储] 更新资料:', profileId);
        return changes ? { values: changes.map(({ path }) => path.reduce((parent,key) => parent?.[key], data.profiles[index]) ?? null) } : true;
      }
      console.warn('[存储] 未找到资料:', profileId);
      return false;
    } catch (error) {
      console.error('[存储] 更新资料失败:', error);
      throw error;
    }
  }

  // 删除资料
  async deleteProfile(profileId) {
    try {
      const data = await this.loadAll(false);
      if (data.profiles.length <= 1) {
        console.warn('[存储] 至少保留一份资料');
        return false;
      }
      const removed = data.profiles.find(p => p.id === profileId);
      if (!removed) return false;
      data.profiles = data.profiles.filter(p => p.id !== profileId);
      if (data.activeProfileId === profileId) {
        data.activeProfileId = data.profiles[0].id;
      }
      await this.saveAll(data);
      if (removed) await Promise.all(this.attachmentRefs(removed).map(ref => attachmentStore.remove(ref.id).catch(console.warn)));
      console.log('[存储] 删除资料:', profileId);
      return true;
    } catch (error) {
      console.error('[存储] 删除资料失败:', error);
      throw error;
    }
  }

  // 切换激活资料
  async setActiveProfile(profileId) {
    try {
      const data = await this.loadAll(false);
      if (data.profiles.find(p => p.id === profileId)) {
        data.activeProfileId = profileId;
        await this.saveAll(data);
        console.log('[存储] 切换资料:', profileId);
        return true;
      }
      console.warn('[存储] 资料不存在:', profileId);
      return false;
    } catch (error) {
      console.error('[存储] 切换资料失败:', error);
      throw error;
    }
  }

  // 获取设置
  async getSettings() {
    try {
      const data = await this.loadAll(false);
      return data?.settings || {};
    } catch (error) {
      console.error('[存储] 获取设置失败:', error);
      return {};
    }
  }

  // 更新设置
  async updateSettings(updates) {
    try {
      const data = await this.loadAll(false);
      const previous = data.settings;
      data.settings = { ...previous, ...updates };
      if (this.credentialEndpoint(previous) !== this.credentialEndpoint(data.settings) &&
          (!Object.hasOwn(updates, 'aiApiKey') || updates.aiApiKey === previous.aiApiKey)) data.settings.aiApiKey = '';
      await this.saveAll(data);
      console.log('[存储] 更新设置');
    } catch (error) {
      console.error('[存储] 更新设置失败:', error);
      throw error;
    }
  }

  // 添加教育经历
  async addEducation(profileId) {
    try {
      const data = await this.loadAll(false);
      const profile = data.profiles.find(p => p.id === profileId);
      if (profile) {
        profile.education.push({
          id: this.generateId(),
          school: '',
          college: '',
          major: '',
          degree: '',
          degreeType: '',
          schoolType: '',
          startDate: '',
          endDate: '',
          gpa: '',
          rank: '',
          courses: '',
          description: ''
        });
        await this.saveAll(data);
        return true;
      }
      return false;
    } catch (error) {
      console.error('[存储] 添加教育经历失败:', error);
      throw error;
    }
  }

  // 删除教育经历
  async deleteEducation(profileId, eduId) {
    try {
      const data = await this.loadAll(false);
      const profile = data.profiles.find(p => p.id === profileId);
      if (profile) {
        profile.education = profile.education.filter(e => e.id !== eduId);
        await this.saveAll(data);
        return true;
      }
      return false;
    } catch (error) {
      console.error('[存储] 删除教育经历失败:', error);
      throw error;
    }
  }

  // 添加工作经历
  async addWorkExperience(profileId) {
    try {
      const data = await this.loadAll(false);
      const profile = data.profiles.find(p => p.id === profileId);
      if (profile) {
        profile.workExperience.push({
          id: this.generateId(),
          company: '',
          department: '',
          position: '',
          workType: '',
          city: '',
          startDate: '',
          endDate: '',
          description: '',
          achievements: ''
        });
        await this.saveAll(data);
        return true;
      }
      return false;
    } catch (error) {
      console.error('[存储] 添加工作经历失败:', error);
      throw error;
    }
  }

  // 删除工作经历
  async deleteWorkExperience(profileId, workId) {
    try {
      const data = await this.loadAll(false);
      const profile = data.profiles.find(p => p.id === profileId);
      if (profile) {
        profile.workExperience = profile.workExperience.filter(w => w.id !== workId);
        await this.saveAll(data);
        return true;
      }
      return false;
    } catch (error) {
      console.error('[存储] 删除工作经历失败:', error);
      throw error;
    }
  }

  // 添加项目经历
  async addProject(profileId) {
    try {
      const data = await this.loadAll(false);
      const profile = data.profiles.find(p => p.id === profileId);
      if (profile) {
        profile.projects.push({
          id: this.generateId(),
          name: '',
          role: '',
          projectType: '',
          techStack: '',
          startDate: '',
          endDate: '',
          projectUrl: '',
          description: '',
          responsibilities: '',
          achievements: ''
        });
        await this.saveAll(data);
        return true;
      }
      return false;
    } catch (error) {
      console.error('[存储] 添加项目经历失败:', error);
      throw error;
    }
  }

  // 删除项目经历
  async deleteProject(profileId, projectId) {
    try {
      const data = await this.loadAll(false);
      const profile = data.profiles.find(p => p.id === profileId);
      if (profile) {
        profile.projects = profile.projects.filter(p => p.id !== projectId);
        await this.saveAll(data);
        return true;
      }
      return false;
    } catch (error) {
      console.error('[存储] 删除项目经历失败:', error);
      throw error;
    }
  }

  // ============================================================================
  // 投递历史记录管理
  // ============================================================================

  // Applications use a separate key so profile saves cannot overwrite tracker changes.
  async getSubmissions() {
    const canonical = (await chrome.storage.local.get('yanyuSubmissionsV1')).yanyuSubmissionsV1;
    if (Array.isArray(canonical)) return canonical;
    return (await this.loadAll(false))?.submissions || [];
  }

  async mutateSubmissions(mutator) {
    const run = async () => {
      const rows = await this.getSubmissions();
      const result = mutator(rows);
      await new Promise((resolve, reject) => chrome.storage.local.set({ yanyuSubmissionsV1: rows }, () => chrome.runtime.lastError ? reject(chrome.runtime.lastError) : resolve()));
      return result;
    };
    return globalThis.navigator?.locks ? navigator.locks.request('yanyu-submissions', run) : run();
  }

  async addSubmission(values) {
    return this.mutateSubmissions(rows => {
      const record = { ...values, id: this.generateId(), createdAt: new Date().toISOString(), updatedAt: new Date().toISOString() };
      rows.unshift(record);
      return record;
    });
  }

  async updateSubmission(id, updates) {
    return this.mutateSubmissions(rows => {
      const index = rows.findIndex(row => row.id === id);
      if (index < 0) return false;
      rows[index] = { ...rows[index], ...updates, id, updatedAt: new Date().toISOString() };
      return true;
    });
  }

  async deleteSubmission(id) {
    return this.mutateSubmissions(rows => {
      const index = rows.findIndex(row => row.id === id);
      if (index < 0) return false;
      rows.splice(index, 1);
      return true;
    });
  }

  attachmentRefs(profile) {
    const a = profile.attachments || {};
    return [a.resume, a.idPhoto, a.lifePhoto, ...(a.works || [])].filter(Boolean);
  }

  async writeAttachment(file) {
    const blob = attachmentStore.decode(file);
    const record = { id: this.generateId(), name: file.name, blob };
    await attachmentStore.put(record);
    const check = await attachmentStore.get(record.id);
    if (!await attachmentStore.matches(blob, check?.blob)) {
      await attachmentStore.remove(record.id);
      throw new Error('附件写入核对失败');
    }
    return { id: record.id, name: file.name, size: blob.size, type: blob.type };
  }

  async migrateAttachments(data) {
    for (const profile of data.profiles) {
      if (!profile.resumeFile?.startsWith('data:')) continue;
      try {
        const ref = await this.writeAttachment({ name: profile.resumeFileName || 'resume.pdf', dataUrl: profile.resumeFile });
        const previous = { ...profile, attachments: { ...profile.attachments } };
        profile.attachments.resume = ref;
        profile.resumeFile = null;
        profile.resumeFileName = '';
        try { await this.saveAll(data); }
        catch (error) { Object.assign(profile, previous); await attachmentStore.remove(ref.id); throw error; }
      } catch (error) { console.warn('[附件] 迁移未完成，保留旧附件:', error.message); }
    }
  }

  async saveAttachment(profileId, kind, file, replaceId) {
    if (!['resume', 'idPhoto', 'lifePhoto', 'works'].includes(kind)) throw new Error('未知附件用途');
    const data = await this.loadAll(false);
    const profile = data.profiles.find(p => p.id === profileId);
    if (!profile) throw new Error('资料不存在');
    const old = kind === 'works' ? profile.attachments.works.find(f => f.id === replaceId) : profile.attachments[kind];
    if (kind === 'works' ? replaceId && !old : replaceId !== undefined && (old?.id ?? null) !== replaceId) throw new Error('附件已在其他页面修改，请查看当前附件后重试');
    if (/Photo$/.test(kind) && !attachmentStore.decode(file).type.startsWith('image/')) throw new Error('照片附件必须是图片');
    const ref = await this.writeAttachment(file);
    if (kind === 'works') profile.attachments.works = [...profile.attachments.works.filter(f => f.id !== replaceId), ref];
    else profile.attachments[kind] = ref;
    if (kind === 'resume') { profile.resumeFile = null; profile.resumeFileName = ''; }
    try { await this.saveAll(data); }
    catch (error) { await attachmentStore.remove(ref.id); throw error; }
    if (old) await attachmentStore.remove(old.id).catch(console.warn);
    return profile.attachments;
  }

  async getAttachment(profileId, id) {
    const data = await this.loadAll(false);
    const profile = data.profiles.find(p => p.id === profileId);
    if (!profile || !this.attachmentRefs(profile).some(f => f.id === id)) throw new Error('附件引用不存在');
    const file = await attachmentStore.get(id);
    if (!file) throw new Error('附件内容不存在');
    return attachmentStore.encode(file);
  }

  async deleteAttachment(profileId, kind, id) {
    if (!['resume', 'idPhoto', 'lifePhoto', 'works'].includes(kind)) throw new Error('未知附件用途');
    const data = await this.loadAll(false);
    const profile = data.profiles.find(p => p.id === profileId);
    if (!profile) throw new Error('资料不存在');
    const old = kind === 'works' ? profile.attachments.works.find(f => f.id === id) : profile.attachments[kind];
    if (!old || old.id !== id) throw new Error('附件已在其他页面修改，请查看当前附件后重试');
    if (kind === 'works') profile.attachments.works = profile.attachments.works.filter(f => f.id !== id);
    else profile.attachments[kind] = null;
    if (kind === 'resume') { profile.resumeFile = null; profile.resumeFileName = ''; }
    await this.saveAll(data);
    if (old) await attachmentStore.remove(old.id).catch(console.warn);
    return profile.attachments;
  }

  async exportData(options = {}) {
    try {
      const data = await this.loadAll();
      const ids = Array.isArray(options.profileIds) ? new Set(options.profileIds) : null;
      const profiles = data.profiles.filter(profile => !ids || ids.has(profile.id)).map(profile => ({ ...profile }));
      if (!profiles.length || (ids && profiles.length !== ids.size)) throw new Error('请重新选择要导出的简历');

      const attachmentContents = {};
      for (const profile of profiles) {
        if (options.includeAttachments === false) {
          delete profile.attachments;
          delete profile.resumeFile;
          delete profile.resumeFileName;
          continue;
        }
        for (const ref of this.attachmentRefs(profile)) {
          if (Object.hasOwn(attachmentContents, ref.id)) continue;
          const file = await attachmentStore.get(ref.id);
          const encoded = file && await attachmentStore.encode(file);
          if (!encoded || encoded.name !== ref.name || encoded.size !== ref.size || encoded.type !== ref.type) {
            throw new Error(`「${profile.name}」的附件无法核对：${ref.name}`);
          }
          attachmentContents[ref.id] = { ...encoded, sha256: await attachmentStore.checksum(file.blob) };
        }
      }
      const settings = options.includeSettings === false ? {} : { ...data.settings };
      if (options.includeApiKey !== true) delete settings.aiApiKey;

      const exportData = {
        version: '2.0.0',
        createdAt: data.createdAt,
        profiles,
        activeProfileId: profiles.some(profile => profile.id === data.activeProfileId) ? data.activeProfileId : profiles[0].id,
        settings,
        submissions: options.includeSubmissions === false ? [] : data.submissions || [],
        attachmentContents
      };

      return JSON.stringify(exportData, null, 2);
    } catch (error) {
      console.error('[存储] 导出数据失败:', error);
      throw error;
    }
  }

  async parseBackup(jsonString) {
      const importedData = JSON.parse(jsonString);
      if (importedData && Array.isArray(importedData.profiles) && !Object.hasOwn(importedData, 'settings')) importedData.settings = {};
      if (!this.validateData(importedData)) {
        throw new Error('数据格式不正确');
      }
      if (!importedData.profiles.length || importedData.profiles.some(p => !p || typeof p !== 'object' || typeof p.id !== 'string' || !p.id.trim()) ||
          new Set(importedData.profiles.map(p => p.id)).size !== importedData.profiles.length ||
          (importedData.activeProfileId && !importedData.profiles.some(p => p.id === importedData.activeProfileId))) throw new Error('资料 ID 不正确');
      if (importedData.version && !['1.0.0', '2.0.0'].includes(importedData.version)) throw new Error('不支持此备份版本');

      for (const profile of importedData.profiles) {
        for (const key of profileListKeys) if (profile[key] != null && (!Array.isArray(profile[key]) || profile[key].some(item => !item || (typeof item !== 'object' && !(key === 'certificates' && typeof item === 'string'))))) throw new Error(`资料列表格式不正确：${key}`);
        for (const key of ['basicInfo', 'jobIntention', 'languageSkills', 'commonAnswers', 'attachments']) if (profile[key] != null && (typeof profile[key] !== 'object' || Array.isArray(profile[key]))) throw new Error(`资料格式不正确：${key}`);
        if (profile.attachments?.works && !Array.isArray(profile.attachments.works)) throw new Error('作品附件格式不正确');
        for (const ref of this.attachmentRefs(profile)) {
          const file = importedData.attachmentContents?.[ref.id];
          if (!file || ref.name !== file.name || ref.size !== file.size || ref.type !== file.type) throw new Error('附件引用核对失败');
          const blob = attachmentStore.decode(file);
          if (blob.type !== file.type) throw new Error('附件类型核对失败');
          if (Object.hasOwn(file,'sha256') && (typeof file.sha256 !== 'string' || await attachmentStore.checksum(blob) !== file.sha256)) throw new Error('附件内容校验失败，请重新选择备份');
        }
        if (profile.resumeFile?.startsWith('data:')) attachmentStore.decode({ name: profile.resumeFileName || 'resume.pdf', dataUrl: profile.resumeFile });
      }
      return importedData;
  }

  async previewBackup(jsonString) {
    const backup = await this.parseBackup(jsonString);
    const current = await this.loadAll();
    const ids = new Set(current.profiles.map(profile => profile.id));
    const existingRows = new Set((current.submissions || []).map(row => row.id));
    return {
      profiles: backup.profiles.map(profile => ({ id: profile.id, name: profile.name || '未命名简历', conflict: ids.has(profile.id) })),
      attachments: backup.profiles.reduce((count, profile) => count + this.attachmentRefs(profile).length + Number(!!profile.resumeFile), 0),
      newSubmissions: new Set((Array.isArray(backup.submissions) ? backup.submissions : [])
        .filter(row => typeof row?.id === 'string' && row.id && !existingRows.has(row.id)).map(row => row.id)).size,
      existingSubmissions: new Set((Array.isArray(backup.submissions) ? backup.submissions : [])
        .filter(row => existingRows.has(row?.id)).map(row => row.id)).size,
      hasSettings: Object.keys(backup.settings).some(key => key !== 'aiApiKey'),
      hasApiKey: typeof backup.settings.aiApiKey === 'string' && !!backup.settings.aiApiKey
    };
  }

  async importData(jsonString, options = {}) {
    try {
      const importedData = await this.parseBackup(jsonString);
      const existingData = await this.loadAll();
      const updateIds = new Set(Array.isArray(options.updateIds) ? options.updateIds : []);
      const existing = new Map(existingData.profiles.map(profile => [profile.id, profile]));
      const selected = importedData.profiles.filter(profile => !existing.has(profile.id) || updateIds.has(profile.id));
      const replaced = selected.filter(profile => existing.has(profile.id)).flatMap(profile => this.attachmentRefs(existing.get(profile.id)));

      const created = [];
      try {
        for (const profile of selected) {
          if (!Object.hasOwn(profile, 'attachments') && !Object.hasOwn(profile, 'resumeFile') && existing.has(profile.id)) {
            const previous = existing.get(profile.id);
            profile.attachments = previous.attachments;
            if (previous.resumeFile) {
              profile.resumeFile = previous.resumeFile;
              profile.resumeFileName = previous.resumeFileName;
            }
            continue;
          }
          for (const ref of this.attachmentRefs(profile)) {
            const replacement = await this.writeAttachment(importedData.attachmentContents[ref.id]);
            created.push(replacement.id);
            Object.assign(ref, replacement);
          }
          if (profile.resumeFile?.startsWith('data:')) {
            if (!profile.attachments?.resume) {
              const ref = await this.writeAttachment({ name: profile.resumeFileName || 'resume.pdf', dataUrl: profile.resumeFile });
              created.push(ref.id);
              profile.attachments = { ...profile.attachments, resume: ref };
            }
            profile.resumeFile = null;
            profile.resumeFileName = '';
          }
        }
        const merged = new Map(existing);
        for (const profile of selected) merged.set(profile.id, existing.has(profile.id) ? mergeProfile(existing.get(profile.id), profile) : profile);
        existingData.profiles = [...merged.values()];
        if (selected.length) existingData.activeProfileId = selected.find(profile => profile.id === importedData.activeProfileId)?.id || selected[0].id;
        const previousEndpoint = this.credentialEndpoint(existingData.settings);
        if (options.restoreSettings === true) {
          for (const [key, value] of Object.entries(importedData.settings)) {
            if (key !== 'aiApiKey' && Object.hasOwn(existingData.settings, key)) existingData.settings[key] = value;
          }
        }
        const destination = this.credentialEndpoint(existingData.settings);
        if (previousEndpoint !== destination) existingData.settings.aiApiKey = '';
        if (options.restoreApiKey === true && typeof importedData.settings.aiApiKey === 'string' && importedData.settings.aiApiKey) {
          if (!importedData.settings.aiProvider || this.credentialEndpoint(importedData.settings) !== destination) {
            throw new Error('备份密钥与当前服务商或 API 地址不匹配，请同时恢复相应设置。');
          }
          existingData.settings.aiApiKey = importedData.settings.aiApiKey;
        }

        // Restore profile and tracker changes in one storage write; keep existing IDs.
        const restore = async () => {
          const rows = await this.getSubmissions();
          const ids = new Set(rows.map(row => row.id));
          for (const row of Array.isArray(importedData.submissions) ? importedData.submissions : []) {
            if (row && typeof row.id === 'string' && row.id && !ids.has(row.id)) { rows.push(row); ids.add(row.id); }
          }
          await this.saveAll(this.fixData(existingData), rows);
        };
        if (globalThis.navigator?.locks) await navigator.locks.request('yanyu-submissions', restore);
        else await restore();
      } catch (error) {
        await Promise.all(created.map(id => attachmentStore.remove(id)));
        throw error;
      }
      const referenced = new Set(existingData.profiles.flatMap(profile => this.attachmentRefs(profile).map(ref => ref.id)));
      await Promise.allSettled(replaced.filter(ref => !referenced.has(ref.id)).map(ref => attachmentStore.remove(ref.id)));
      console.log('[存储] 导入数据成功');
      return { added: selected.filter(profile => !existing.has(profile.id)).length, updated: selected.filter(profile => existing.has(profile.id)).length,
        skipped: importedData.profiles.length - selected.length };
    } catch (error) {
      console.error('[存储] 导入数据失败:', error);
      throw error;
    }
  }

  // 清空所有数据（危险操作）
  credentialEndpoint(settings) {
    const provider = settings.aiProvider || 'deepseek';
    const url = typeof resumeParser !== 'undefined' ? resumeParser.getProvider(settings).url : settings.aiApiUrl || '';
    let endpoint = String(url).trim();
    try { const parsed = new URL(endpoint); parsed.hash = ''; endpoint = parsed.href; } catch {}
    return JSON.stringify([provider, endpoint]);
  }

  async clearAll() {
    return new Promise((resolve, reject) => {
      chrome.storage.local.remove([this.storageKey, "yanyuSubmissionsV1"], () => {
        if (chrome.runtime.lastError) {
          reject(chrome.runtime.lastError);
        } else {
          console.log('[存储] 清空所有数据');
          resolve();
        }
      });
    });
  }

  // 获取存储使用情况
  async getStorageInfo() {
    const bytes = await new Promise((resolve, reject) => chrome.storage.local.getBytesInUse([this.storageKey,'yanyuSubmissionsV1'], value => chrome.runtime.lastError ? reject(new Error(chrome.runtime.lastError.message)) : resolve(value)));
    const attachmentBytes = (await attachmentStore.all()).reduce((sum, file) => sum + file.blob.size, 0);
    const estimate = await navigator.storage.estimate();
    return { bytes, attachmentBytes, sizeInMB: ((bytes + attachmentBytes) / 1024 / 1024).toFixed(2),
      localQuota: chrome.storage.local.QUOTA_BYTES, originUsage: estimate.usage, originQuota: estimate.quota };
  }
}

const storageManager = new StorageManager();
