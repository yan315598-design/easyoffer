"""Exercise extension fill boundaries in temporary Chromium with local fixtures."""
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from regression_support import EXT, demo_data, start_server


def main():
    data = demo_data()
    profile = data["profiles"][0]
    profile["basicInfo"].update(phone="13900001234", idCardType="身份证", idCard="TEST-CN-001")
    profile["papers"] = [{"name": "唯一论文", "publisher": "甲期刊"}]
    profile["patents"] = [{"name": "唯一专利", "date": "2022-07-01"}]
    server, origin = start_server()
    outcomes = []

    def check(label, passed):
        outcomes.append(passed)
        print(("PASS " if passed else "FAIL ") + label, flush=True)

    try:
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                tmp, channel="chromium", headless=True,
                args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"],
            )
            try:
                worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
                worker.evaluate("""async data => {
                    await storageReady;
                    await chrome.storage.local.set({jobAutofillData: data});
                }""", data)
                panel_url = worker.url.split("/scripts/")[0] + "/popup/popup.html"
                job = ctx.pages[0]

                def fill_page(slug, body):
                    url = origin + "/" + slug
                    html = '<meta charset="utf-8"><title>校招岗位申请</title>' + body
                    job.route(url, lambda route: route.fulfill(content_type="text/html;charset=utf-8", body=html))
                    job.goto(url)
                    panel = ctx.new_page()
                    try:
                        panel.goto(panel_url)
                        job.bring_to_front()
                        expect(panel.locator("#pageStatus")).to_have_class("page-status is-ready")
                        for selector in ('[data-sidebar-view="fill"]', "#incrementalFillBtn"):
                            panel.locator(selector).evaluate("b => b.click()")
                        counts = panel.locator("#fillResultCounts")
                        expect(counts).to_contain_text("已填入", timeout=15000)
                        return panel.locator("#sidebarDetails").text_content() or ""
                    finally:
                        panel.close()

                details = fill_page("two-forms", """
                    <main><h1>校招岗位申请</h1><form id="apply">
                      <label>联系邮箱<input name="email" type="email" id="cv"></label>
                      <label>可参加面试时段<input name="slot" type="datetime-local" required></label>
                    </form></main>
                    <footer><form><h2>订阅公司简讯</h2><label>邮箱<input type="email" id="newsletter"></label></form></footer>
                """)
                check("申请表邮箱得到简历邮箱", job.locator("#cv").input_value() == profile["basicInfo"]["email"])
                check("独立的简讯订阅表单保持为空", job.locator("#newsletter").input_value() == "")
                check("必填面试时段仍缺失时，侧栏列出待核对项",
                      not job.locator("#apply").evaluate("f => f.checkValidity()") and "可参加面试时段" in details)

                details = fill_page("education-picker", """
                    <form><section aria-hidden="true" style="opacity:0;position:absolute;transform:translateX(-200vw)">
                      <label>姓名<input id="oldStep"></label></section>
                    <section><h2>教育经历</h2><label>学校名称<input id="school"></label>
                      <input type="hidden" name="schoolId"><button type="button" onclick="
                        this.form.elements.schoolId.value='S042';document.querySelector('#school').value=this.textContent">示例大学</button>
                    </section><label>姓名<input id="applicant"></label></form>
                """)
                check("当前步骤有值，隐藏的旧步骤为空", not job.locator("#oldStep").input_value() and
                      job.locator("#applicant").input_value() == profile["basicInfo"]["fullName"])
                check("学校编号没有提交值时请求用户选择", "候选列表" in details and
                      not job.evaluate('new FormData(document.forms[0]).get("schoolId")'))
                job.get_by_role("button", name="示例大学").click()
                check("用户选择候选后页面保留显示名和业务编号", job.locator("#school").input_value() == "示例大学" and
                      job.evaluate('new FormData(document.forms[0]).get("schoolId")') == "S042")

                def check_document(document_type):
                    options = "".join(f'<option{" selected" if name == document_type else ""}>{name}</option>'
                                      for name in ("身份证", "护照"))
                    fill_page("doc-" + ("passport" if document_type == "护照" else "id"), f"""
                        <form><label>证件类型<select>{options}</select></label>
                        <label>证件号码<input id="number"></label></form>
                    """)
                    return job.locator("#number").input_value()

                check("证件同类时填入号码", check_document("身份证") == "TEST-CN-001")
                check("护照栏不得使用身份证号", check_document("护照") == "")

                fill_page("tel", """
                    <form><label>国家区号<input type="tel" autocomplete="tel-country-code" id="area"></label>
                    <label>本地号码<input type="tel" autocomplete="tel-national" id="phone"></label></form>
                """)
                check("本地号码收到合成手机号", job.locator("#phone").input_value() == "13900001234")
                check("国家区号栏没有被整串手机号占用", job.locator("#area").input_value() != "13900001234")

                paper_rows = "".join(f'<section><label>论文名称<input id="name{i}"></label>'
                                     f'<label>发表期刊<input id="journal{i}"></label></section>' for i in (1, 2))
                fill_page("papers", "<form><h2>论文著作</h2>" + paper_rows + "</form>")
                check("第一行收到已有论文", job.locator("#name1").input_value() == "唯一论文")
                check("没有第二篇论文时保留空行",
                      not job.locator("#name2").input_value() and not job.locator("#journal2").input_value())

                fill_page("patents", """
                    <form><h2>专利</h2><label>专利名称<input id="pn"></label>
                    <label>专利申请日<input type="date" id="ap"></label>
                    <label>专利授权日<input type="date" id="gr"></label></form>
                """)
                check("专利标题正确", job.locator("#pn").input_value() == "唯一专利")
                check("只有一个日期时不同时断定申请日与授权日",
                      not (job.locator("#ap").input_value() and job.locator("#gr").input_value()))
                outer = origin + "/embedded-application"
                inner = origin.replace("127.0.0.1", "localhost") + "/third-party-form"
                job.route(inner, lambda route: route.fulfill(content_type="text/html", body='<input id="external">'))
                job.route(outer, lambda route: route.fulfill(content_type="text/html",
                          body=f'<iframe width="600" height="400" src="{inner}"></iframe>'))
                job.goto(outer)
                expect(job.frame_locator("iframe").locator("#external")).to_be_visible()
                panel = ctx.new_page()
                panel.goto(panel_url)
                job.bring_to_front()
                expect(panel.locator("#pageStatus")).to_contain_text("嵌入区域无法读取")
                link = panel.get_by_role("link", name="打开嵌入页面")
                check("外部嵌入页提示原页入口", link.get_attribute("href") == inner and
                      panel.locator("#incrementalFillBtn").is_disabled())
                job.goto(origin + "/two-forms")
                expect(panel.locator("#pageStatus")).to_contain_text("页面已就绪")
                check("离开嵌入页后清除旧入口", link.count() == 0 and
                      panel.locator("#incrementalFillBtn").is_enabled())
                panel.close()
            finally:
                ctx.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f"{sum(outcomes)} passed, {len(outcomes) - sum(outcomes)} failed")
    return int(not all(outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
