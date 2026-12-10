const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// Allow the first red run to report missing behavior as a normal assertion
// failure instead of a top-level MODULE_NOT_FOUND error.
let portalApi = null;
try {
    portalApi = require("../portal_api.js");
} catch (error) {
    if (error.code !== "MODULE_NOT_FOUND") throw error;
}

function apiModule() {
    assert.ok(portalApi, "static/core/portal_api.js has not been implemented");
    return portalApi;
}

function jsonResponse(value, status = 200) {
    return new Response(JSON.stringify(value), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

const sampleSelection = {
    lessonCode: "۱۱۲۰۸۴",
    groupTitle: "گروه ۰۱ • دکتر صادقی",
    schedule: "شنبه ۱۰:۰۰–۱۲:۰۰",
};

const matchingOffering = {
    id: 27,
    lesson_code: "112084",
    teacher: "علی صادقی",
    day_of_week: "saturday",
    start_time: "10:00:00",
    end_time: "12:00:00",
};

test("testUnsafeRequestsBootstrapCsrfAndSurfaceApiErrors", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") {
            return jsonResponse({ csrf_token: "csrf-token-1" });
        }
        if (url === "/api/accounts/login/" && options.body.includes('"blocked"')) {
            return jsonResponse(
                { error: { code: "invalid_credentials", message: "Invalid login" } },
                401,
            );
        }
        if (url === "/api/accounts/login/") {
            return jsonResponse({ user: { username: "sample" } });
        }
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({
        fetchImpl,
        cookieReader: () => "csrftoken=csrf-token-1; sessionid=session-1",
    });

    await client.login({ username: "sample", password: "ok" });
    await assert.rejects(
        client.login({ username: "blocked", password: "bad" }),
        (error) => error.code === "invalid_credentials" && error.status === 401,
    );

    assert.equal(calls[0].url, "/api/accounts/csrf/");
    assert.equal(calls[0].options.credentials, "same-origin");
    const loginCalls = calls.filter((call) => call.url === "/api/accounts/login/");
    assert.equal(loginCalls.length, 2);
    for (const { options } of loginCalls) {
        assert.equal(options.method, "POST");
        assert.equal(options.credentials, "same-origin");
        assert.equal(options.headers["X-CSRFToken"], "csrf-token-1");
        assert.match(options.headers["Content-Type"], /application\/json/i);
    }
});

test("testExistingEndpointsUseTheirDocumentedPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") {
            return jsonResponse({ csrf_token: "csrf-token-2" });
        }
        if (url === "/api/accounts/me/") return jsonResponse({ user: {} });
        if (url === "/api/accounts/logout/") return jsonResponse({ success: true });
        if (url === "/api/scheduling/active-term/") return jsonResponse({ term: null });
        if (url === "/api/scheduling/offerings/") return jsonResponse({ offerings: [] });
        if (url === "/api/enrollment/") return jsonResponse({ count: 0, enrollments: [] });
        if (url === "/api/enrollment/register/27/") {
            return jsonResponse({ enrollment: { id: 31 } }, 201);
        }
        if (url === "/api/enrollment/drop/31/") {
            return jsonResponse({ enrollment: { id: 31 } });
        }
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });

    await client.me();
    await client.activeTerm();
    await client.offerings();
    await client.enrollments();
    await client.register(27, { student_code: "S-1" });
    await client.drop(31);
    await client.logout();

    const byUrl = new Map(calls.map((call) => [call.url, call.options]));
    assert.equal(byUrl.get("/api/accounts/me/").method, "GET");
    assert.equal(byUrl.get("/api/scheduling/active-term/").method, "GET");
    assert.equal(byUrl.get("/api/scheduling/offerings/").method, "GET");
    assert.equal(byUrl.get("/api/enrollment/").method, "GET");
    for (const path of [
        "/api/enrollment/register/27/",
        "/api/enrollment/drop/31/",
        "/api/accounts/logout/",
    ]) {
        assert.equal(byUrl.get(path).method, "POST");
        assert.equal(byUrl.get(path).credentials, "same-origin");
        assert.equal(byUrl.get(path).headers["X-CSRFToken"], "csrf-token-2");
    }
});

test("testTransferAndCreditTransferRequestClientMethodsUseDocumentedPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-requests" });
        if (url === "/api/requests/transfers/" && options.method === "GET") {
            return jsonResponse({ requests: [] });
        }
        if (url === "/api/requests/transfers/" && options.method === "POST") {
            return jsonResponse({ request: { id: 41 } }, 201);
        }
        if (url === "/api/requests/transfers/41/") return jsonResponse({ request: { id: 41 } });
        if (url === "/api/requests/credit-transfers/" && options.method === "GET") {
            return jsonResponse({ requests: [] });
        }
        if (url === "/api/requests/credit-transfers/" && options.method === "POST") {
            return jsonResponse({ request: { id: 52 } }, 201);
        }
        if (url === "/api/requests/credit-transfers/52/") return jsonResponse({ request: { id: 52 } });
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.transferRequests();
    await client.createTransferRequest({ destination_university: "دانشگاه مقصد" });
    await client.transferRequest(41);
    await client.creditTransferRequests();
    await client.createCreditTransferRequest({ source_university: "دانشگاه مبدأ" });
    await client.creditTransferRequest(52);

    assert.equal(calls.filter((call) => call.options.method === "POST").length, 2);
    for (const call of calls.filter((item) => item.options.method === "POST")) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-requests");
        assert.equal(call.options.credentials, "same-origin");
    }
    assert.throws(() => client.transferRequest(0), (error) => error.code === "invalid_request_id");
    assert.throws(() => client.creditTransferRequest("bad"), (error) => error.code === "invalid_request_id");
});

