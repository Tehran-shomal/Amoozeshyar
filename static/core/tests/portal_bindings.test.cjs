const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "../../../apps/core/frontend");

test("every team declares real page ownership without placeholder assets", () => {
    for (const owner of ["mobina", "shaghayegh", "academic_services", "parsa", "neyousha_pouya"]) {
        assert.ok(fs.existsSync(path.join(root, owner, "pages.py")), `${owner} page manifest`);
        assert.ok(fs.existsSync(path.join(root, owner, "selectors.py")), `${owner} selectors`);
        assert.ok(fs.existsSync(path.join(root, owner, "README.md")), `${owner} ownership`);
        assert.ok(!fs.existsSync(path.join(root, owner, "templates", owner, "content.html")), `${owner} shared wrapper`);
        assert.ok(!fs.existsSync(path.join(root, owner, "static", owner, "section.css")), `${owner} placeholder CSS`);
    }
    assert.ok(!fs.existsSync(path.join(root, "omid")), "Omid's page ownership is represented inside the academic services group");
    assert.ok(!fs.existsSync(path.join(root, "shahsavand")), "Shahsavand's page ownership is represented inside the academic services group");
});

test("registration and drop flows call the APIs with database record IDs", () => {
    const registration = fs.readFileSync(path.join(root, "mobina/static/mobina/section.js"), "utf8");
    const drop = fs.readFileSync(path.join(root, "shaghayegh/static/shaghayegh/section.js"), "utf8");
    assert.match(registration, /PortalApi\.register\(Number\(button\.dataset\.recordId\)/);
    assert.match(drop, /PortalApi\.drop\(\s*Number\(activeDropButton\.dataset\.recordId\)/);
    assert.match(drop, /data-confirm-drop/);
    assert.doesNotMatch(drop, /window\.confirm/);
});


test("management workspace exposes only API-backed management actions and review workflows", () => {
    const script = fs.readFileSync(path.join(__dirname, "../management_workspace.js"), "utf8");
    const template = fs.readFileSync(path.join(__dirname, "../../../apps/core/templates/management/center.html"), "utf8");
    for (const method of ["createFaculty", "updateFaculty", "activateFaculty", "createDepartment", "updateDepartment", "createField", "updateField", "createLesson", "updateLesson", "createPrerequisite", "updatePrerequisite", "deletePrerequisite", "createExam", "deleteExam", "updateGraduationAuditStatus", "reviewThesisProgressReport", "updateCounselingAppointmentStatus", "reviewProposal", "reviewRequest"]) {
        assert.match(script, new RegExp(method));
    }
    assert.match(script, /not_eligible/);
    assert.match(script, /data-resource-review/);
    assert.match(script, /replyToTicket/);
    assert.match(script, /updateTicketStatus/);
    assert.match(script, /grade-appeal/);
    assert.match(script, /reviewRequest/);
    assert.match(script, /review_note/);
    assert.match(script, /score:true/);
    assert.match(script, /final_score/);
    assert.match(script, /نمره نهایی تأییدشده/);
    assert.match(script, /thesis-proposals/);
    assert.match(script, /student-services/);
    assert.match(script, /credit-transfers/);
    assert.match(script, /data-resource-ticket/);
    assert.match(script, /cfg\?\.ticketWorkflow/);
    assert.match(template, /data-management-dialog/);
    assert.match(template, /data-management-editor/);
    assert.match(template, /data-management-dialog-fields/);
    assert.match(template, /data-management-form-error/);
    assert.match(template, /data-resource-create/);
    assert.match(template, /data-can-delete/);
    assert.match(template, /data-can-update/);
    assert.match(template, /data-can-view-detail/);
    assert.match(script, /people: \{title:"شخص", detailView:"personDirectoryDetail"\}/);
    assert.match(script, /data-resource-detail/);
    assert.match(script, /PortalApi\[config\.detailView\]/);
    for (const method of ["createRoleAccount", "updateRoleAccount", "createRole", "updateRole", "createConstant", "updateConstant", "createAcademicScope", "updateAcademicScope", "deleteAcademicScope", "createSystemSetting", "updateSystemSetting", "createParkingPass", "updateParkingPass", "createOnlineClass", "updateOnlineClass", "deleteOnlineClass", "createLessonGroup", "updateLessonGroup", "deleteLessonGroup"]) {
        assert.match(script, new RegExp(method));
    }
    assert.match(script, /accounts: \{title:"حساب کاربری"/);
    assert.match(script, /searchable:true,load:query=>window\.PortalApi\.peopleDirectory/);
    assert.match(script, /برای جست‌وجوی شخص نام یا نام کاربری را بنویسید/);
    assert.match(script, /fillOptions\(searchControl\.value\.trim\(\)\)/);
    assert.match(script, /window\.PortalApi\.roles\(\)/);
    assert.match(script, /filter:\(item,record\)=>item\.is_active/);
    assert.match(script, /const options=\(response\?\.\[selectSpec\.key\] \|\| \[\]\)\.filter/);
    assert.match(script, /scopes: \{title:"محدوده دسترسی مدیر"/);
    assert.match(script, /window\.PortalApi\.roleAccounts\(\)/);
    assert.match(script, /window\.PortalApi\.academicScopes\(\)/);
    assert.match(script, /faculty_manager/);
    assert.match(script, /department_manager/);
    assert.match(script, /window\.PortalApi\.faculties\(\{page:1,page_size:100,is_active:true\}\)/);
    assert.match(script, /window\.PortalApi\.departments\(\{page:1,page_size:100,is_active:true\}\)/);
    assert.match(script, /dependsOn:"faculty_id"/);
    assert.match(script, /syncScopeTarget/);
    assert.match(script, /used\.has\(Number\(account\.id\)\)/);
    assert.match(script, /"system-settings": \{title:"تنظیم سامانه"/);
    assert.match(script, /window\.PortalApi\.constants\("data_type"\)/);
    assert.match(script, /code:item=>item\.code/);
    assert.match(script, /syncSettingValueInput/);
    assert.match(script, /"lesson-groups": \{title:"گروه کلاسی"/);
    assert.match(script, /multiple:true,load:query=>window\.PortalApi\.peopleDirectory/);
    assert.match(script, /teacher_id:\{load:\(\)=>window\.PortalApi\.teachers/);
    assert.match(script, /"online-classes": \{title:"کلاس آنلاین"/);
    assert.match(script, /"parking-passes": \{title:"مجوز پارکینگ"/);
    assert.match(script, /exams: \{title:"امتحان", inlineEdit:true/);
    assert.match(script, /selectSpec\.multiple/);
    assert.match(script, /code==="boolean"/);
    assert.match(script, /code==="integer"\|\|code==="decimal"/);
    assert.match(script, /inlineRecord/);
    assert.match(script, /arrayFields/);
    assert.match(script, /member_ids/);
    for (const method of ["createTerm", "updateTerm", "activateTerm", "deactivateTerm", "createOffering", "updateOffering", "activateOffering", "deactivateOffering"]) {
        assert.match(script, new RegExp(method));
    }
    assert.match(script, /registration_start/);
    assert.match(script, /emergency_drop_end/);
    assert.match(script, /nullableFields:\["exam_date","exam_time"\]/);
    assert.match(script, /day_of_week_id/);
    assert.match(script, /classrooms: \{title:"کلاس فیزیکی"/);
    assert.match(script, /selects:\{semester_id:/);
    assert.match(script, /selects:\{lesson_id:/);
    assert.match(script, /window\.PortalApi\.teachers/);
    assert.match(script, /window\.PortalApi\.classrooms/);
    assert.match(script, /faculty_id:\{load:\(\)=>window\.PortalApi\.faculties/);
    assert.match(script, /department_id:\{load:\(\)=>window\.PortalApi\.departments/);
    assert.match(script, /window\.PortalApi\.constants\("lesson_type"\)/);
    assert.match(script, /window\.PortalApi\.constants\("prerequisite_type"\)/);
    assert.match(script, /dependsOn:"lesson_id"/);
    assert.match(script, /Number\(item\.id\)!==Number\(host\.querySelector/);
    assert.match(script, /createClassroom/);
    assert.match(script, /deleteClassroom/);
    assert.match(script, /window\.PortalApi\.constants\("day_of_week"\)/);
    assert.match(script, /async function openEditor/);
    assert.match(script, /دریافت فهرست مجاز نبود؛ شناسه را وارد کنید/);
});


test("student communications center supports server-side search and pagination", () => {
    const script = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    const template = fs.readFileSync(path.join(root, "../templates/core/live_content.html"), "utf8");
    assert.match(script, /data-communications-search/);
    assert.match(script, /communicationsInbox\(params\)/);
    assert.match(script, /communicationsOutbox\(params\)/);
    assert.match(script, /center\.dataset\.communicationTypeCode/);
    assert.match(script, /params\.communication_type_code = communicationTypeCode/);
    assert.match(script, /data-communication-prev/);
    assert.match(script, /data-communication-next/);
    assert.match(template, /data-communication-pagination/);
    assert.match(template, /data-communication-page/);
    assert.match(template, /communications_announcements_only/);
});


test("student guest-transfer request uses the scoped API and displays request details", () => {
    const script = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    const template = fs.readFileSync(path.join(root, "../templates/core/live_content.html"), "utf8");
    assert.match(script, /createTransferRequest/);
    assert.match(script, /transferRequest\(requestId\)/);
    assert.match(script, /data-transfer-detail/);
    assert.match(template, /data-transfer-request-api/);
    assert.match(template, /data-transfer-request-detail-panel/);
});

test("student credit-transfer page uses the scoped API and renders request details", () => {
    const source = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    const template = fs.readFileSync(path.join(__dirname, "../../../apps/core/templates/core/live_content.html"), "utf8");
    const selectors = fs.readFileSync(path.join(__dirname, "../../../apps/core/frontend/academic_services/selectors.py"), "utf8");
    assert.match(source, /createCreditTransferRequest/);
    assert.match(source, /creditTransferRequest\(requestId\)/);
    assert.match(template, /data-credit-transfer-api/);
    assert.match(template, /data-credit-transfer-detail-panel/);
    assert.match(selectors, /CreditTransferForm/);
});

test("student service requests expose owned detail loading", () => {
    const source = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    const template = fs.readFileSync(path.join(__dirname, "../../../apps/core/templates/core/live_content.html"), "utf8");
    const selectors = fs.readFileSync(path.join(__dirname, "../../../apps/core/frontend/academic_services/selectors.py"), "utf8");
    assert.match(source, /studentServiceRequest\(requestId\)/);
    assert.match(source, /data-student-service-detail-panel/);
    assert.match(template, /data-student-service-detail/);
    assert.match(selectors, /student_service_detail_panel/);
});


test("course registration controls reflect live term windows and remaining capacity", () => {
    const script = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    assert.match(script, /Number\(offering\.remaining_capacity\) > 0/);
    assert.match(script, /term\.registration_open \|\| term\.add_drop_open/);
    assert.match(script, /Number\(term\.id\) === Number\(offering\.term_id\)/);
    assert.match(script, /ظرفیت تکمیل/);
    assert.match(script, /ثبت‌نام غیرفعال/);
});

test("course enrollment and add/drop screens expose clear workflow steps and local table search", () => {
    const enrollment = fs.readFileSync(path.join(root, "mobina/templates/mobina/enrollment.html"), "utf8");
    const selected = fs.readFileSync(path.join(root, "mobina/templates/mobina/selected_courses.html"), "utf8");
    const changes = fs.readFileSync(path.join(root, "shaghayegh/templates/shaghayegh/course_changes.html"), "utf8");
    for (const template of [enrollment, selected, changes]) {
        assert.match(template, /enrollment-steps/);
    }
    assert.match(selected, /is-complete/);
    assert.match(selected, /aria-current="step"/);
    assert.match(selected, /data-table-search/);
    assert.match(changes, /data-table-search/);
    const script = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    assert.match(script, /querySelectorAll\("\[data-table-search\]"\)/);
});

test("finance history pages render summary tiles and searchable transaction lists", () => {
    const template = fs.readFileSync(path.join(root, "parsa/templates/parsa/finance.html"), "utf8");
    assert.match(template, /finance-summary-card/);
    assert.match(template, /data-table-search/);
    assert.match(template, /finance-section-badge/);
    assert.match(template, /finance-reconciliation-note/);
    assert.match(template, /درگاه پرداخت متصل نیست/);
    assert.match(template, /active_slug == "payments"/);
    assert.match(template, /active_slug == "tuition"/);
    assert.match(template, /active_slug == "secure-payment"/);
    assert.match(template, /data-enrollment-tuition-quote/);
    assert.match(template, /صورتحساب رسمی نیست/);
    const dropTemplate = fs.readFileSync(path.join(__dirname, "../../../apps/core/frontend/shaghayegh/templates/shaghayegh/course_changes.html"), "utf8");
    assert.match(dropTemplate, /قاعدهٔ مصوبی برای محاسبهٔ استرداد شهریه/);
    assert.match(dropTemplate, /هیچ مبلغی مسترد نمی‌شود/);
    const liveScript = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    assert.match(liveScript, /PortalApi\.enrollmentTuitionQuote/);
    assert.match(liveScript, /loadEnrollmentTuitionQuote\(loadedShell\)/);
    assert.match(liveScript, /تعرفه تعریف نشده؛ مبلغ نامشخص/);
    assert.match(liveScript, /نامشخص؛ تعرفهٔ یک یا چند درس موجود نیست/);
    assert.match(liveScript, /data-quote-retry/);
    assert.match(liveScript, /replaceChildren\(\)/);
    const styles = fs.readFileSync(path.join(__dirname, "../responsive.css"), "utf8");
    assert.match(styles, /\.finance-summary-strip\s*\{/);
    assert.match(styles, /\.finance-refund-form \.live-form/);
    const portalStyles = fs.readFileSync(path.join(__dirname, "../portal.css"), "utf8");
    assert.match(portalStyles, /\.finance-quote-course-list/);
    assert.match(portalStyles, /\.finance-quote-total/);
});

test("transcript and professor workspaces expose responsive search and summary surfaces", () => {
    const transcript = fs.readFileSync(path.join(root, "academic_services/templates/academic_services/transcript.html"), "utf8");
    const grades = fs.readFileSync(path.join(root, "neyousha_pouya/templates/neyousha_pouya/professor_grades.html"), "utf8");
    const attendance = fs.readFileSync(path.join(root, "neyousha_pouya/templates/neyousha_pouya/professor_attendance.html"), "utf8");
    assert.match(transcript, /transcript-status-badge/);
    assert.match(transcript, /transcript-term-facts/);
    assert.match(transcript, /data-table-search/);
    assert.match(transcript, /data-print/);
    assert.match(grades, /data-grade-search/);
    assert.match(grades, /data-table-search/);
    assert.match(grades, /data-refresh-appeals/);
    assert.match(grades, /data-refresh-surveys/);
    assert.match(attendance, /data-student-search/);
    assert.match(attendance, /data-roster-body/);
    const styles = fs.readFileSync(path.join(__dirname, "../responsive.css"), "utf8");
    assert.match(styles, /\.transcript-term-facts/);
    assert.match(styles, /\.professor-review-panel/);
});

test("academic activity, exam, notifications and professor communication pages use consistent responsive surfaces", () => {
    const activities = fs.readFileSync(path.join(root, "academic_services/templates/academic_services/academic_activities.html"), "utf8");
    const exams = fs.readFileSync(path.join(root, "academic_services/templates/academic_services/exam_card.html"), "utf8");
    const notifications = fs.readFileSync(path.join(root, "neyousha_pouya/templates/neyousha_pouya/notifications.html"), "utf8");
    const communications = fs.readFileSync(path.join(root, "neyousha_pouya/templates/neyousha_pouya/professor_communications.html"), "utf8");
    assert.match(activities, /activity-summary-strip/);
    assert.match(activities, /activity-links-grid/);
    assert.match(activities, /data-table-search/);
    assert.match(exams, /data-table-search/);
    assert.match(exams, /data-print|exam-card-table/);
    assert.match(notifications, /notification-heading/);
    assert.match(notifications, /data-notifications-read-all/);
    assert.match(notifications, /data-notification-read/);
    assert.match(communications, /data-course-announcement-form/);
    assert.match(communications, /data-recipient-preview/);
    assert.match(communications, /data-send-course-announcement/);
    const styles = fs.readFileSync(path.join(__dirname, "../responsive.css"), "utf8");
    for (const selector of [".activity-link-card", ".notification-entry", ".professor-communication-form", ".exam-card-student"]) assert.ok(styles.includes(selector));
});

test("shared request and support detail panels retain real API form hooks and responsive styling", () => {
    const shared = fs.readFileSync(path.join(root, "../templates/core/live_content.html"), "utf8");
    assert.match(shared, /data-support-api-form/);
    assert.match(shared, /data-student-service-api/);
    assert.match(shared, /data-ticket-detail-panel/);
    assert.match(shared, /data-ticket-reply-form/);
    assert.match(shared, /data-student-service-detail-panel/);
    assert.match(shared, /data-communications-center/);
    const styles = fs.readFileSync(path.join(__dirname, "../responsive.css"), "utf8");
    assert.match(styles, /\.live-form-panel \.live-form/);
    assert.match(styles, /\.ticket-message/);
    assert.match(styles, /\.communication-body/);
});

test("management center groups authorized modules and supports per-module record search", () => {
    const template = fs.readFileSync(path.join(__dirname, "../../../apps/core/templates/management/center.html"), "utf8");
    const selector = fs.readFileSync(path.join(root, "management/selectors.py"), "utf8");
    const script = fs.readFileSync(path.join(__dirname, "../management_workspace.js"), "utf8");
    const api = fs.readFileSync(path.join(__dirname, "../portal_api.js"), "utf8");
    const styles = fs.readFileSync(path.join(__dirname, "../management_workspace.css"), "utf8");
    assert.match(template, /management-hero/);
    assert.match(template, /management-overview/);
    assert.match(template, /regroup management_resources by category_title/);
    assert.match(template, /data-resource-category=/);
    assert.match(selector, /category_map =/);
    assert.match(selector, /payment-transactions/);
    assert.match(selector, /finance-overview/);
    assert.match(selector, /secure-payment/);
    assert.match(selector, /financial-ledger/);
    assert.match(selector, /finance-reconciliation/);
    assert.match(selector, /student-account-statements/);
    assert.match(selector, /management_category_count/);
    assert.match(script, /payment-transactions/);
    assert.match(script, /"payments"/);
    assert.match(api, /managementPaymentDetail/);
    assert.match(script, /management-resource__pagination/);
    assert.match(script, /paymentStatusFilter/);
    assert.match(script, /financial-ledger/);
    assert.match(script, /student-account-statements/);
    assert.match(script, /export:"csv"/);
    assert.match(selector, /resources\.sort\(key=/);
    assert.match(script, /management-resource__table-search/);
    assert.match(script, /tbody\.querySelectorAll\("tr"\)/);
    assert.match(script, /data-management-category/);
    for (const selectorName of [".management-hero", ".management-overview", ".management-category", ".management-resource__table-search", ".management-resource__pagination"]) assert.ok(styles.includes(selectorName));
});

test("home dashboard separates student content from permission-filtered staff and professor workspaces", () => {
    const template = fs.readFileSync(path.join(__dirname, "../../../apps/core/frontend/mobina/templates/mobina/home.html"), "utf8");
    const views = fs.readFileSync(path.join(__dirname, "../../../apps/core/frontend/views.py"), "utf8");
    const styles = fs.readFileSync(path.join(__dirname, "../portal.css"), "utf8");
    assert.match(template, /portal_role == "student"/);
    assert.match(template, /role-dashboard-content/);
    assert.match(template, /for group in nav_groups/);
    assert.match(template, /for item in group\.items/);
    assert.match(views, /"portal_role": current_account_role\(request\)/);
    for (const selector of [".role-dashboard-hero", ".role-dashboard-content", ".role-dashboard-link"]) assert.ok(styles.includes(selector));
});

test("portal replacement enforces a single sidebar and topbar", () => {
    const source = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    const template = fs.readFileSync(path.join(__dirname, "../../../apps/core/templates/core/portal_base.html"), "utf8");
    assert.match(source, /function enforcePortalChromeSingleton/);
    assert.match(source, /const uniqueElements = \["#portal-sidebar", "\.topbar"\]/);
    assert.match(source, /enforcePortalChromeSingleton\(importedShell\)/);
    assert.match(source, /enforcePortalChromeSingleton\(document\)/);
    assert.equal((template.match(/id="portal-sidebar"/g) || []).length, 1);
    assert.equal((template.match(/<header class="topbar">/g) || []).length, 1);
});
