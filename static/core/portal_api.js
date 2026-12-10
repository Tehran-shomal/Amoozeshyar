/* Same-origin Django API helpers shared by the portal and Node tests. */
(function exposePortalApi(root, factory) {
    const api = factory(root);
    if (typeof module === "object" && module.exports) {
        module.exports = api;
    } else {
        root.PortalApi = Object.assign(api.createPortalApi(), api);
    }
})(typeof globalThis === "undefined" ? this : globalThis, function createApiModule(root) {
    const DAY_CODES = {
        شنبه: "saturday",
        یکشنبه: "sunday",
        دوشنبه: "monday",
        سهشنبه: "tuesday",
        چهارشنبه: "wednesday",
        پنجشنبه: "thursday",
        جمعه: "friday",
    };

    // Convert localized numerals only for comparisons and request IDs.
    function normalizeDigits(value) {
        return String(value ?? "").replace(/[۰-۹٠-٩]/g, (digit) => {
            const code = digit.charCodeAt(0);
            const zero = code >= 0x06f0 ? 0x06f0 : 0x0660;
            return String(code - zero);
        });
    }

    function normalizePersianText(value) {
        return normalizeDigits(value)
            .normalize("NFKC")
            .replace(/[يى]/g, "ی")
            .replace(/ك/g, "ک")
            .replace(/[\u200c\u200f\u200e]/g, "")
            .trim()
            .toLocaleLowerCase("fa-IR");
    }

    function teacherTokens(value) {
        const personName = normalizePersianText(value)
            .split(/[•·]/)
            .pop()
            .trim()
            .replace(/^(?:دکتر|استاد)\s*/u, "")
            .replace(/^(?:گروه)\s*\d*\s*/u, "")
            .replace(/[^\p{L}\p{N}\s]/gu, " ");
        return personName.split(/\s+/u).filter(Boolean);
    }

    function parseSchedule(value) {
        const normalized = normalizePersianText(value).replace(/[–—]/g, "-");
        const match = normalized.match(/^([^\s]+)\s+(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})$/u);
        if (!match) return null;

        const day = DAY_CODES[match[1]];
        if (!day) return null;
        return {
            day,
            start: normalizeTime(match[2]),
            end: normalizeTime(match[3]),
        };
    }

    function normalizeTime(value) {
        const match = normalizeDigits(value).match(/^(\d{1,2}):(\d{2})/);
        if (!match) return "";
        return `${match[1].padStart(2, "0")}:${match[2]}`;
    }

    // Return an offering only when code, group teacher, day, and time identify it uniquely.
    function matchOffering(selection, offerings) {
        if (!selection || !Array.isArray(offerings)) return null;
        const lessonCode = normalizeDigits(selection.lessonCode).replace(/\s+/g, "");
        const selectedTeacher = teacherTokens(selection.groupTitle);
        const selectedSchedule = parseSchedule(selection.schedule);
        if (!lessonCode || !selectedTeacher.length || !selectedSchedule) return null;

        const matches = offerings.filter((offering) => {
            if (normalizeDigits(offering.lesson_code).replace(/\s+/g, "") !== lessonCode) return false;

            const offeredTeacher = new Set(teacherTokens(offering.teacher));
            if (!selectedTeacher.every((token) => offeredTeacher.has(token))) return false;

            const offeredDay = normalizePersianText(offering.day_of_week)
                .replace(/[\s_-]/g, "");
            if (offeredDay !== selectedSchedule.day) return false;
            return normalizeTime(offering.start_time) === selectedSchedule.start
                && normalizeTime(offering.end_time) === selectedSchedule.end;
        });

        return matches.length === 1 ? matches[0] : null;
    }

    async function registerMatchedOffering(api, selection, offerings, payload) {
        const offering = matchOffering(selection, offerings);
        if (!offering || !Number.isInteger(Number(offering.id)) || Number(offering.id) <= 0) {
            return null;
        }
        return api.register(Number(offering.id), payload);
    }

    function parseCookie(cookieString, cookieName) {
        const prefix = `${cookieName}=`;
        const item = String(cookieString || "")
            .split(";")
            .map((cookie) => cookie.trim())
            .find((cookie) => cookie.startsWith(prefix));
        return item ? decodeURIComponent(item.slice(prefix.length)) : "";
    }

    async function responseJson(response) {
        try {
            return await response.json();
        } catch (_error) {
            return {};
        }
    }

    function apiError(payload, status) {
        const detail = payload?.error || {};
        const error = new Error(detail.message || `API request failed (${status})`);
        error.code = detail.code || "api_error";
        error.status = status;
        error.payload = payload;
        return error;
    }

    function createPortalApi({ fetchImpl, cookieReader } = {}) {
        const fetchRequest = fetchImpl || root.fetch.bind(root);
        const readCookie = cookieReader || (() => root.document?.cookie || "");
        let csrfRequest = null;

        function clearCsrf() {
            csrfRequest = null;
        }

        async function csrfToken() {
            if (!csrfRequest) {
                csrfRequest = (async () => {
                    const response = await fetchRequest("/api/accounts/csrf/", {
                        method: "GET",
                        credentials: "same-origin",
                        headers: { Accept: "application/json" },
                    });
                    const payload = await responseJson(response);
                    if (!response.ok) throw apiError(payload, response.status);

                    const token = payload.csrf_token || parseCookie(readCookie(), "csrftoken");
                    if (!token) {
                        const error = new Error("CSRF token was not returned by the server.");
                        error.code = "csrf_token_missing";
                        error.status = response.status;
                        throw error;
                    }
                    return token;
                })().catch((error) => {
                    clearCsrf();
                    throw error;
                });
            }
            return csrfRequest;
        }

        async function request(path, { method = "GET", payload } = {}) {
            const verb = method.toUpperCase();
            const headers = { Accept: "application/json" };
            const options = {
                method: verb,
                credentials: "same-origin",
                headers,
            };
            if (payload !== undefined) {
                headers["Content-Type"] = "application/json";
                options.body = JSON.stringify(payload);
            }
            if (!["GET", "HEAD", "OPTIONS"].includes(verb)) {
                headers["X-CSRFToken"] = await csrfToken();
            }

            const response = await fetchRequest(path, options);
            const data = await responseJson(response);
            if (!response.ok) throw apiError(data, response.status);
            return data;
        }

        return {
            get: (path) => request(path),
            csrfToken,
            login: async (credentials) => {
                const result = await request("/api/accounts/login/", {
                    method: "POST",
                    payload: credentials,
                });
                // Django rotates CSRF on login, so the next write bootstraps the new token.
                clearCsrf();
                return result;
            },
            me: () => request("/api/accounts/me/"),
            mfaStatus: () => request("/api/accounts/mfa/status/"),
            startMfaEnrollment: (password) => request("/api/accounts/mfa/enrollment/start/", { method: "POST", payload: { password } }),
            confirmMfaEnrollment: (code) => request("/api/accounts/mfa/enrollment/confirm/", { method: "POST", payload: { code } }),
            disableMfa: (password) => request("/api/accounts/mfa/disable/", { method: "POST", payload: { password } }),
            logout: async () => {
                const result = await request("/api/accounts/logout/", { method: "POST" });
                clearCsrf();
                return result;
            },
            activeTerm: () => request("/api/scheduling/active-term/"),
            classrooms: (params = {}) => request(`/api/classroom/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createClassroom: (payload) => request("/api/classroom/create/", { method: "POST", payload }),
            updateClassroom: (id, payload) => request(`/api/classroom/${Number(id)}/update/`, { method: "PATCH", payload }),
            deleteClassroom: (id) => request(`/api/classroom/${Number(id)}/delete/`, { method: "DELETE" }),
            teachers: (params = {}) => request(`/api/people/teachers/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            managedTerms: (params = {}) => request(`/api/scheduling/terms/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createTerm: (payload) => request("/api/scheduling/terms/create/", { method: "POST", payload }),
            updateTerm: (id, payload) => request(`/api/scheduling/terms/${Number(id)}/update/`, { method: "PATCH", payload }),
            activateTerm: (id) => request(`/api/scheduling/terms/${Number(id)}/activate/`, { method: "POST" }),
            deactivateTerm: (id) => request(`/api/scheduling/terms/${Number(id)}/deactivate/`, { method: "POST" }),
            createOffering: (payload) => request("/api/scheduling/offerings/create/", { method: "POST", payload }),
            updateOffering: (id, payload) => request(`/api/scheduling/offerings/${Number(id)}/update/`, { method: "PATCH", payload }),
            activateOffering: (id) => request(`/api/scheduling/offerings/${Number(id)}/activate/`, { method: "POST" }),
            deactivateOffering: (id) => request(`/api/scheduling/offerings/${Number(id)}/deactivate/`, { method: "POST" }),
            offeringGrades: (offeringId) => {
                const id = Number(offeringId);
                if (!Number.isInteger(id) || id <= 0) throw new Error("شناسه کلاس معتبر نیست.");
                return request(`/api/grading/offerings/${id}/grades/`);
            },
            setGrade: (enrollmentId, payload) => {
                const id = Number(enrollmentId);
                if (!Number.isInteger(id) || id <= 0) throw new Error("شناسه ثبت‌نام معتبر نیست.");
                return request(`/api/grading/enrollments/${id}/grade/`, { method: "PUT", payload });
            },
            finalizeGrade: (enrollmentId) => {
                const id = Number(enrollmentId);
                if (!Number.isInteger(id) || id <= 0) throw new Error("شناسه ثبت‌نام معتبر نیست.");
                return request(`/api/grading/enrollments/${id}/grade/finalize/`, { method: "POST" });
            },
            overrideFinalGrade: (enrollmentId, payload) => {
                const id = Number(enrollmentId);
                if (!Number.isInteger(id) || id <= 0) throw new Error("شناسه ثبت‌نام معتبر نیست.");
                return request(`/api/grading/enrollments/${id}/grade/override/`, { method: "PUT", payload });
            },
            professorOfferings: (params = {}) => {
                const query = new URLSearchParams({ page: "1", page_size: "100", ...params });
                return request(`/api/scheduling/offerings/manage/?${query}`);
            },
            offeringStudents: (offeringId, sessionNumber) => {
                const id = Number(offeringId);
                if (!Number.isInteger(id) || id <= 0) throw new Error("شناسه کلاس معتبر نیست.");
                const query = sessionNumber ? `?session_number=${encodeURIComponent(String(sessionNumber))}` : "";
                return request(`/api/attendance/offerings/${id}/students/${query}`);
            },
            recordAttendance: (enrollmentId, payload) => {
                const id = Number(enrollmentId);
                if (!Number.isInteger(id) || id <= 0) throw new Error("شناسه ثبت‌نام معتبر نیست.");
                return request(`/api/attendance/enrollments/${id}/`, { method: "POST", payload });
            },
            offerings: (termCode) => {
                const query = termCode
                    ? `?term=${encodeURIComponent(String(termCode))}`
                    : "";
                return request(`/api/scheduling/offerings/${query}`);
            },
            notifications: (limit = 50) => request(`/api/notifications/?${new URLSearchParams({ limit: String(limit) })}`),
            markNotificationRead: (notificationId) => request(`/api/notifications/${Number(notificationId)}/read/`, { method: "POST" }),
            markAllNotificationsRead: () => request("/api/notifications/read-all/", { method: "POST" }),
            studentServiceTypes: () => request("/api/student_services/types/"),
            studentServiceRequests: () => request("/api/student_services/requests/"),
            createStudentServiceRequest: (payload) => request("/api/student_services/requests/create/", { method: "POST", payload }),
            studentServiceRequest: (requestId) => request(`/api/student_services/requests/${Number(requestId)}/`),
            academicSummary: () => request("/api/reports/academic-summary/"),
            academicSummaryCsv: async () => {
                const response = await fetchRequest("/api/reports/academic-summary/export.csv", {
                    method: "GET",
                    credentials: "same-origin",
                    headers: { Accept: "text/csv" },
                });
                if (!response.ok) {
                    const payload = await responseJson(response);
                    throw apiError(payload, response.status);
                }
                return response;
            },
            portalPage: (url) => request(url),
            submitPage: (url, payload) => request(url, { method: "POST", payload }),
            transferRequests: () => request("/api/requests/transfers/"),
            createTransferRequest: (payload) => request("/api/requests/transfers/", {
                method: "POST", payload,
            }),
            transferRequest: (requestId) => {
                const id = Number(requestId);
                if (!Number.isInteger(id) || id <= 0) {
                    const error = new Error("A valid transfer request ID is required.");
                    error.code = "invalid_request_id";
                    error.status = 400;
                    throw error;
                }
                return request(`/api/requests/transfers/${id}/`);
            },
            creditTransferRequests: () => request("/api/requests/credit-transfers/"),
            createCreditTransferRequest: (payload) => request("/api/requests/credit-transfers/", {
                method: "POST", payload,
            }),
            reviewRequest: (requestType, requestId, payload) => request(`/api/requests/${encodeURIComponent(requestType)}/${Number(requestId)}/review/`, { method: "POST", payload }),
            creditTransferRequest: (requestId) => {
                const id = Number(requestId);
                if (!Number.isInteger(id) || id <= 0) {
                    const error = new Error("A valid credit transfer request ID is required.");
                    error.code = "invalid_request_id";
                    error.status = 400;
                    throw error;
                }
                return request(`/api/requests/credit-transfers/${id}/`);
            },
            graduationAudits: () => request("/api/academic_records/graduation-audits/"),
            createGraduationAudit: (payload) => request("/api/academic_records/graduation-audits/create/", { method: "POST", payload }),
            updateGraduationAuditStatus: (auditId, payload) => request(`/api/academic_records/graduation-audits/${Number(auditId)}/status/`, { method: "POST", payload }),
            educationalChangeLogs: () => request("/api/academic_records/educational-change-logs/"),
            createEducationalChangeLog: (payload) => request("/api/academic_records/educational-change-logs/create/", { method: "POST", payload }),
            thesisProgressReports: () => request("/api/academic_records/thesis-progress-reports/"),
            createThesisProgressReport: (payload) => request("/api/academic_records/thesis-progress-reports/create/", { method: "POST", payload }),
            reviewThesisProgressReport: (id, payload) => request(`/api/academic_records/thesis-progress-reports/${Number(id)}/review/`, { method: "POST", payload }),
            thesisProgressReport: (reportId) => request(`/api/academic_records/thesis-progress-reports/${Number(reportId)}/`),
            proposals: () => request("/api/thesis/proposals/"),
            createProposal: (payload) => request("/api/thesis/proposals/create/", { method: "POST", payload }),
            proposal: (proposalId) => request(`/api/thesis/proposals/${Number(proposalId)}/`),
            reviewProposal: (proposalId, payload) => request(`/api/thesis/proposals/${Number(proposalId)}/review/`, { method: "POST", payload }),
            faculties: (params = {}) => request(`/api/academic_structure/faculties/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createFaculty: (payload) => request("/api/academic_structure/faculties/create/", { method: "POST", payload }),
            faculty: (id) => request(`/api/academic_structure/faculties/${Number(id)}/`),
            updateFaculty: (id, payload) => request(`/api/academic_structure/faculties/${Number(id)}/update/`, { method: "PATCH", payload }),
            activateFaculty: (id) => request(`/api/academic_structure/faculties/${Number(id)}/activate/`, { method: "POST" }),
            deactivateFaculty: (id) => request(`/api/academic_structure/faculties/${Number(id)}/deactivate/`, { method: "POST" }),
            departments: (params = {}) => request(`/api/academic_structure/departments/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createDepartment: (payload) => request("/api/academic_structure/departments/create/", { method: "POST", payload }),
            department: (id) => request(`/api/academic_structure/departments/${Number(id)}/`),
            updateDepartment: (id, payload) => request(`/api/academic_structure/departments/${Number(id)}/update/`, { method: "PATCH", payload }),
            activateDepartment: (id) => request(`/api/academic_structure/departments/${Number(id)}/activate/`, { method: "POST" }),
            deactivateDepartment: (id) => request(`/api/academic_structure/departments/${Number(id)}/deactivate/`, { method: "POST" }),
            fields: (params = {}) => request(`/api/academic_structure/fields/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createField: (payload) => request("/api/academic_structure/fields/create/", { method: "POST", payload }),
            field: (id) => request(`/api/academic_structure/fields/${Number(id)}/`),
            updateField: (id, payload) => request(`/api/academic_structure/fields/${Number(id)}/update/`, { method: "PATCH", payload }),
            activateField: (id) => request(`/api/academic_structure/fields/${Number(id)}/activate/`, { method: "POST" }),
            deactivateField: (id) => request(`/api/academic_structure/fields/${Number(id)}/deactivate/`, { method: "POST" }),
            lessons: (params = {}) => request(`/api/academic_structure/lessons/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createLesson: (payload) => request("/api/academic_structure/lessons/create/", { method: "POST", payload }),
            lesson: (id) => request(`/api/academic_structure/lessons/${Number(id)}/`),
            updateLesson: (id, payload) => request(`/api/academic_structure/lessons/${Number(id)}/update/`, { method: "PATCH", payload }),
            activateLesson: (id) => request(`/api/academic_structure/lessons/${Number(id)}/activate/`, { method: "POST" }),
            deactivateLesson: (id) => request(`/api/academic_structure/lessons/${Number(id)}/deactivate/`, { method: "POST" }),
            prerequisites: (params = {}) => request(`/api/academic_structure/prerequisites/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createPrerequisite: (payload) => request("/api/academic_structure/prerequisites/create/", { method: "POST", payload }),
            prerequisite: (id) => request(`/api/academic_structure/prerequisites/${Number(id)}/`),
            updatePrerequisite: (id, payload, method = "PATCH") => request(`/api/academic_structure/prerequisites/${Number(id)}/update/`, { method, payload }),
            deletePrerequisite: (id) => request(`/api/academic_structure/prerequisites/${Number(id)}/delete/`, { method: "DELETE" }),
            curriculums: (params = {}) => request(`/api/curriculum/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createCurriculum: (payload) => request("/api/curriculum/create/", { method: "POST", payload }),
            curriculum: (id) => request(`/api/curriculum/${Number(id)}/`),
            updateCurriculum: (id, payload, method = "PATCH") => request(`/api/curriculum/${Number(id)}/update/`, { method, payload }),
            activateCurriculum: (id) => request(`/api/curriculum/${Number(id)}/activate/`, { method: "POST" }),
            deactivateCurriculum: (id) => request(`/api/curriculum/${Number(id)}/deactivate/`, { method: "POST" }),
            academicScopes: (params = {}) => request(`/api/campus_operations/admin/academic-scopes/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createAcademicScope: (payload) => request("/api/campus_operations/admin/academic-scopes/create/", { method: "POST", payload }),
            updateAcademicScope: (id, payload) => request(`/api/campus_operations/admin/academic-scopes/${Number(id)}/`, { method: "PATCH", payload }),
            deleteAcademicScope: (id) => request(`/api/campus_operations/admin/academic-scopes/${Number(id)}/delete/`, { method: "DELETE" }),
            constants: (category) => request(`/api/campus_operations/constants/${category ? `?category=${encodeURIComponent(category)}` : ""}`),
            adminConstants: (category) => request(`/api/campus_operations/admin/constants/${category ? `?category=${encodeURIComponent(category)}` : ""}`),
            createConstant: (payload) => request("/api/campus_operations/admin/constants/create/", { method: "POST", payload }),
            updateConstant: (id, payload) => request(`/api/campus_operations/admin/constants/${Number(id)}/`, { method: "PATCH", payload }),
            roles: () => request("/api/campus_operations/admin/roles/"),
            createRole: (payload) => request("/api/campus_operations/admin/roles/create/", { method: "POST", payload }),
            updateRole: (id, payload) => request(`/api/campus_operations/admin/roles/${Number(id)}/`, { method: "PATCH", payload }),
            lessonGroups: () => request("/api/campus_operations/lesson-groups/"),
            createLessonGroup: (payload) => request("/api/campus_operations/lesson-groups/create/", { method: "POST", payload }),
            updateLessonGroup: (id, payload) => request(`/api/campus_operations/lesson-groups/${Number(id)}/`, { method: "PATCH", payload }),
            deleteLessonGroup: (id) => request(`/api/campus_operations/lesson-groups/${Number(id)}/delete/`, { method: "DELETE" }),
            parkingPasses: () => request("/api/campus_operations/parking-passes/"),
            createParkingPass: (payload) => request("/api/campus_operations/parking-passes/create/", { method: "POST", payload }),
            updateParkingPass: (id, payload) => request(`/api/campus_operations/parking-passes/${Number(id)}/`, { method: "PATCH", payload }),
            onlineClasses: () => request("/api/campus_operations/online-classes/"),
            createOnlineClass: (payload) => request("/api/campus_operations/online-classes/create/", { method: "POST", payload }),
            updateOnlineClass: (id, payload) => request(`/api/campus_operations/online-classes/${Number(id)}/`, { method: "PATCH", payload }),
            deleteOnlineClass: (id) => request(`/api/campus_operations/online-classes/${Number(id)}/delete/`, { method: "DELETE" }),
            peopleDirectory: (params = {}) => request(`/api/people/directory/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            personDirectoryDetail: (id) => request(`/api/people/directory/${Number(id)}/`),
            updatePersonPreferences: (id, payload) => request(`/api/people/directory/${Number(id)}/`, { method: "PATCH", payload }),
            roleAccounts: (params = {}) => request(`/api/accounts/role-accounts/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createRoleAccount: (payload) => request("/api/accounts/role-accounts/create/", { method: "POST", payload }),
            updateRoleAccount: (id, payload) => request(`/api/accounts/role-accounts/${Number(id)}/`, { method: "PATCH", payload }),
            legacyInternshipRequests: () => request("/api/internship/legacy-requests/"),
            legacyInternshipRequest: (id) => request(`/api/internship/legacy-requests/${Number(id)}/`),
            gradeAppealReviewQueue: () => request("/api/grading/appeals/review-queue/"),
            teacherSurveySummary: (params = {}) => request(`/api/grading/teacher-surveys/summary/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            managedExams: () => request("/api/online_exam/manage/"),
            createExam: (payload) => request("/api/online_exam/manage/create/", { method: "POST", payload }),
            updateExam: (id, payload) => request(`/api/online_exam/manage/${Number(id)}/`, { method: "PATCH", payload }),
            deleteExam: (id) => request(`/api/online_exam/manage/${Number(id)}/delete/`, { method: "DELETE" }),
            examQuestions: (id) => request(`/api/online_exam/manage/${Number(id)}/questions/`),
            createExamQuestion: (id, payload) => request(`/api/online_exam/manage/${Number(id)}/questions/`, { method: "POST", payload }),
            publishExam: (id) => request(`/api/online_exam/manage/${Number(id)}/publish/`, { method: "POST" }),
            examAttempts: (id) => request(`/api/online_exam/manage/${Number(id)}/attempts/`),
            gradeExamAttempt: (id, grades) => request(`/api/online_exam/attempts/${Number(id)}/grade/`, { method: "POST", payload: { grades } }),
            startExamAttempt: (id) => request(`/api/online_exam/${Number(id)}/attempts/start/`, { method: "POST" }),
            examAttempt: (id) => request(`/api/online_exam/attempts/${Number(id)}/`),
            saveExamAnswer: (id, payload) => request(`/api/online_exam/attempts/${Number(id)}/answers/`, { method: "POST", payload }),
            submitExamAttempt: (id) => request(`/api/online_exam/attempts/${Number(id)}/submit/`, { method: "POST" }),
            payments: () => request("/api/tuition/payments/"),
            tuitionLedger: () => request("/api/tuition/ledger/"),
            feeSchedules: () => request("/api/tuition/fee-schedules/"),
            createFeeSchedule: (payload) => request("/api/tuition/fee-schedules/", { method: "POST", payload }),
            approveFeeSchedule: (id) => request(`/api/tuition/fee-schedules/${Number(id)}/approve/`, { method: "POST" }),
            deactivateFeeSchedule: (id) => request(`/api/tuition/fee-schedules/${Number(id)}/deactivate/`, { method: "POST" }),
            courseTuitionQuote: (offeringId) => request(`/api/tuition/offerings/${Number(offeringId)}/quote/`),
            enrollmentTuitionQuote: (params = {}) => request(`/api/tuition/enrollments/quote/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            tuitionReceipts: () => request("/api/tuition/receipts/"),
            refundRequests: () => request("/api/tuition/refunds/"),
            refundReviewQueue: () => request("/api/tuition/refunds/review-queue/"),
            managementPaymentDetail: (id) => request(`/api/tuition/management/payments/${Number(id)}/`),
            createRefundRequest: (payload) => request("/api/tuition/refunds/create/", {
                method: "POST", payload,
            }),
            loanRequests: () => request("/api/tuition/loans/"),
            createLoanRequest: (payload) => request("/api/tuition/loans/", {
                method: "POST", payload,
            }),
            loanReviewQueue: () => request("/api/tuition/loans/review-queue/"),
            loanRequest: (loanId) => {
                const id = Number(loanId);
                if (!Number.isInteger(id) || id <= 0) {
                    const error = new Error("A valid loan request ID is required.");
                    error.code = "invalid_loan_id";
                    error.status = 400;
                    throw error;
                }
                return request(`/api/tuition/loans/${id}/`);
            },
            reviewLoanRequest: (loanId, payload) => {
                const id = Number(loanId);
                if (!Number.isInteger(id) || id <= 0) {
                    const error = new Error("A valid loan request ID is required.");
                    error.code = "invalid_loan_id";
                    error.status = 400;
                    throw error;
                }
                return request(`/api/tuition/loans/${id}/review/`, { method: "POST", payload });
            },
            counselingTeachers: () => request("/api/counseling/teachers/"),
            counselingAppointments: () => request("/api/counseling/appointments/"),
            createCounselingAppointment: (payload) => request("/api/counseling/appointments/create/", { method: "POST", payload }),
            counselingAppointment: (id) => request(`/api/counseling/appointments/${Number(id)}/`),
            assignedCounselingAppointments: () => request("/api/counseling/appointments/assigned/"),
            updateCounselingAppointmentStatus: (id, payload) => request(`/api/counseling/appointments/${Number(id)}/status/`, { method: "POST", payload }),
            ticketCategories: () => request("/api/tickets/categories/"),
            tickets: () => request("/api/tickets/"),
            createTicket: (payload) => request("/api/tickets/", { method: "POST", payload }),
            ticket: (id) => request(`/api/tickets/${Number(id)}/`),
            replyToTicket: (id, payload) => request(`/api/tickets/${Number(id)}/replies/`, { method: "POST", payload }),
            updateTicketStatus: (id, payload) => request(`/api/tickets/${Number(id)}/status/`, { method: "POST", payload }),
            communicationsInbox: (params = {}) => request(`/api/communication/inbox/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            communicationsOutbox: (params = {}) => request(`/api/communication/outbox/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            sendCommunication: (payload) => request("/api/communication/send/", { method: "POST", payload }),
            sendCourseAnnouncement: (offeringId, payload) => request(`/api/communication/course-offerings/${Number(offeringId)}/send-announcement/`, { method: "POST", payload }),
            communication: (id) => request(`/api/communication/${Number(id)}/`),
            markCommunicationRead: (id) => request(`/api/communication/${Number(id)}/read/`, { method: "POST" }),
            markCommunicationUnread: (id) => request(`/api/communication/${Number(id)}/unread/`, { method: "POST" }),
            systemSettings: (params = {}) => request(`/api/system_settings/${params && Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
            createSystemSetting: (payload) => request("/api/system_settings/create/", { method: "POST", payload }),
            systemSetting: (id) => request(`/api/system_settings/${Number(id)}/`),
            updateSystemSetting: (id, payload, method = "PATCH") => request(`/api/system_settings/${Number(id)}/update/`, { method, payload }),
            enrollments: () => request("/api/enrollment/"),
            register: (offeringId, payload = {}) => {
                const id = Number(offeringId);
                if (!Number.isInteger(id) || id <= 0) {
                    const error = new Error("A valid offering ID is required.");
                    error.code = "invalid_offering_id";
                    error.status = 400;
                    throw error;
                }
                return request(`/api/enrollment/register/${id}/`, {
                    method: "POST",
                    payload,
                });
            },
            drop: (enrollmentId, payload = {}) => {
                const id = Number(enrollmentId);
                if (!Number.isInteger(id) || id <= 0) {
                    const error = new Error("A valid enrollment ID is required.");
                    error.code = "invalid_enrollment_id";
                    error.status = 400;
                    return Promise.reject(error);
                }
                return request(`/api/enrollment/drop/${id}/`, {
                    method: "POST",
                    payload,
                });
            },
        };
    }

    return {
        createPortalApi,
        normalizeDigits,
        matchOffering,
        registerMatchedOffering,
    };
});