test("testPortalPagesUseJsonAndTermFilteredOfferingsUseSchedulingApi", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-page" });
        if (url === "/api/portal/pages/transcript/?student_code=S1") {
            return jsonResponse({ page: "transcript", html: "<main>page</main>" });
        }
        if (url === "/api/portal/pages/financial-aid/?student_code=S1") {
            return jsonResponse(
                { error: { code: "validation_error" }, html: "<main>bound form</main>" },
                400,
            );
        }
        if (url === "/api/scheduling/offerings/?term=T-1") {
            return jsonResponse({ offerings: [{ id: 27 }] });
        }
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });

    const page = await client.portalPage("/api/portal/pages/transcript/?student_code=S1");
    assert.equal(page.page, "transcript");
    await assert.rejects(
        client.submitPage("/api/portal/pages/financial-aid/?student_code=S1", { scholarship_type: "" }),
        (error) => error.payload.error.code === "validation_error"
            && error.payload.html.includes("bound form"),
    );
    const offerings = await client.offerings("T-1");
    assert.equal(offerings.offerings[0].id, 27);
    assert.equal(calls[1].options.method, "GET");
    assert.equal(calls[2].options.method, "POST");
    assert.equal(calls[2].options.headers["X-CSRFToken"], "csrf-page");
    assert.deepEqual(JSON.parse(calls[2].options.body), { scholarship_type: "" });
});

test("testNormalizeDigitsAndMatchCode", () => {
    const api = apiModule();
    assert.equal(api.normalizeDigits("۱۱۲٠۸۴"), "112084");
    assert.equal(api.matchOffering(sampleSelection, [matchingOffering])?.id, 27);
});

test("testMatchRequiresUniqueGroupOffering", () => {
    const { matchOffering } = apiModule();
    assert.equal(
        matchOffering(sampleSelection, [
            matchingOffering,
            { ...matchingOffering, id: 28 },
        ]),
        null,
    );
    assert.equal(
        matchOffering(sampleSelection, [
            { ...matchingOffering, teacher: "شخص دیگری", id: 29 },
        ]),
        null,
    );
});

test("testNoOfferingDoesNotRegister", async () => {
    const { matchOffering, registerMatchedOffering } = apiModule();
    const calls = [];
    const client = {
        register: async (offeringId) => calls.push(offeringId),
    };

    const result = await registerMatchedOffering(
        client,
        sampleSelection,
        [],
    );

    assert.equal(result, null);
    assert.deepEqual(calls, []);
    assert.equal(matchOffering(sampleSelection, []), null);
});

test("testAmbiguousOfferingDoesNotRegister", async () => {
    const { registerMatchedOffering } = apiModule();
    const calls = [];
    const client = {
        register: async (offeringId) => calls.push(offeringId),
    };

    const result = await registerMatchedOffering(
        client,
        sampleSelection,
        [matchingOffering, { ...matchingOffering, id: 28 }],
    );

    assert.equal(result, null);
    assert.deepEqual(calls, []);
});

test("testDropRejectsMissingEnrollmentIdWithoutFetching", async () => {
    let requestCount = 0;
    const client = apiModule().createPortalApi({
        fetchImpl: async () => {
            requestCount += 1;
            return jsonResponse({ success: true });
        },
        cookieReader: () => "",
    });

    await assert.rejects(client.drop(null), (error) => error.code === "invalid_enrollment_id");
    await assert.rejects(client.drop(0), (error) => error.code === "invalid_enrollment_id");
    assert.equal(requestCount, 0);
});

test("testBaseLoadsApiClientBeforePortalHandlers", () => {
    const basePath = path.join(__dirname, "../../../templates/base.html");
    const baseTemplate = fs.readFileSync(basePath, "utf8");
    const apiScript = baseTemplate.indexOf("core/portal_api.js");
    const portalScript = baseTemplate.indexOf("core/live_portal.js");

    assert.notEqual(apiScript, -1, "base template should load the API client");
    assert.notEqual(portalScript, -1, "base template should load the portal handlers");
    assert.ok(apiScript < portalScript, "API client must execute before portal handlers");
});

test("testRenderedPortalShellLoadsItsPageDataThroughThePageApi", async () => {
    const source = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    const calls = [];
    let onReady;
    const shell = {
        dataset: { pageApiUrl: "/api/portal/pages/transcript/", portalLoading: "true" },
        setAttribute() {},
        querySelector() { return null; },
    };
    const document = {
        addEventListener(type, callback) {
            if (type === "DOMContentLoaded") onReady = callback;
        },
        querySelector(selector) {
            return selector === ".portal-shell[data-page-api-url]" ? shell : null;
        },
        body: { classList: { remove() {} } },
    };
    const window = {
        location: { search: "?student_code=S1", assign() {} },
        PortalApi: {
            async portalPage(url) {
                calls.push(url);
                throw new Error("Stop after observing the page API request.");
            },
        },
        PortalUI: {
            errorMessage: () => "Request observed",
            showStatus() {},
        },
    };

    vm.runInNewContext(source, { document, window, URLSearchParams });
    assert.equal(typeof onReady, "function");
    await onReady();

    assert.deepEqual(calls, ["/api/portal/pages/transcript/?student_code=S1"]);
});

