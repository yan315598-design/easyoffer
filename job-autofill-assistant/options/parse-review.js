'use strict';
// The model proposes changes. The editor keeps the original IDs, omitted rows and unselected values.
async function reviewParsedResume(data) {
  if (!currentProfile?.id || !data || typeof data !== 'object') throw Error('简历解析结果不可用');
  const owner = currentProfile.id, seq = aiParseRunSeq;
  const draft = structuredClone(mergeProfile(currentProfile, collectProfileUpdates()));
  const edits = [], touched = new Set(), notes = [];
  const compact = v => String(v??'').normalize('NFKC').trim().toLowerCase();
  const has = v => Array.isArray(v) ? v.length>0 : v!=null && String(v).trim()!=='';
  const labels = {basicInfo:'个人资料',jobIntention:'求职意向',education:'教育经历',workExperience:'工作经历',
    projects:'项目',awards:'奖项',familyMembers:'家庭成员',certificates:'证书',skills:'技能',introTemplates:'自我介绍',
    languageCertificates:'外语',commonAnswers:'常用问答', campusPositions:'校园任职',campusActivities:'校园活动',
    trainings:'培训',papers:'论文',patents:'专利',openSource:'开源项目',customAnswers:'自定义问答'};
  const fieldLabel = (section,key) => profileSchema[section]?.[key] || document.getElementById(key)?.labels?.[0]?.textContent.trim() ||
    ({name:'名称',description:'描述',responsibilities:'职责',achievements:'成果',default:'正文',role:'角色',score:'成绩',startDate:'开始日期',endDate:'结束日期',degree:'学历',major:'专业'}[key] || key);
  const propose = (section, title, obj, key, value) => {
    if (!has(value) || JSON.stringify(obj[key])===JSON.stringify(value)) return;
    edits.push({section, title:title+' · '+fieldLabel(section,key), old:obj[key],value, target:obj, key,
      apply:()=>{obj[key]=structuredClone(value);}});
  };
  for (const section of ['basicInfo','jobIntention','commonAnswers','introTemplates']) {
    const src = section==='introTemplates'?{default:data.introduction}:data[section]||{};
    const target = draft[section] ||= {};
    for(const [key,value] of Object.entries(src)) {
      if (!Object.hasOwn(target,key) && !Object.hasOwn(profileSchema[section]||{},key) &&
          !(section==='introTemplates'&&key==='default')) continue;
      if (key==='personalPromise' || typeof value==='object'&&!Array.isArray(value)) continue;
      propose(section,labels[section],target,key,value);
    }
  }
  const ids = {education:['school','degree','major','startDate'],workExperience:['company','position','startDate'],
    projects:['name','organization','startDate'],awards:['name','date'],familyMembers:['name','relation'],certificates:['name','issuer'],
    skills:['name'],languageCertificates:['name','language','score','obtainedDate'],campusPositions:['organization','title','startDate'],
    campusActivities:['name','startDate'],trainings:['name','institution'],papers:['name'],patents:['name'],openSource:['url'],customAnswers:['question']};
  for(const [section,keys] of Object.entries(ids)) {
    const incoming = section==='languageCertificates'?profileLanguageEntries(data):section==='skills'?profileSkillEntries(data):data[section];
    if(!Array.isArray(incoming)||!incoming.length) continue;
    const rows = draft[section] = section==='skills' ? profileSkillEntries(draft) : section==='languageCertificates' ? profileLanguageEntries(draft) : draft[section] || [];
    const seen = new Set();
    const proposals = [];
    const claimCounts = new Map();
    for(const raw of incoming) {
      const row = Object.fromEntries(Object.entries(typeof raw==='string'?{name:raw}:raw||{}).filter(([k,v])=>k!=='id' && !k.startsWith('_') && typeof v!=='object' && has(v)));
      const primary = has(row[keys[0]]) ? keys[0] : section==='languageCertificates'
        ? ['level','language','notes'].find(k=>has(row[k])) : null;
      if (!primary) { if (Object.keys(row).length) notes.push(labels[section]+'有一条记录缺少可辨认的名称，已保留原资料'); continue; }
      const identity = compact(row[primary]), title = labels[section]+' · '+row[primary];
      const marker = JSON.stringify(Object.entries(row).sort(([a],[b])=>a.localeCompare(b)));
      if (seen.has(marker)) continue;
      seen.add(marker);
      const same = rows.filter(old=>compact(old[primary])===identity);
      const matches = same.filter(old=>keys.every(k=>!has(row[k])||!has(old[k])||compact(old[k])===compact(row[k])));
      for (const target of matches) claimCounts.set(target, (claimCounts.get(target) || 0) + 1);
      proposals.push({row, title, same, matches});
    }
    for (const {row, title, same, matches} of proposals) {
      const target = matches.length === 1 && claimCounts.get(matches[0]) === 1 ? matches[0] : null;
      if (!target) {
        const ambiguous = matches.length > 0 || (same.length > 0 && ['projects','familyMembers'].includes(section));
        edits.push({section,title:(ambiguous ? '同名记录，勾选后单独新增 ' : '新增 ')+title,old:'',confirm:ambiguous, newRow:row,
          value:Object.keys(row).map(k=>fieldLabel(section,k)+' '+row[k]).join('，'),
          apply:()=>rows.push({...row,id:generateId()})});
      } else {
        for(const [key,value] of Object.entries(row)) propose(section,title,target,key,value);
      }
    }
  }
  const dlg=document.createElement('dialog');
  dlg.className='resume-parse-review';
  const node=(tag,txt)=>{const n=document.createElement(tag);n.textContent=txt;return n;};
  dlg.append(node('h2','核对解析结果'),node('p','新资料默认选中。请逐项勾选已有值的修改和需要单独新增的同名记录。原有条目均保留。'));
  const box=node('div','');box.className='resume-review-list';dlg.append(box);
  for(const entry of edits) {
    const label=node('label',''), input=document.createElement('input');input.type='checkbox';input.checked=!entry.confirm&&!has(entry.old);entry.input=input;
    label.append(input,node('span',entry.title+'　'+(has(entry.old)?String(entry.old)+' → ':'')+String(entry.value)));box.append(label);
  }
  for(const note of notes) box.append(node('p',note));
  if(!edits.length) box.append(node('p','没有可以合并的新内容。'));
  const dismiss=node('button','取消'), apply=node('button','确认合并');
  const issue=node('p','');issue.setAttribute('role','alert');issue.hidden=true;
  apply.dataset.applyParsed='';apply.disabled=!edits.length;
  dlg.append(issue,dismiss,apply);document.body.append(dlg);dlg.showModal();
  const ok=await new Promise(resolve=>{dismiss.onclick=()=>dlg.close('');apply.onclick=()=>{
    const ranges = new Map();
    for (const edit of edits) {
      if (!edit.input.checked) continue;
      if (edit.newRow) ranges.set(edit.newRow, edit.newRow);
      else if (edit.key === 'startDate' || edit.key === 'endDate') {
        const range = ranges.get(edit.target) || { ...edit.target };
        range[edit.key] = edit.value;
        ranges.set(edit.target, range);
      }
    }
    const reversed = [...ranges.values()].find(row => profileDateRangeReversed(row.startDate, row.endDate));
    if (reversed) {
      issue.textContent = `勾选后的日期为 ${reversed.startDate} 至 ${reversed.endDate}，请取消勾选有误的日期或条目。`;
      issue.hidden = false;
      return;
    }
    dlg.close('apply');
  };
    dlg.onclose=()=>resolve(dlg.returnValue==='apply');});
  dlg.remove();
  if(!ok || owner!==currentProfile?.id || seq!==aiParseRunSeq) return false;
  for(const entry of edits) if(entry.input.checked) {entry.apply();touched.add(entry.section);}
  if(!touched.size) return false;
  currentProfile=draft;
  loadProfileToForm(draft,{resetBaseline:false});
  for(const section of touched) if(['education','workExperience','projects'].includes(section)) parsedEntrySections.add(section);
  profileDirty=true;profileEditRevision++;
  return true;
}
