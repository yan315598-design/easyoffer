"""Shared synthetic profiles, browser helpers and calendar markup for local regression tests."""


from __future__ import annotations

import http.server
import json
import os
import socketserver
import threading
import time
from functools import partial
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


EXT = ROOT / "job-autofill-assistant"


FIXTURE = ROOT / "test/fixtures/yanyu-regression-form.html"


CHROME_CANDIDATES = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    str(Path.home() / ".local/bin/google-chrome"),
]


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?", 1)[0] in ("/fixture", "/fixture.html"):
            body = FIXTURE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, format, *args):
        return


def start_server():
    handler = partial(Handler, directory=str(EXT))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def chrome_path() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    return None  # Use Playwright-managed Chromium when a system browser was not found.


def read_content_assets():
    manifest_path = EXT / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"找不到 manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("content_scripts") or []
    scripts = []
    styles = []
    for entry in entries:
        scripts.extend(entry.get("js") or [])
        styles.extend(entry.get("css") or [])
    return manifest, scripts, styles


PROFILE_ID = "id_demo_profile"


def demo_data() -> dict:
    return {
        "version": "1.0.0",
        "activeProfileId": PROFILE_ID,
        "settings": {
            "aiEnabled": True,
            "aiProvider": "deepseek",
            "aiApiKey": "",
            "aiApiUrl": "",
            "aiModel": "deepseek-chat",
            "ocrApiKey": "",
            "uiTheme": "light",
            "autoFillOnPageLoad": False,
            "highlightFilledFields": True,
        },
        "profiles": [{
            "id": PROFILE_ID,
            "name": "校招-后端开发",
            "createdAt": "2026-08-01T00:00:00.000Z",
            "updatedAt": "2026-09-09T00:00:00.000Z",
            "basicInfo": {
                "fullName": "张子涵",
                "firstName": "子涵",
                "lastName": "张",
                "phone": "13812345678",
                "email": "zihan.zhang_dev@example.com",
                "gender": "男",
                "birthDate": "2001-08-16",
                "politicalStatus": "共青团员",
                "ethnicity": "汉族",
                "hometown": "山东青岛",
                "graduationDate": "2026-06",
                "maritalStatus": "未婚",
                "currentCity": "北京市海淀区",
                "emergencyContact": "张伟",
                "emergencyPhone": "13900001111",
                "emergencyRelation": "父亲",
                "city": "北京",
                "state": "北京",
                "country": "中国",
                "location": "北京市海淀区",
                "github": "https://github.com/zihan-dev-test",
            },
            "jobIntention": {
                "expectedCity": "北京 / 上海",
                "expectedPosition": "后端开发工程师",
                "expectedSalary": "18k-25k",
                "availableDate": "2026年7月",
                "referralCode": "",
                "recruitSource": "校招官网",
                "willingToTravel": "视情况而定",
            },
            "languageSkills": {"cet4": "580分", "cet6": "562分", "ielts": "", "toefl": "", "otherLanguages": ""},
            "familyMembers": [{"id": "id_demo_family_1", "name": "张伟", "relation": "父亲", "employer": "青岛市实验中学", "position": "教师", "phone": "13900001111"}],
            "awards": [{"id": "id_demo_award_1", "name": "国家奖学金", "level": "国家级", "date": "2024-11"}],
            "education": [{"id": "id_demo_edu_1", "school": "北京航空航天大学", "college": "计算机学院", "major": "计算机科学与技术", "degree": "硕士", "degreeType": "普通全日制统招", "schoolType": "985", "startDate": "2023-09", "endDate": "2026-06", "gpa": "3.7/4.0", "rank": "前10%", "courses": "高级算法、分布式系统、自然语言处理", "description": ""}],
            "workExperience": [{"id": "id_demo_work_1", "company": "字节跳动", "department": "推荐架构", "position": "后端开发实习生", "workType": "实习", "city": "北京", "startDate": "2025-06", "endDate": "2025-09", "description": "负责推荐服务接口开发与性能优化。", "achievements": ""}],
            "projects": [{"id": "id_demo_proj_1", "name": "智能简历解析助手", "role": "负责人", "projectType": "开源项目", "techStack": "Python, FastAPI, PyTorch", "startDate": "2025-03", "endDate": "2025-08", "projectUrl": "", "description": "面向求职场景的简历结构化抽取工具。", "responsibilities": "负责服务拆分、模型接入与评测。", "achievements": ""}],
            "skills": ["Python", "FastAPI", "PyTorch", "Docker", "MySQL"],
            "certificates": [{"id": "id_demo_cert_1", "name": "软件设计师", "code": "", "issuer": "工信部", "date": "2024-05", "expiryDate": ""}],
            "introTemplates": {"default": "硕士在读，关注推荐系统与高并发服务，期待加入后端研发团队。", "custom": []},
            "hrGreeting": "您好，我是张子涵，北航计算机硕士，曾在字节跳动实习，想申请贵司后端开发校招岗位。",
        }],
        "submissions": [
            {"id": "s1", "company": "字节跳动", "position": "后端开发工程师", "url": "https://jobs.bytedance.com/", "date": "2026-09-01", "profileName": "校招-后端开发", "profileId": PROFILE_ID, "status": "面试", "notes": "一面已过，等待二面"},
            {"id": "s2", "company": "腾讯", "position": "后台开发", "url": "https://careers.tencent.com/", "date": "2026-09-02", "profileName": "校招-后端开发", "profileId": PROFILE_ID, "status": "笔试", "notes": ""},
            {"id": "s3", "company": "阿里巴巴", "position": "Java 开发工程师", "url": "https://talent.alibaba.com/", "date": "2026-09-03", "profileName": "校招-后端开发", "profileId": PROFILE_ID, "status": "在投", "notes": "走校招官网投递"},
            {"id": "s4", "company": "美团", "position": "后端开发工程师", "url": "https://zhaopin.meituan.com/", "date": "2026-08-28", "profileName": "校招-后端开发", "profileId": PROFILE_ID, "status": "Offer", "notes": "已口头 offer"},
            {"id": "s5", "company": "华为", "position": "软件开发工程师", "url": "https://career.huawei.com/", "date": "2026-08-20", "profileName": "校招-后端开发", "profileId": PROFILE_ID, "status": "挂了", "notes": ""},
        ],
        "logs": [],
    }