test("testBrowserGlobalIsAReadyToUseApiClient", () => {
    const source = fs.readFileSync(path.join(__dirname, "../portal_api.js"), "utf8");
    const browserGlobal = {
        document: { cookie: "" },
        fetch: async () => jsonResponse({}),
    };

    vm.runInNewContext(source, browserGlobal);

    assert.equal(typeof browserGlobal.PortalApi.login, "function");
    assert.equal(typeof browserGlobal.PortalApi.me, "function");
    assert.equal(typeof browserGlobal.PortalApi.createPortalApi, "function");
});


test("testTuitionClientMethodsUseDocumentedStudentScopedPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-tuition" });
        if (url === "/api/tuition/payments/") return jsonResponse({ payments: [] });
        if (url === "/api/tuition/ledger/") return jsonResponse({ entries: [], invoice_complete: false });
        if (url === "/api/tuition/fee-schedules/" && options.method === "POST") return jsonResponse({ fee_schedule: { id: 4 } }, 201);
        if (url === "/api/tuition/fee-schedules/") return jsonResponse({ fee_schedules: [] });
        if (url === "/api/tuition/fee-schedules/4/approve/") return jsonResponse({ fee_schedule: { id: 4, is_active: true } });
        if (url === "/api/tuition/fee-schedules/4/deactivate/") return jsonResponse({ fee_schedule: { id: 4, is_active: false } });
        if (url === "/api/tuition/offerings/33/quote/") return jsonResponse({ quote: { total: "123.00" } });
        if (url === "/api/tuition/receipts/") return jsonResponse({ receipts: [] });
        if (url === "/api/tuition/refunds/") return jsonResponse({ refunds: [] });
        if (url === "/api/tuition/refunds/review-queue/") return jsonResponse({ refunds: [] });
        if (url === "/api/tuition/refunds/create/") {
            return jsonResponse({ refund: { id: 7 } }, 201);
        }
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });

    await client.payments();
    await client.tuitionLedger();
    await client.feeSchedules();
    await client.createFeeSchedule({
        term_id: 2, educational_level_id: 3, field_id: 4, lesson_type_id: 5,
        theory_unit_rate: "1000.00", practical_unit_rate: "2500.00",
    });
    await client.approveFeeSchedule(4);
    await client.deactivateFeeSchedule(4);
    await client.courseTuitionQuote(33);
    await client.tuitionReceipts();
    await client.refundRequests();
    await client.refundReviewQueue();
    await client.createRefundRequest({ payment_id: 3, amount: "100.00", reason: "اضافه پرداخت" });

    assert.deepEqual(calls.map((call) => call.url), [
        "/api/tuition/payments/",
        "/api/tuition/ledger/",
        "/api/tuition/fee-schedules/",
        "/api/accounts/csrf/",
        "/api/tuition/fee-schedules/",
        "/api/tuition/fee-schedules/4/approve/",
        "/api/tuition/fee-schedules/4/deactivate/",
        "/api/tuition/offerings/33/quote/",
        "/api/tuition/receipts/",
        "/api/tuition/refunds/",
        "/api/tuition/refunds/review-queue/",
        "/api/tuition/refunds/create/",
    ]);
    const createScheduleCall = calls[4];
    assert.equal(createScheduleCall.options.method, "POST");
    assert.equal(createScheduleCall.options.credentials, "same-origin");
    assert.equal(createScheduleCall.options.headers["X-CSRFToken"], "csrf-tuition");
    assert.deepEqual(JSON.parse(createScheduleCall.options.body), {
        term_id: 2, educational_level_id: 3, field_id: 4, lesson_type_id: 5,
        theory_unit_rate: "1000.00", practical_unit_rate: "2500.00",
    });
    const createCall = calls.at(-1);
    assert.equal(createCall.options.method, "POST");
    assert.equal(createCall.options.headers["X-CSRFToken"], "csrf-tuition");
    assert.deepEqual(JSON.parse(createCall.options.body), {
        payment_id: 3, amount: "100.00", reason: "اضافه پرداخت",
    });
});

