'use strict';

// Shared by the page drawer and the browser side panel. Keep unknown website text out of diagnostics.
var FILL_REASON_TEXT = Object.freeze({ value_reset: '网页清空或改写了刚填入的内容', validation_failed: '网页校验未通过',
  page_changed_again: '网页仍在增加字段，可增量补填', field_timeout: '等待网页响应超时', user_skipped: '已手动跳过', field_skipped: '已手动跳过',
  existing_value_invalid: '已保留原值，网页校验未通过，请在原字段修改',
  language_score_ambiguous: '同一考试有多条成绩，请在外语能力里设为默认', numeric_score_required: '网站需要数字成绩，请核对资料',
  dropdown_ambiguous: '有多个同名选项，请在网页核对后选择', virtual_search_incomplete: '列表未查完，可缩小搜索范围后重试',
  dropdown_loading_timeout: '选项仍在加载，可稍后重试',
  dropdown_not_open: '下拉列表未打开', dropdown_no_match: '列表中没有可确认的匹配选项',
  target_replaced: '网页重建了此字段，请重新选择', ai_draft_review: 'AI 草稿已写入，请核对内容',
  ambiguous_alias: '多个简历字段都可能匹配，请选择资料',
  dropdown_not_opened: '选项列表未打开', dropdown_timeout: '等待选项列表超时',
  option_list_unavailable: '网页未显示可选列表', option_not_found: '列表中未找到对应选项',
  option_not_committed: '请在网页候选列表中选择并确认', selection_unconfirmed: '网页未确认选择',
  ambiguous_owner: '无法确认资料属于哪位联系人', unresolved_owner: '无法确认资料属于哪位联系人',
  required_attachment_missing: '缺少必填附件，请在网页选择文件',
  attachment_upload_failed: '网页显示附件上传失败，请重新选择文件并检查上传结果',
  ambiguous_date: '无法确认日期所属经历',
  beisen_text_unconfirmed: '网页没有确认这项文本，请在页面核对',
  control_replaced: '网页重建了此字段，请核对当前值',
  date_precision_required: '需要完整日期', record_ambiguous: '无法确认对应条目', unrecognized_field: '字段未识别',
  range_not_committed: '日期范围未确认', no_profile_value: '简历没有对应资料', low_confidence: '匹配置信度不足',
  conflicting_highest_education: '多段教育经历同时标为最高全日制学历',
  document_type_mismatch: '请核对证件类型与号码',
  grade_scale_unconfirmed: '请核对成绩满分和网页要求的计分制',
  region_district_unavailable: '简历中的区县不在网站列表，请核对现行区县',
  salary_unit_unconfirmed: '请核对币种、金额单位和薪资周期',
  manual_confirmation_required: '需要本人确认，请在网页核对后手动选择',
  dependent_option_unconfirmed: '请先核对本行语种和考试', political_status_unconfirmed: '请先核对网页党派与简历政治面貌',
  beisen_control_mismatch: '网页未确认与简历匹配的选项',
  write_failed_or_option_not_found: '控件未接受或未找到匹配选项'});

function fillIssueCanRetry(reason) {
  return /^(field_timeout|value_reset|validation_failed|write_failed_or_option_not_found|dropdown_no_match|dropdown_not_open|selection_unconfirmed|virtual_search_incomplete|dropdown_loading_timeout)$/.test(reason);
}