CHROME_MOCK = r"""
(() => {
  const data = window.__CAPYBARA_DEMO__;
  if (!data) return;
  try { localStorage.setItem('capybara-ui-theme', 'light'); } catch {}
  const store = {
    jobAutofillData: data,
    jobAutofillLogs: [],
    jobAutofillDockHidden: false,
    jobAutofillDockCollapsed: false
  };
  const active = () => data.profiles.find((p) => p.id === data.activeProfileId) || data.profiles[0];
  const reply = (action, payload) => {
    switch (action) {
      case 'getSettings': return { success: true, settings: data.settings };
      case 'updateSettings':
        Object.assign(data.settings, payload.settings || {});
        return { success: true, settings: data.settings };
      case 'getAllProfiles': return { success: true, profiles: data.profiles, activeProfileId: data.activeProfileId };
      case 'getActiveProfile': return { success: true, profile: active() };
      case 'getSubmissions': return { success: true, submissions: data.submissions };
      case 'updateProfile': return { success: true };
      case 'setActiveProfile': return { success: true };
      case 'addSubmission': return { success: true };
      case 'recordSubmission': return { success: true };
      case 'appendLogs': return { success: true };
      default: return { success: true };
    }
  };
  const storageLocal = {
    get(keys, cb) {
      let result = {};
      if (keys == null) result = { ...store };
      else if (typeof keys === 'string') result[keys] = store[keys];
      else if (Array.isArray(keys)) keys.forEach((k) => { result[k] = store[k]; });
      else if (typeof keys === 'object') {
        result = { ...keys };
        Object.keys(keys).forEach((k) => { if (k in store) result[k] = store[k]; });
      }
      const done = typeof keys === 'function' ? keys : cb;
      if (typeof done === 'function') setTimeout(() => done(result), 0);
      return Promise.resolve(result);
    },
    set(obj, cb) {
      Object.assign(store, obj || {});
      if (typeof cb === 'function') setTimeout(cb, 0);
      return Promise.resolve();
    }
  };
  window.chrome = {
    runtime: {
      lastError: undefined,
      getURL: (p) => new URL(p, location.origin + '/').href,
      sendMessage: (payload, cb) => {
        const res = reply(payload && payload.action, payload || {});
        if (typeof cb === 'function') setTimeout(() => cb(res), 0);
        return Promise.resolve(res);
      },
      onMessage: { addListener() {}, removeListener() {} }
    },
    storage: {
      local: storageLocal,
      onChanged: { addListener() {}, removeListener() {} }
    },
    tabs: {
      query: async () => [{ id: 1, url: location.href }],
      onActivated: { addListener() {} },
      onUpdated: { addListener() {} },
      connect: () => ({ onMessage: { addListener() {} }, onDisconnect: { addListener() {} }, disconnect() {} }),
      sendMessage: (id, msg, cb) => {
        if (typeof cb === 'function') setTimeout(() => cb({ success: true, ready: msg?.action === 'contentPing' }), 0);
      },
      create() {}
    }
  };
})();
"""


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