test("testLoanClientMethodsUseStudentAndReviewerPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-loan" });
        if (url === "/api/tuition/loans/" && options.method === "POST") return jsonResponse({ loan: { id: 12 } }, 201);
        if (url === "/api/tuition/loans/") return jsonResponse({ loans: [] });
        if (url === "/api/tuition/loans/review-queue/") return jsonResponse({ loans: [] });
        if (url === "/api/tuition/loans/12/") return jsonResponse({ loan: { id: 12 } });
        if (url === "/api/tuition/loans/12/review/") return jsonResponse({ loan: { id: 12, status: "approved" } });
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.loanRequests();
    await client.createLoanRequest({ amount: "1000.00", installment_count: 2 });
    await client.loanReviewQueue();
    await client.loanRequest(12);
    await client.reviewLoanRequest(12, { decision: "approved", installments: [] });
    assert.deepEqual(calls.map((call) => call.url), [
        "/api/tuition/loans/", "/api/accounts/csrf/", "/api/tuition/loans/",
        "/api/tuition/loans/review-queue/", "/api/tuition/loans/12/",
        "/api/tuition/loans/12/review/",
    ]);
    assert.equal(calls[2].options.method, "POST");
    assert.equal(calls[2].options.headers["X-CSRFToken"], "csrf-loan");
    assert.equal(calls[5].options.method, "POST");
    assert.throws(() => client.loanRequest(0), { code: "invalid_loan_id" });
});

test("testRemainingAcademicAndCampusTableApisUseDocumentedPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-campus" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.graduationAudits();
    await client.updateGraduationAuditStatus(7, { status_code: "eligible" });
    await client.educationalChangeLogs();
    await client.thesisProgressReports();
    await client.thesisProgressReport(8);
    await client.proposals();
    await client.createProposal({ title: "A", description: "B" });
    await client.proposal(9);
    await client.reviewProposal(9, { status_code: "approved" });
    await client.constants("gender");
    await client.adminConstants();
    await client.createConstant({ category: "sample", code: "x", label: "X" });
    await client.updateConstant(1, { is_active: false });
    await client.roles();
    await client.createRole({ role_name: "auditor" });
    await client.updateRole(2, { is_active: false });
    await client.lessonGroups();
    await client.createLessonGroup({ name: "A" });
    await client.updateLessonGroup(3, { name: "B" });
    await client.deleteLessonGroup(3);
    await client.parkingPasses();
    await client.createParkingPass({ code: "P1" });
    await client.updateParkingPass(4, { charge: 10 });
    await client.onlineClasses();
    await client.createOnlineClass({ title: "Session" });
    await client.updateOnlineClass(5, { title: "Updated" });
    await client.deleteOnlineClass(5);

    assert.ok(calls.some((call) => call.url === "/api/academic_records/graduation-audits/"));
    assert.ok(calls.some((call) => call.url === "/api/academic_records/graduation-audits/7/status/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/academic_records/educational-change-logs/"));
    assert.ok(calls.some((call) => call.url === "/api/academic_records/thesis-progress-reports/8/"));
    assert.ok(calls.some((call) => call.url === "/api/thesis/proposals/"));
    assert.ok(calls.some((call) => call.url === "/api/thesis/proposals/create/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/thesis/proposals/9/"));
    assert.ok(calls.some((call) => call.url === "/api/thesis/proposals/9/review/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/campus_operations/constants/?category=gender"));
    assert.ok(calls.some((call) => call.url === "/api/campus_operations/online-classes/5/delete/" && call.options.method === "DELETE"));
    for (const call of calls.filter((item) => !["GET", "HEAD", "OPTIONS"].includes(item.options.method))) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-campus");
    }
});

test("academic structure and curriculum clients use their documented CRUD routes", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-academic" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });

    await client.faculties({ search: "Engineering" });
    await client.createFaculty({ faculty_name: "Engineering" });
    await client.faculty(1);
    await client.updateFaculty(1, { faculty_name: "Engineering and IT" });
    await client.activateFaculty(1);
    await client.deactivateFaculty(1);
    await client.departments({ faculty_id: 1 });
    await client.createDepartment({ faculty_id: 1 });
    await client.department(2);
    await client.updateDepartment(2, { department_name: "CS" });
    await client.activateDepartment(2);
    await client.deactivateDepartment(2);
    await client.fields({ department_id: 2 });
    await client.createField({ department_id: 2 });
    await client.field(3);
    await client.updateField(3, { field_name: "Software" });
    await client.activateField(3);
    await client.deactivateField(3);
    await client.lessons({ department_id: 2 });
    await client.createLesson({ lesson_code: "CS101" });
    await client.lesson(4);
    await client.updateLesson(4, { title: "Programming" });
    await client.activateLesson(4);
    await client.deactivateLesson(4);
    await client.prerequisites({ lesson_id: 4 });
    await client.createPrerequisite({ lesson_id: 4, prerequisite_lesson_id: 3 });
    await client.prerequisite(5);
    await client.updatePrerequisite(5, { prerequisite_type_id: null });
    await client.updatePrerequisite(5, { lesson_id: 4, prerequisite_lesson_id: 3 }, "PUT");
    await client.deletePrerequisite(5);
    await client.curriculums({ field_id: 1, page: 2 });
    await client.createCurriculum({ field_id: 1, lesson_id: 4 });
    await client.curriculum(6);
    await client.updateCurriculum(6, { recommended_term: 2 });
    await client.activateCurriculum(6);
    await client.deactivateCurriculum(6);

    assert.ok(calls.some((call) => call.url === "/api/academic_structure/faculties/?search=Engineering"));
    assert.ok(calls.some((call) => call.url === "/api/academic_structure/prerequisites/5/update/" && call.options.method === "PUT"));
    assert.ok(calls.some((call) => call.url === "/api/curriculum/?field_id=1&page=2"));
    assert.ok(calls.some((call) => call.url === "/api/curriculum/6/deactivate/" && call.options.method === "POST"));
    for (const call of calls.filter((item) => !["GET", "HEAD", "OPTIONS"].includes(item.options.method))) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-academic");
    }
});

test("communication and system settings clients use documented routes and CSRF", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-comms" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });

    await client.communicationsInbox({ search: "meeting", page: 2, page_size: 10 });
    await client.communicationsOutbox({ page: 1 });
    await client.sendCommunication({ receiver_account_id: 8, subject: "Hello", message_body: "Text" });
    await client.communication(12);
    await client.markCommunicationRead(12);
    await client.markCommunicationUnread(12);
    await client.systemSettings({ search: "page_size", page: 1 });
    await client.createSystemSetting({ setting_key: "page_size", setting_value: "20" });
    await client.systemSetting(4);
    await client.updateSystemSetting(4, { setting_value: "30" });
    await client.updateSystemSetting(4, { setting_value: "25", data_type_id: 1 }, "PUT");

    assert.ok(calls.some((call) => call.url === "/api/communication/inbox/?search=meeting&page=2&page_size=10"));
    assert.ok(calls.some((call) => call.url === "/api/communication/outbox/?page=1"));
    assert.ok(calls.some((call) => call.url === "/api/communication/send/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/communication/12/read/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/system_settings/?search=page_size&page=1"));
    assert.ok(calls.some((call) => call.url === "/api/system_settings/4/update/" && call.options.method === "PUT"));
    for (const call of calls.filter((item) => !["GET", "HEAD", "OPTIONS"].includes(item.options.method))) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-comms");
    }
});

test("notification, student service, and academic report clients use documented routes", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-services" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.notifications(25);
    await client.markNotificationRead(9);
    await client.markAllNotificationsRead();
    await client.studentServiceTypes();
    await client.studentServiceRequests();
    await client.createStudentServiceRequest({ type_code: "certificate", data: "درخواست" });
    await client.studentServiceRequest(7);
    await client.academicSummary();

    assert.ok(calls.some((call) => call.url === "/api/notifications/?limit=25"));
    assert.ok(calls.some((call) => call.url === "/api/notifications/9/read/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/notifications/read-all/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/student_services/types/"));
    assert.ok(calls.some((call) => call.url === "/api/student_services/requests/create/" && call.options.method === "POST"));
    assert.ok(calls.some((call) => call.url === "/api/student_services/requests/7/"));
    assert.ok(calls.some((call) => call.url === "/api/reports/academic-summary/"));
    for (const call of calls.filter((item) => !["GET", "HEAD", "OPTIONS"].includes(item.options.method))) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-services");
    }
});

test("testExamManagementClientMethodsUseProtectedManagementPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-exams" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.managedExams();
    await client.createExam({ offering_id: 1, exam_date: "2026-12-20" });
    await client.updateExam(2, { exam_date: "2026-12-21" });
    await client.deleteExam(2);
    await client.examQuestions(2);
    await client.createExamQuestion(2, { prompt: "Question", question_type: "essay", points: "2" });
    await client.publishExam(2);
    await client.startExamAttempt(2);
    await client.examAttempt(7);
    await client.saveExamAnswer(7, { question_id: 1, answer_text: "Answer" });
    await client.submitExamAttempt(7);
    assert.deepEqual(calls.map((call) => [call.url, call.options.method]), [
        ["/api/online_exam/manage/", "GET"],
        ["/api/accounts/csrf/", "GET"],
        ["/api/online_exam/manage/create/", "POST"],
        ["/api/online_exam/manage/2/", "PATCH"],
        ["/api/online_exam/manage/2/delete/", "DELETE"],
        ["/api/online_exam/manage/2/questions/", "GET"],
        ["/api/online_exam/manage/2/questions/", "POST"],
        ["/api/online_exam/manage/2/publish/", "POST"],
        ["/api/online_exam/2/attempts/start/", "POST"],
        ["/api/online_exam/attempts/7/", "GET"],
        ["/api/online_exam/attempts/7/answers/", "POST"],
        ["/api/online_exam/attempts/7/submit/", "POST"],
    ]);
    for (const call of calls.filter((item) => ["POST", "PATCH", "PUT", "DELETE"].includes(item.options.method))) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-exams");
    }
});

test("testPeopleDirectoryAndRoleAccountMethodsUseAdminApiPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-people" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.peopleDirectory({ search: "Sara", page: 2 });
    await client.personDirectoryDetail(7);
    await client.updatePersonPreferences(7, { is_notification_enabled: false });
    await client.roleAccounts({ person_id: 7 });
    await client.createRoleAccount({ person_id: 7, role_id: 2, username: "sara-student" });
    await client.updateRoleAccount(9, { is_active: false });
    assert.deepEqual(calls.map((call) => [call.url, call.options.method]), [
        ["/api/people/directory/?search=Sara&page=2", "GET"],
        ["/api/people/directory/7/", "GET"],
        ["/api/accounts/csrf/", "GET"],
        ["/api/people/directory/7/", "PATCH"],
        ["/api/accounts/role-accounts/?person_id=7", "GET"],
        ["/api/accounts/role-accounts/create/", "POST"],
        ["/api/accounts/role-accounts/9/", "PATCH"],
    ]);
});

test("testLegacyInternshipCompatibilityClientUsesReadOnlyPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => { calls.push({ url, options }); return jsonResponse({ ok: true }); };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.legacyInternshipRequests();
    await client.legacyInternshipRequest(12);
    assert.deepEqual(calls.map((call) => [call.url, call.options.method]), [
        ["/api/internship/legacy-requests/", "GET"],
        ["/api/internship/legacy-requests/12/", "GET"],
    ]);
});

test("testGradingStaffQueueAndSurveySummaryClientPaths", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => { calls.push({ url, options }); return jsonResponse({ ok: true }); };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.gradeAppealReviewQueue();
    await client.teacherSurveySummary({ offering_id: 22 });
    assert.deepEqual(calls.map((call) => call.url), [
        "/api/grading/appeals/review-queue/",
        "/api/grading/teacher-surveys/summary/?offering_id=22",
    ]);
});

test("testAcademicManagementScopeClientMethodsUseAdminPathsAndCsrf", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-scope" });
        return jsonResponse({ ok: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.academicScopes({ role: "faculty_manager" });
    await client.createAcademicScope({ user_account_id: 3, faculty_id: 2 });
    await client.updateAcademicScope(5, { faculty_id: 4 });
    await client.deleteAcademicScope(5);
    assert.deepEqual(calls.map((call) => [call.url, call.options.method]), [
        ["/api/campus_operations/admin/academic-scopes/?role=faculty_manager", "GET"],
        ["/api/accounts/csrf/", "GET"],
        ["/api/campus_operations/admin/academic-scopes/create/", "POST"],
        ["/api/campus_operations/admin/academic-scopes/5/", "PATCH"],
        ["/api/campus_operations/admin/academic-scopes/5/delete/", "DELETE"],
    ]);
    for (const call of calls.filter((item) => !["GET", "HEAD", "OPTIONS"].includes(item.options.method))) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-scope");
    }
});


test("ticket client methods use authenticated support API paths and CSRF", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-ticket" });
        if (url === "/api/tickets/categories/") return jsonResponse({ categories: [] });
        if (url === "/api/tickets/" && options.method === "GET") return jsonResponse({ tickets: [] });
        return jsonResponse({ ticket: { id: 8 }, reply: { id: 9 } }, options.method === "POST" ? 201 : 200);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.ticketCategories();
    await client.tickets();
    await client.createTicket({ category_id: 2, subject: "موضوع", content: "متن" });
    await client.ticket(8);
    await client.replyToTicket(8, { content: "پاسخ" });
    await client.updateTicketStatus(8, { status_code: "closed" });
    assert.deepEqual(calls.filter((call) => call.url !== "/api/accounts/csrf/").map((call) => [call.url, call.options.method]), [
        ["/api/tickets/categories/", "GET"],
        ["/api/tickets/", "GET"],
        ["/api/tickets/", "POST"],
        ["/api/tickets/8/", "GET"],
        ["/api/tickets/8/replies/", "POST"],
        ["/api/tickets/8/status/", "POST"],
    ]);
    for (const call of calls.filter((item) => item.options.method === "POST")) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-ticket");
    }
});

test("counseling client methods use student and teacher appointment endpoints", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-counseling" });
        return jsonResponse({ appointments: [] });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.counselingTeachers();
    await client.counselingAppointments();
    await client.createCounselingAppointment({ teacher_id: 3, topic: "مشاوره" });
    await client.counselingAppointment(12);
    await client.assignedCounselingAppointments();
    await client.updateCounselingAppointmentStatus(12, { status_code: "completed" });
    assert.deepEqual(calls.filter((call) => call.url !== "/api/accounts/csrf/").map((call) => [call.url, call.options.method]), [
        ["/api/counseling/teachers/", "GET"],
        ["/api/counseling/appointments/", "GET"],
        ["/api/counseling/appointments/create/", "POST"],
        ["/api/counseling/appointments/12/", "GET"],
        ["/api/counseling/appointments/assigned/", "GET"],
        ["/api/counseling/appointments/12/status/", "POST"],
    ]);
    for (const call of calls.filter((item) => item.options.method === "POST")) {
        assert.equal(call.options.headers["X-CSRFToken"], "csrf-counseling");
    }
});

test("academic summary CSV export requests the authenticated download endpoint", async () => {
    const calls = [];
    const downloadResponse = { ok: true, headers: { get: () => 'attachment; filename="academic-summary-RPA-001.csv"' } };
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-report" });
        return downloadResponse;
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    const response = await client.academicSummaryCsv();
    assert.equal(response, downloadResponse);
    assert.equal(calls[0].url, "/api/reports/academic-summary/export.csv");
    assert.equal(calls[0].options.method, "GET");
    assert.equal(calls[0].options.credentials, "same-origin");
    assert.equal(calls[0].options.headers.Accept, "text/csv");
});


test("reviewRequest posts role-scoped decisions to the shared review transition API", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({url, options});
        if (url === "/api/accounts/csrf/") return jsonResponse({csrf_token:"csrf-review"});
        if (url === "/api/requests/grade-appeal/17/review/") return jsonResponse({request:{id:17,status:"in_review"}});
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({fetchImpl, cookieReader:()=>""});
    await client.reviewRequest("grade-appeal",17,{target_status:"in_review"});
    assert.equal(calls[1].options.method,"POST");
    assert.equal(calls[1].options.headers["X-CSRFToken"],"csrf-review");
    assert.deepEqual(JSON.parse(calls[1].options.body),{target_status:"in_review"});
});


test("professor attendance client methods use scoped routes and CSRF", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({url, options});
        if (url === "/api/accounts/csrf/") return jsonResponse({csrf_token:"csrf-professor"});
        if (url === "/api/scheduling/offerings/manage/?page=1&page_size=100&is_active=true") return jsonResponse({offerings:[]});
        if (url === "/api/attendance/offerings/7/students/?session_number=3") return jsonResponse({results:[]});
        if (url === "/api/attendance/enrollments/19/") return jsonResponse({created:true});
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({fetchImpl, cookieReader:()=>""});
    await client.professorOfferings({is_active:"true"});
    await client.offeringStudents(7,3);
    await client.recordAttendance(19,{session_number:3});
    assert.equal(calls[0].options.method || "GET", "GET");
    assert.equal(calls[1].url, "/api/attendance/offerings/7/students/?session_number=3");
    assert.equal(calls[3].options.method, "POST");
    assert.equal(calls[3].options.headers["X-CSRFToken"], "csrf-professor");
    assert.deepEqual(JSON.parse(calls[3].options.body), {session_number:3});
});


test("professor gradebook client methods use assigned offering endpoints", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({url, options});
        if (url === "/api/accounts/csrf/") return jsonResponse({csrf_token:"csrf-grades"});
        if (url === "/api/grading/offerings/12/grades/") return jsonResponse({results:[]});
        if (url === "/api/grading/enrollments/31/grade/") return jsonResponse({grade:{score:"18.00"}});
        if (url === "/api/grading/enrollments/31/grade/finalize/") return jsonResponse({grade:{status:"finalized"}});
        if (url === "/api/grading/enrollments/31/grade/override/") return jsonResponse({grade:{score:"19.00"}});
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({fetchImpl, cookieReader:()=>""});
    await client.offeringGrades(12);
    await client.setGrade(31,{score:18});
    await client.finalizeGrade(31);
    await client.overrideFinalGrade(31,{score:19,reason:"اصلاح با مجوز آموزش"});
    assert.equal(calls[0].url,"/api/grading/offerings/12/grades/");
    assert.equal(calls[2].options.method,"PUT");
    assert.equal(calls[2].options.headers["X-CSRFToken"],"csrf-grades");
    assert.deepEqual(JSON.parse(calls[2].options.body),{score:18});
    assert.equal(calls[3].url,"/api/grading/enrollments/31/grade/finalize/");
    assert.equal(calls[3].options.method,"POST");
    assert.equal(calls[4].url,"/api/grading/enrollments/31/grade/override/");
    assert.equal(calls[4].options.method,"PUT");
});


test("professor exam management uses scoped exam endpoints", async () => {
    const calls=[];
    const fetchImpl=async(url,options={})=>{calls.push({url,options});if(url==="/api/accounts/csrf/")return jsonResponse({csrf_token:"csrf-exam"});if(url==="/api/online_exam/manage/")return jsonResponse({exams:[]});if(url==="/api/online_exam/manage/create/")return jsonResponse({exam:{id:5}},201);if(url==="/api/online_exam/manage/5/")return jsonResponse({exam:{id:5}});if(url==="/api/online_exam/manage/5/delete/")return jsonResponse({deleted:true});if(url==="/api/campus_operations/constants/?category=exam_type")return jsonResponse({constants:[]});throw new Error(`Unexpected request: ${url}`);};
    const client=apiModule().createPortalApi({fetchImpl,cookieReader:()=>""});
    await client.managedExams();await client.constants("exam_type");await client.createExam({offering_id:8,exam_date:"2026-12-20"});await client.updateExam(5,{exam_date:"2026-12-21"});await client.deleteExam(5);
    assert.equal(calls[0].url,"/api/online_exam/manage/");assert.equal(calls[1].url,"/api/campus_operations/constants/?category=exam_type");assert.equal(calls[3].options.method,"POST");assert.equal(calls[4].options.method,"PATCH");assert.equal(calls[5].options.method,"DELETE");
});

test("professor virtual-class management uses the existing scoped online-class API", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({url, options});
        if (url === "/api/accounts/csrf/") return jsonResponse({csrf_token:"csrf-online-class"});
        if (url === "/api/campus_operations/online-classes/") return jsonResponse({online_classes:[]});
        if (url === "/api/campus_operations/online-classes/create/") return jsonResponse({online_class:{id:4}},201);
        if (url === "/api/campus_operations/online-classes/4/") return jsonResponse({online_class:{id:4}});
        if (url === "/api/campus_operations/online-classes/4/delete/") return jsonResponse({deleted:true});
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({fetchImpl, cookieReader:()=>""});
    await client.onlineClasses();
    await client.createOnlineClass({offering_id:8,title:"جلسه آزمایشی"});
    await client.updateOnlineClass(4,{offering_id:8,title:"جلسه اصلاح‌شده"});
    await client.deleteOnlineClass(4);
    assert.equal(calls[0].url,"/api/campus_operations/online-classes/");
    assert.equal(calls[2].options.method,"POST");
    assert.equal(calls[2].options.headers["X-CSRFToken"],"csrf-online-class");
    assert.equal(calls[3].options.method,"PATCH");
    assert.equal(calls[4].options.method,"DELETE");
});

test("professor class announcements call the class-scoped communication endpoint", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({url, options});
        if (url === "/api/accounts/csrf/") return jsonResponse({csrf_token:"csrf-announcement"});
        if (url === "/api/communication/course-offerings/17/send-announcement/") return jsonResponse({sent_count:3},201);
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({fetchImpl, cookieReader:()=>""});
    const result = await client.sendCourseAnnouncement(17,{subject:"اطلاعیه",message_body:"متن"});
    assert.equal(result.sent_count,3);
    assert.equal(calls[1].options.method,"POST");
    assert.equal(calls[1].options.headers["X-CSRFToken"],"csrf-announcement");
    assert.deepEqual(JSON.parse(calls[1].options.body),{subject:"اطلاعیه",message_body:"متن"});
});


test("scheduling management methods use the existing protected term and offering endpoints", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-scheduling" });
        return jsonResponse({ success: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    const term = { term_code: "1405-1", academic_year: "1405-1406" };
    const offering = { lesson_id: 1, term_id: 2, teacher_id: 3, capacity: 20 };
    await client.managedTerms({ is_active: "false" });
    await client.createTerm(term);
    await client.updateTerm(4, term);
    await client.activateTerm(4);
    await client.deactivateTerm(4);
    await client.createOffering(offering);
    await client.updateOffering(5, offering);
    await client.activateOffering(5);
    await client.deactivateOffering(5);
    const byUrl = new Map(calls.map(({ url, options }) => [url, options]));
    assert.equal(byUrl.get("/api/scheduling/terms/?is_active=false").method, "GET");
    assert.equal(byUrl.get("/api/scheduling/terms/create/").method, "POST");
    assert.equal(byUrl.get("/api/scheduling/terms/4/update/").method, "PATCH");
    assert.equal(byUrl.get("/api/scheduling/terms/4/activate/").method, "POST");
    assert.equal(byUrl.get("/api/scheduling/terms/4/deactivate/").method, "POST");
    assert.equal(byUrl.get("/api/scheduling/offerings/create/").method, "POST");
    assert.equal(byUrl.get("/api/scheduling/offerings/5/update/").method, "PATCH");
    assert.equal(byUrl.get("/api/scheduling/offerings/5/activate/").method, "POST");
    assert.equal(byUrl.get("/api/scheduling/offerings/5/deactivate/").method, "POST");
    for (const [url, options] of byUrl) {
        if (url === "/api/accounts/csrf/") continue;
        if (options.method !== "GET") assert.equal(options.headers["X-CSRFToken"], "csrf-scheduling");
    }
});

test("offering editor option sources use the protected classroom and teacher catalogues", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-options" });
        return jsonResponse({ success: true });
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.classrooms({ page: 1, page_size: 100 });
    await client.teachers({ page: 1, page_size: 100 });
    await client.lessons({ page_size: 100 });
    await client.constants("day_of_week");
    assert.deepEqual(calls.map(call => call.url), [
        "/api/classroom/?page=1&page_size=100",
        "/api/people/teachers/?page=1&page_size=100",
        "/api/academic_structure/lessons/?page_size=100",
        "/api/campus_operations/constants/?category=day_of_week",
    ]);
});


test("classroom management methods use the protected CRUD API routes", async () => {
    const calls = [];
    const fetchImpl = async (url, options = {}) => {
        calls.push({ url, options });
        if (url === "/api/accounts/csrf/") return jsonResponse({ csrf_token: "csrf-classroom" });
        if (url === "/api/classroom/?page=1&page_size=100") return jsonResponse({ classrooms: [] });
        if (url === "/api/classroom/create/") return jsonResponse({ classroom: { id: 8 } }, 201);
        if (url === "/api/classroom/8/update/") return jsonResponse({ classroom: { id: 8 } });
        if (url === "/api/classroom/8/delete/") return jsonResponse({ message: "deleted" });
        throw new Error(`Unexpected request: ${url}`);
    };
    const client = apiModule().createPortalApi({ fetchImpl, cookieReader: () => "" });
    await client.classrooms({ page: 1, page_size: 100 });
    await client.createClassroom({ building_name: "Main", room_number: "101", capacity: 30, classroom_type: "lecture" });
    await client.updateClassroom(8, { capacity: 35 });
    await client.deleteClassroom(8);
    assert.deepEqual(calls.filter(({ url }) => url !== "/api/accounts/csrf/").map(({ url, options }) => [url, options.method]), [
        ["/api/classroom/?page=1&page_size=100", "GET"],
        ["/api/classroom/create/", "POST"],
        ["/api/classroom/8/update/", "PATCH"],
        ["/api/classroom/8/delete/", "DELETE"],
    ]);
    for (const { options } of calls.slice(2)) assert.equal(options.headers["X-CSRFToken"], "csrf-classroom");
});
