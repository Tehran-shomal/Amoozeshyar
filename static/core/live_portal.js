/* پوستهٔ مشترک: منو، جستجو، خروج و پیام خطا. منطق هر گروه در پوشهٔ خودش است. */
window.PortalUI = {
    errorMessage(error) {
        const messages = {
            invalid_credentials: "نام کاربری یا گذرواژه نادرست است.",
            account_locked: "حساب به‌علت تلاش‌های ناموفق موقتاً قفل شده است.",
            account_inactive: "حساب غیرفعال است.",
            authentication_required: "نشست پایان یافته است؛ دوباره وارد شوید.",
            permission_denied: "حساب شما اجازهٔ انجام این عملیات را ندارد.",
            page_not_found: "صفحهٔ درخواستی پیدا نشد.",
            page_data_not_found: "اطلاعات این صفحه پیدا نشد.",
            term_not_found: "نیمسال انتخاب‌شده پیدا نشد.",
            database_unavailable: "پایگاه داده در دسترس نیست.",
            invalid_form_payload: "اطلاعات فرم معتبر نیست.",
            validation_error: "فرم را بررسی و خطاها را اصلاح کنید.",
            student_profile_not_found: "پروندهٔ دانشجویی پیدا نشد.",
            student_profile_ambiguous: "ابتدا پروندهٔ دانشجویی را انتخاب کنید.",
            registration_window_closed: "بازهٔ انتخاب واحد باز نیست.",
            drop_window_closed: "بازهٔ حذف درس باز نیست.",
            tuition_debt: "بدهی شهریه مانع انتخاب واحد است.",
            offering_full: "ظرفیت درس تکمیل شده است.",
            credit_limit_exceeded: "انتخاب این درس از سقف مجاز واحد بیشتر است.",
            schedule_conflict: "زمان درس با برنامهٔ شما تداخل دارد.",
            prerequisite_not_met: "پیش‌نیاز درس گذرانده نشده است.",
            term_not_active: "این نیمسال فعال نیست.",
            student_not_eligible: "وضعیت تحصیلی اجازهٔ انتخاب واحد نمی‌دهد.",
            enrollment_not_owned: "این ثبت‌نام متعلق به شما نیست."
        };
        return messages[error?.code] || (error instanceof TypeError
            ? "ارتباط با سامانه برقرار نشد؛ دوباره تلاش کنید."
            : "عملیات انجام نشد. " + (error?.message || "دوباره تلاش کنید."));
    },
    showStatus(message, selector = "[data-api-status]") {
        const node = document.querySelector(selector);
        if (!node) return;
        (node.querySelector("p") || node).textContent = message;
        node.hidden = false;
        node.scrollIntoView({block: "nearest", behavior: "smooth"});
    },
    profile() {
        return JSON.parse(document.getElementById("api-profile")?.textContent || "{}");
    }
};
function pageApiUrl(shell) {
    return shell.dataset.pageApiUrl + window.location.search;
}

function formPayload(form) {
    const payload = {};
    for (const [name, value] of new FormData(form).entries()) {
        if (name === "csrfmiddlewaretoken") continue;
        if (value instanceof File) continue;
        if (Object.prototype.hasOwnProperty.call(payload, name)) {
            payload[name] = Array.isArray(payload[name]) ? [...payload[name], value] : [payload[name], value];
        } else {
            payload[name] = value;
        }
    }
    return payload;
}

function enforcePortalChromeSingleton(root = document) {
    // Sidebar and topbar are shared portal chrome: only one of each may exist.
    const uniqueElements = ["#portal-sidebar", ".topbar"];
    uniqueElements.forEach(selector => {
        const elements = root.querySelectorAll(selector);
        elements.forEach((element, index) => {
            if (index > 0) element.remove();
        });
    });
}

function replacePortalShell(html) {
    const parsed = new DOMParser().parseFromString(html, "text/html");
    const currentShells = document.querySelectorAll(".portal-shell");
    const currentShell = currentShells[0];
    const nextShell = parsed.querySelector(".portal-shell");
    if (!currentShell || !nextShell) throw new Error("The page API did not return a portal shell.");

    // Remove any stale duplicate shell before swapping in the authoritative API shell.
    currentShells.forEach((shell, index) => {
        if (index > 0) shell.remove();
    });
    const importedShell = document.importNode(nextShell, true);
    enforcePortalChromeSingleton(importedShell);
    currentShell.replaceWith(importedShell);
    enforcePortalChromeSingleton(document);

    const currentProfile = document.getElementById("api-profile");
    const nextProfile = parsed.getElementById("api-profile");
    if (currentProfile && nextProfile) {
        currentProfile.replaceWith(document.importNode(nextProfile, true));
    }
    document.body.className = parsed.body.className;
    document.title = parsed.title;
    document.dispatchEvent(new CustomEvent("portal:content-loaded", {
        detail: { page: importedShell.dataset.portalPage },
    }));
    return importedShell;
}

function showLoadFailure(shell, error) {
    shell.dataset.portalLoading = "false";
    shell.setAttribute("aria-busy", "false");
    shell.querySelector("[data-page-loading]")?.remove();
    if (error.code === "authentication_required") {
        window.location.assign("/login/");
        return;
    }
    window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
}

function renderOfferings(shell, offerings, term = null) {
    const table = shell.querySelector("[data-offerings-api-table]");
    const body = table?.querySelector("tbody");
    if (!body) return;

    const fragment = document.createDocumentFragment();
    const dayLabels = {
        saturday: "شنبه", sunday: "یکشنبه", monday: "دوشنبه", tuesday: "سه‌شنبه",
        wednesday: "چهارشنبه", thursday: "پنجشنبه", friday: "جمعه",
    };
    for (const offering of offerings) {
        const row = document.createElement("tr");
        const day = dayLabels[String(offering.day_of_week || "").toLowerCase()] || "";
        const start = String(offering.start_time || "").slice(0, 5);
        const end = String(offering.end_time || "").slice(0, 5);
        const units = Number(offering.total_units || 0);
        const cells = [
            offering.lesson_code,
            offering.title,
            offering.teacher,
            units,
            `${day} ${start}–${end}`.trim(),
            offering.remaining_capacity,
        ];
        for (const value of cells) {
            const cell = document.createElement("td");
            cell.textContent = value == null ? "—" : String(value);
            row.append(cell);
        }
        const actionCell = document.createElement("td");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "table-action";
        button.dataset.enrollmentAction = "register";
        button.dataset.recordId = String(offering.id);
        const hasSeats = Number(offering.remaining_capacity) > 0;
        const selectedTermIsActive = Boolean(term && Number(term.id) === Number(offering.term_id));
        const registrationOpen = selectedTermIsActive && Boolean(term.registration_open || term.add_drop_open);
        button.disabled = !hasSeats || !registrationOpen;
        button.textContent = !hasSeats ? "ظرفیت تکمیل" : registrationOpen ? "انتخاب درس" : "ثبت‌نام غیرفعال";
        if (!hasSeats) button.title = "ظرفیت این گروه درسی تکمیل شده است.";
        else if (!registrationOpen) button.title = "ثبت‌نام برای این نیمسال در حال حاضر باز نیست.";
        actionCell.append(button);
        row.append(actionCell);
        fragment.append(row);
    }

    if (!offerings.length) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");
        cell.colSpan = 7;
        cell.className = "empty-state";
        cell.textContent = "برای این نیمسال درسی ارائه نشده است.";
        row.append(cell);
        fragment.append(row);
    }
    body.replaceChildren(fragment);
}

async function loadActiveTerm(shell) {
    try {
        const { term } = await window.PortalApi.activeTerm();
        if (!term) return;
        shell.dataset.activeTermCode = term.term_code;
        const button = shell.querySelector("[data-term-dialog-open]");
        if (button) button.title = `نیمسال فعال: ${term.term_code}`;
    } catch (error) {
        window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
    }
}

async function loadCourseOfferings(shell) {
    const table = shell.querySelector("[data-offerings-api-table]");
    if (!table) return;
    const selectedTerm = shell.dataset.selectedTermCode || new URLSearchParams(window.location.search).get("term");
    try {
        const [payload, activeTermPayload] = await Promise.all([
            window.PortalApi.offerings(selectedTerm || undefined),
            window.PortalApi.activeTerm(),
        ]);
        renderOfferings(shell, payload.offerings || [], activeTermPayload.term || null);
    } catch (error) {
        window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
    }
}

function formatTuitionQuoteMoney(value) {
    const amount = Number(value);
    if (!Number.isFinite(amount)) return "—";
    return `${amount.toLocaleString("fa-IR", {maximumFractionDigits: 0})} ریال`;
}

function renderEnrollmentTuitionQuote(host, payload) {
    const state = host.querySelector("[data-quote-state]");
    const content = host.querySelector("[data-quote-content]");
    const retry = host.querySelector("[data-quote-retry]");
    if (!state || !content || !retry) return;

    content.replaceChildren();
    retry.hidden = true;
    const make = (tag, className, value) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (value !== undefined) node.textContent = value;
        return node;
    };
    if (payload.status === "empty" || !payload.enrollments?.length) {
        state.textContent = "برای محاسبه، انتخاب‌واحد فعال وجود ندارد.";
        content.hidden = true;
        return;
    }

    const incomplete = payload.status === "rates_unavailable";
    state.textContent = incomplete
        ? "برای یک یا چند درس، تعرفهٔ مصوب و فعال در سامانه تعریف نشده است؛ جمع آن نیمسال قابل اعلام نیست."
        : "تعرفه‌های مصوب برای همهٔ درس‌های انتخاب‌شده در دسترس است.";
    state.classList.toggle("is-warning", incomplete);

    const list = make("div", "finance-quote-course-list");
    for (const item of payload.enrollments) {
        const row = make("article", "finance-quote-course");
        const heading = make("div", "finance-quote-course__heading");
        heading.append(
            make("strong", "", item.lesson_title || "درس بدون عنوان"),
            make("span", "", item.lesson_code || "")
        );
        const amount = item.status === "ready" && item.quote
            ? formatTuitionQuoteMoney(item.quote.total)
            : "تعرفه تعریف نشده؛ مبلغ نامشخص";
        row.append(heading, make("p", "finance-quote-course__term", `نیمسال ${item.term_code || "—"}`), make("strong", "finance-quote-course__amount", amount));
        list.append(row);
    }
    content.append(list);

    const totals = make("div", "finance-quote-totals");
    for (const item of payload.totals_by_term || []) {
        const row = make("div", "finance-quote-total");
        row.append(
            make("span", "", `جمع شهریهٔ نیمسال ${item.term_code} · ${item.course_count} درس`),
            make("strong", "", item.status === "ready" && item.total !== null
                ? formatTuitionQuoteMoney(item.total)
                : "نامشخص؛ تعرفهٔ یک یا چند درس موجود نیست")
        );
        totals.append(row);
    }
    content.append(totals);
    content.hidden = false;
}

async function loadEnrollmentTuitionQuote(shell) {
    const host = shell.querySelector("[data-enrollment-tuition-quote]");
    if (!host) return;
    const state = host.querySelector("[data-quote-state]");
    const content = host.querySelector("[data-quote-content]");
    const retry = host.querySelector("[data-quote-retry]");
    host.setAttribute("aria-busy", "true");
    state.textContent = "در حال دریافت پیش‌نمایش شهریه…";
    state.classList.remove("is-warning", "is-error");
    retry.hidden = true;
    try {
        const term = new URLSearchParams(window.location.search).get("term") || shell.dataset.selectedTermCode;
        const payload = await window.PortalApi.enrollmentTuitionQuote(term ? {term} : {});
        renderEnrollmentTuitionQuote(host, payload);
    } catch (error) {
        content.hidden = true;
        state.textContent = window.PortalUI.errorMessage(error);
        state.classList.add("is-error");
        retry.hidden = false;
    } finally {
        host.setAttribute("aria-busy", "false");
    }
}

function bindPortalShell(shell) {
    const closeSidebar = () => {
        document.body.classList.remove("sidebar-open");
        shell.querySelector("[data-menu-toggle]")?.setAttribute("aria-expanded", "false");
    };
    shell.querySelector("[data-menu-toggle]")?.addEventListener("click", event => {
        const open = document.body.classList.toggle("sidebar-open");
        event.currentTarget.setAttribute("aria-expanded", String(open));
    });
    shell.querySelector("[data-sidebar-close]")?.addEventListener("click", closeSidebar);

    const dialog = shell.querySelector("[data-term-dialog]");
    shell.querySelector("[data-term-dialog-open]")?.addEventListener("click", () => dialog?.showModal?.());
    shell.querySelector("[data-term-dialog-close]")?.addEventListener("click", () => dialog?.close());
    dialog?.addEventListener("click", event => { if (event.target === dialog) dialog.close(); });

    shell.querySelector("[data-quote-retry]")?.addEventListener("click", () => void loadEnrollmentTuitionQuote(shell));
    shell.querySelectorAll("[data-table-search]").forEach(input => input.addEventListener("input", () => {
        input.closest(".panel")?.querySelectorAll("tbody tr").forEach(row => {
            row.hidden = !row.textContent.toLocaleLowerCase().includes(input.value.trim().toLocaleLowerCase());
        });
    }));
    shell.querySelector("[data-global-search]")?.addEventListener("input", event => {
        const needle = event.target.value.trim().toLocaleLowerCase();
        shell.querySelectorAll(".sidebar-nav .nav-link").forEach(link => {
            link.hidden = !link.textContent.toLocaleLowerCase().includes(needle);
        });
        shell.querySelectorAll(".nav-group").forEach(group => {
            group.hidden = ![...group.querySelectorAll(".nav-link")].some(link => !link.hidden);
            if (needle && !group.hidden) group.open = true;
        });
    });
    shell.querySelectorAll("[data-print]").forEach(button => button.addEventListener("click", () => window.print()));
    if (shell.querySelector("[data-communications-center]")) {
        void loadCommunications(shell, "inbox", 1, "");
        const search = shell.querySelector("[data-communications-search]");
        let searchTimer = null;
        search?.addEventListener("input", () => {
            window.clearTimeout(searchTimer);
            searchTimer = window.setTimeout(() => {
                void loadCommunications(shell, shell.dataset.communicationFolder || "inbox", 1, search.value.trim());
            }, 250);
        });
    }
    if (shell.querySelector("[data-notifications-center]")) void loadNotifications(shell);

    shell.addEventListener("click", async event => {
        const markAllButton = event.target.closest("[data-notifications-read-all]");
        if (markAllButton) {
            markAllButton.disabled = true;
            try {
                const result = await window.PortalApi.markAllNotificationsRead();
                const list = shell.querySelector("[data-notifications-list]");
                list?.querySelectorAll(".notification-entry").forEach(entry => {
                    entry.classList.add("notification-entry--read");
                    const form = entry.querySelector("[data-notification-read]");
                    if (form) form.replaceWith(Object.assign(document.createElement("span"), { textContent: "خوانده‌شده" }));
                });
                const count = shell.querySelector("[data-notifications-unread-count]");
                if (count) count.textContent = "اعلان خوانده‌نشده: ۰";
                markAllButton.hidden = true;
                window.PortalUI.showStatus(`${Number(result.updated_count) || 0} اعلان خوانده شد.`);
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            finally { markAllButton.disabled = false; }
            return;
        }
        const folderButton = event.target.closest("[data-communication-folder]");
        if (folderButton) {
            const folder = folderButton.dataset.communicationFolder;
            shell.querySelectorAll("[data-communication-folder]").forEach(item => {
                const active = item === folderButton;
                item.setAttribute("aria-pressed", String(active));
                item.classList.toggle("button--primary", active);
                item.classList.toggle("button--soft", !active);
            });
            const search = shell.querySelector("[data-communications-search]");
            await loadCommunications(shell, folder, 1, search?.value.trim() || "");
            return;
        }
        const pageButton = event.target.closest("[data-communication-prev], [data-communication-next]");
        if (pageButton) {
            const currentPage = Number(shell.dataset.communicationPage) || 1;
            const nextPage = currentPage + (pageButton.matches("[data-communication-next]") ? 1 : -1);
            const search = shell.querySelector("[data-communications-search]");
            await loadCommunications(shell, shell.dataset.communicationFolder || "inbox", nextPage, search?.value.trim() || "");
            return;
        }
        const messageButton = event.target.closest("button[data-communication-detail]");
        if (messageButton) {
            const id = Number(messageButton.dataset.communicationDetail);
            if (!Number.isInteger(id) || id <= 0) return;
            try {
                await loadCommunicationDetail(shell, id);
                shell.querySelector("[data-communication-detail-panel]")?.scrollIntoView({ behavior: "smooth", block: "start" });
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            return;
        }
        const readButton = event.target.closest("[data-communication-read], [data-communication-unread]");
        if (readButton) {
            const id = Number(readButton.dataset.communicationId);
            if (!Number.isInteger(id) || id <= 0) return;
            readButton.disabled = true;
            try {
                if (readButton.matches("[data-communication-read]")) await window.PortalApi.markCommunicationRead(id);
                else await window.PortalApi.markCommunicationUnread(id);
                await loadCommunicationDetail(shell, id);
                const search = shell.querySelector("[data-communications-search]");
                await loadCommunications(shell, shell.dataset.communicationFolder || "inbox", Number(shell.dataset.communicationPage) || 1, search?.value.trim() || "");
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            finally { readButton.disabled = false; }
            return;
        }
        const serviceRequestButton = event.target.closest("[data-student-service-detail]");
        if (serviceRequestButton) {
            const requestId = Number(serviceRequestButton.dataset.studentServiceDetail);
            if (!Number.isInteger(requestId) || requestId <= 0) return;
            serviceRequestButton.disabled = true;
            try {
                const response = await window.PortalApi.studentServiceRequest(requestId);
                const item = response.request;
                const panel = shell.querySelector("[data-student-service-detail-panel]");
                if (panel) {
                    panel.hidden = false;
                    panel.querySelector("[data-student-service-title]").textContent = `درخواست آموزشی شماره ${item.id}`;
                    panel.querySelector("[data-student-service-status]").textContent = item.status?.label || "در انتظار بررسی";
                    panel.querySelector("[data-student-service-type]").textContent = item.type?.label || "—";
                    panel.querySelector("[data-student-service-data]").textContent = item.data || "—";
                    panel.scrollIntoView({ behavior: "smooth", block: "start" });
                }
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            finally { serviceRequestButton.disabled = false; }
            return;
        }
        const creditTransferButton = event.target.closest("[data-credit-transfer-detail]");
        if (creditTransferButton) {
            const requestId = Number(creditTransferButton.dataset.creditTransferDetail);
            if (!Number.isInteger(requestId) || requestId <= 0) return;
            creditTransferButton.disabled = true;
            try {
                const response = await window.PortalApi.creditTransferRequest(requestId);
                const item = response.request;
                const panel = shell.querySelector("[data-credit-transfer-detail-panel]");
                if (panel) {
                    panel.hidden = false;
                    panel.querySelector("[data-credit-transfer-title]").textContent = `درخواست تطبیق واحد شماره ${item.id}`;
                    panel.querySelector("[data-credit-transfer-status]").textContent = item.status?.label || "در انتظار بررسی";
                    panel.querySelector("[data-credit-transfer-source]").textContent = item.source_university || "—";
                    panel.querySelector("[data-credit-transfer-date]").textContent = item.request_date ? new Date(item.request_date).toLocaleString() : "—";
                    panel.scrollIntoView({ behavior: "smooth", block: "start" });
                }
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            finally { creditTransferButton.disabled = false; }
            return;
        }
        const transferButton = event.target.closest("[data-transfer-detail]");
        if (transferButton) {
            const requestId = Number(transferButton.dataset.transferDetail);
            if (!Number.isInteger(requestId) || requestId <= 0) return;
            transferButton.disabled = true;
            try {
                const response = await window.PortalApi.transferRequest(requestId);
                const item = response.request;
                const panel = shell.querySelector("[data-transfer-request-detail-panel]");
                if (panel) {
                    panel.hidden = false;
                    panel.querySelector("[data-transfer-request-title]").textContent = `درخواست مهمانی شماره ${item.id}`;
                    panel.querySelector("[data-transfer-request-status]").textContent = item.status?.label || "در انتظار بررسی";
                    panel.querySelector("[data-transfer-request-destination]").textContent = item.destination_university || "—";
                    panel.querySelector("[data-transfer-request-date]").textContent = item.created_at ? new Date(item.created_at).toLocaleString() : "—";
                    panel.querySelector("[data-transfer-request-compatibility]").textContent = item.course_compatibility_result || "هنوز نتیجه‌ای ثبت نشده است.";
                    panel.scrollIntoView({ behavior: "smooth", block: "start" });
                }
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            finally { transferButton.disabled = false; }
            return;
        }
        const button = event.target.closest("[data-ticket-detail]");
        if (!button) return;
        const ticketId = Number(button.dataset.ticketDetail);
        if (!Number.isInteger(ticketId) || ticketId <= 0) return;
        button.disabled = true;
        try {
            await loadTicketConversation(ticketId);
            shell.querySelector("[data-ticket-detail-panel]")?.scrollIntoView({ behavior: "smooth", block: "start" });
        } catch (error) {
            window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
        } finally {
            button.disabled = false;
        }
    });

    shell.addEventListener("submit", async event => {
        const form = event.target.closest("form");
        if (!form) return;
        if (form.matches("[data-api-logout-form]")) {
            event.preventDefault();
            const button = form.querySelector("button");
            button.disabled = true;
            try {
                await window.PortalApi.logout();
                window.location.assign(form.dataset.loginRedirect);
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
                button.disabled = false;
            }
            return;
        }
        if (!form.matches("form.live-form")) return;
        event.preventDefault();
        if (form.matches("[data-credit-transfer-api]")) {
            const source = form.querySelector('[name="source_university"]')?.value?.trim() || "";
            const button = form.querySelector('[type="submit"]');
            if (!source) {
                window.PortalUI.showStatus("نام دانشگاه مبدأ را وارد کنید.");
                return;
            }
            if (button) button.disabled = true;
            try {
                await window.PortalApi.createCreditTransferRequest({ source_university: source });
                form.reset();
                window.PortalUI.showStatus("درخواست تطبیق واحد با موفقیت ثبت شد.");
                window.setTimeout(() => window.location.reload(), 500);
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
                if (button) button.disabled = false;
            }
            return;
        }
        if (form.matches("[data-transfer-request-api]")) {
            const destination = form.querySelector('[name="destination_university"]')?.value?.trim() || "";
            const button = form.querySelector('[type="submit"]');
            if (!destination) {
                window.PortalUI.showStatus("نام دانشگاه مقصد را وارد کنید.");
                return;
            }
            if (button) button.disabled = true;
            try {
                await window.PortalApi.createTransferRequest({ destination_university: destination });
                form.reset();
                window.PortalUI.showStatus("درخواست مهمانی با موفقیت ثبت شد.");
                window.setTimeout(() => window.location.reload(), 500);
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
                if (button) button.disabled = false;
            }
            return;
        }
        if (form.matches("[data-communications-api-form]")) {
            const receiverId = Number(form.querySelector('[name="receiver"]')?.value);
            const senderId = Number(form.dataset.senderAccountId);
            const subject = form.querySelector('[name="subject"]')?.value?.trim() || "";
            const messageBody = form.querySelector('[name="message_body"]')?.value?.trim() || "";
            const button = form.querySelector('[type="submit"]');
            if (!Number.isInteger(receiverId) || receiverId <= 0 || !Number.isInteger(senderId) || senderId <= 0 || !subject || !messageBody) {
                window.PortalUI.showStatus("گیرنده، موضوع و متن پیام را تکمیل کنید.");
                return;
            }
            if (button) button.disabled = true;
            try {
                await window.PortalApi.sendCommunication({ receiver_account_id: receiverId, sender_account_id: senderId, subject, message_body: messageBody });
                form.reset();
                window.PortalUI.showStatus("پیام با موفقیت ارسال شد.");
                const search = shell.querySelector("[data-communications-search]");
                await loadCommunications(shell, "outbox", 1, search?.value.trim() || "");
            } catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
            finally { if (button) button.disabled = false; }
            return;
        }
        if (form.matches("[data-support-api-form]")) {
            const categoryId = Number(form.querySelector('[name="category"]')?.value);
            const subject = form.querySelector('[name="subject"]')?.value?.trim() || "";
            const content = form.querySelector('[name="content"]')?.value?.trim() || "";
            const buttons = [...form.querySelectorAll('[type="submit"]')];
            if (!Number.isInteger(categoryId) || categoryId <= 0 || !subject || !content) {
                window.PortalUI.showStatus("دسته‌بندی، موضوع و متن تیکت را تکمیل کنید.");
                return;
            }
            buttons.forEach(button => { button.disabled = true; });
            try {
                await window.PortalApi.createTicket({ category_id: categoryId, subject, content });
                window.PortalUI.showStatus("تیکت با موفقیت ثبت شد.");
                window.setTimeout(() => window.location.reload(), 700);
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
                buttons.forEach(button => { button.disabled = false; });
            }
            return;
        }
        if (form.matches("[data-ticket-reply-form]")) {
            const ticketId = Number(form.dataset.ticketId);
            const content = form.querySelector('[name="content"]')?.value?.trim() || "";
            const button = form.querySelector('[type="submit"]');
            if (!Number.isInteger(ticketId) || ticketId <= 0 || !content) return;
            if (button) button.disabled = true;
            try {
                await window.PortalApi.replyToTicket(ticketId, { content });
                form.reset();
                await loadTicketConversation(ticketId);
                window.PortalUI.showStatus("پاسخ شما ارسال شد.");
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
            } finally {
                if (button) button.disabled = false;
            }
            return;
        }
        if (form.matches("[data-student-service-api]")) {
            const typeSelect = form.querySelector("[data-service-type-select]");
            const typeCode = typeSelect?.selectedOptions?.[0]?.dataset.code;
            const details = form.querySelector('[name="service_request_data"]')?.value || "";
            const buttons = [...form.querySelectorAll('[type="submit"]')];
            if (!typeCode) {
                window.PortalUI.showStatus("نوع درخواست را انتخاب کنید.");
                return;
            }
            buttons.forEach(button => { button.disabled = true; });
            try {
                await window.PortalApi.createStudentServiceRequest({ type_code: typeCode, data: details });
                window.PortalUI.showStatus("درخواست با موفقیت ثبت شد.");
                window.setTimeout(() => window.location.reload(), 700);
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
                buttons.forEach(button => { button.disabled = false; });
            }
            return;
        }
        if (form.matches("[data-notification-read]")) {
            const notificationId = Number(form.querySelector('[name="notification_id"]')?.value);
            const button = form.querySelector('[type="submit"]');
            if (!Number.isInteger(notificationId) || notificationId <= 0) return;
            if (button) button.disabled = true;
            try {
                await window.PortalApi.markNotificationRead(notificationId);
                const entry = form.closest(".notification-entry");
                form.replaceWith(Object.assign(document.createElement("span"), { textContent: "خوانده‌شده" }));
                entry?.classList.add("notification-entry--read");
                await loadNotifications(shell);
            } catch (error) {
                window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
                if (button) button.disabled = false;
            }
            return;
        }
        const buttons = [...form.querySelectorAll('[type="submit"]')];
        buttons.forEach(button => { button.disabled = true; });
        try {
            const result = await window.PortalApi.submitPage(pageApiUrl(shell), formPayload(form));
            if (result.redirect) window.location.assign(result.redirect);
        } catch (error) {
            if (error.payload?.html) {
                const replacement = replacePortalShell(error.payload.html);
                bindPortalShell(replacement);
                void loadActiveTerm(replacement);
                void loadCourseOfferings(replacement);
            }
            window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
            buttons.forEach(button => { button.disabled = false; });
        }
    });
}

function notificationTime(value) {
    if (!value) return "";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "" : new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function renderNotifications(shell, payload) {
    const list = shell.querySelector("[data-notifications-list]");
    if (!list) return;
    const items = Array.isArray(payload.notifications) ? payload.notifications : [];
    const fragment = document.createDocumentFragment();
    if (!items.length) {
        const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "اعلانی ثبت نشده است."; fragment.append(empty);
    }
    for (const item of items) {
        const entry = document.createElement("article"); entry.className = "notification-entry" + (item.is_read ? " notification-entry--read" : ""); entry.dataset.notificationEntry = String(item.id);
        const title = document.createElement("h2"); title.textContent = item.title || "اعلان";
        const message = document.createElement("p"); message.textContent = item.message || "";
        const time = document.createElement("time"); time.dateTime = item.sent_at || item.created_at || ""; time.textContent = notificationTime(item.sent_at || item.created_at);
        entry.append(title, message, time);
        if (item.type?.label) { const type = document.createElement("span"); type.className = "notification-type"; type.textContent = item.type.label; entry.append(type); }
        if (item.is_read) { const read = document.createElement("span"); read.textContent = "خوانده‌شده"; entry.append(read); }
        else { const form = document.createElement("form"); form.method = "post"; form.className = "live-form"; form.dataset.notificationRead = ""; const hidden = document.createElement("input"); hidden.type = "hidden"; hidden.name = "notification_id"; hidden.value = String(item.id); const button = document.createElement("button"); button.type = "submit"; button.className = "button button--soft"; button.textContent = "خواندم"; form.append(hidden, button); entry.append(form); }
        fragment.append(entry);
    }
    list.replaceChildren(fragment);
    const count = shell.querySelector("[data-notifications-unread-count]"); if (count) count.textContent = `اعلان خوانده‌نشده: ${Number(payload.unread_count) || 0}`;
    const markAll = shell.querySelector("[data-notifications-read-all]"); if (markAll) markAll.hidden = !(Number(payload.unread_count) > 0);
}

async function loadNotifications(shell) {
    try { renderNotifications(shell, await window.PortalApi.notifications(100)); }
    catch (error) { window.PortalUI.showStatus(window.PortalUI.errorMessage(error)); }
}

async function loadCommunications(shell, folder = "inbox", pageNumber = 1, searchTerm = "") {
    const center = shell.querySelector("[data-communications-center]");
    if (!center) return;
    const pageNumberSafe = Math.max(1, Number(pageNumber) || 1);
    shell.dataset.communicationFolder = folder;
    const empty = center.querySelector("[data-communications-empty]");
    const list = center.querySelector("[data-communication-list]");
    const pagination = center.querySelector("[data-communication-pagination]");
    const previous = center.querySelector("[data-communication-prev]");
    const next = center.querySelector("[data-communication-next]");
    const pageLabel = center.querySelector("[data-communication-page]");
    if (empty) { empty.hidden = false; empty.textContent = "در حال دریافت پیام‌ها…"; }
    list.replaceChildren();
    if (pagination) pagination.hidden = true;
    try {
        const params = { page: pageNumberSafe };
        const communicationTypeCode = center.dataset.communicationTypeCode;
        if (communicationTypeCode) params.communication_type_code = communicationTypeCode;
        if (searchTerm) params.search = searchTerm;
        const response = folder === "outbox"
            ? await window.PortalApi.communicationsOutbox(params)
            : await window.PortalApi.communicationsInbox(params);
        const page = folder === "outbox" ? response.outbox : response.inbox;
        const messages = page?.results || [];
        const totalPages = Math.max(1, Number(page?.total_pages) || 1);
        const activePage = Math.min(pageNumberSafe, totalPages);
        shell.dataset.communicationPage = String(activePage);
        if (activePage !== pageNumberSafe) {
            await loadCommunications(shell, folder, activePage, searchTerm);
            return;
        }
        if (empty) { empty.hidden = messages.length > 0; empty.textContent = messages.length ? "" : (searchTerm ? "پیامی با این عبارت پیدا نشد." : "پیامی برای نمایش وجود ندارد."); }
        for (const message of messages) {
            const item = document.createElement("article");
            item.className = `communication-item${message.is_read ? " is-read" : " is-unread"}`;
            const button = document.createElement("button");
            button.type = "button";
            button.className = "communication-item__open";
            button.dataset.communicationDetail = String(message.id);
            const title = document.createElement("strong");
            title.textContent = message.subject;
            const counterpart = document.createElement("span");
            counterpart.textContent = folder === "outbox" ? `گیرنده: ${message.receiver.full_name}` : `فرستنده: ${message.sender.full_name}`;
            const date = document.createElement("time");
            date.textContent = message.sent_at ? new Date(message.sent_at).toLocaleString() : "";
            const state = document.createElement("small");
            state.textContent = folder === "inbox" ? (message.is_read ? "خوانده‌شده" : "خوانده‌نشده") : "ارسال‌شده";
            button.append(title, counterpart, date, state);
            item.append(button);
            list.append(item);
        }
        if (pagination) pagination.hidden = totalPages <= 1;
        if (previous) previous.disabled = activePage <= 1;
        if (next) next.disabled = activePage >= totalPages;
        if (pageLabel) pageLabel.textContent = `صفحه ${activePage} از ${totalPages} · ${Number(page?.count) || 0} پیام`;
    } catch (error) {
        if (empty) { empty.hidden = false; empty.textContent = window.PortalUI.errorMessage(error); }
    }
}

async function loadCommunicationDetail(shell, id) {
    const panel = shell.querySelector("[data-communication-detail-panel]");
    if (!panel) return;
    const response = await window.PortalApi.communication(id);
    const message = response.communication;
    panel.hidden = false;
    panel.querySelector("[data-communication-subject]").textContent = `#${message.id} · ${message.subject}`;
    panel.querySelector("[data-communication-status]").textContent = message.status?.label || (message.is_read ? "خوانده‌شده" : "خوانده‌نشده");
    panel.querySelector("[data-communication-sender]").textContent = message.sender.full_name;
    panel.querySelector("[data-communication-receiver]").textContent = message.receiver.full_name;
    panel.querySelector("[data-communication-date]").textContent = message.sent_at ? new Date(message.sent_at).toLocaleString() : "";
    panel.querySelector("[data-communication-body]").textContent = message.message_body;
    const read = panel.querySelector("[data-communication-read]");
    const unread = panel.querySelector("[data-communication-unread]");
    read.dataset.communicationId = String(message.id);
    unread.dataset.communicationId = String(message.id);
    const isReceiver = shell.dataset.communicationFolder === "inbox";
    read.hidden = !isReceiver || message.is_read;
    unread.hidden = !isReceiver || !message.is_read;
}

async function loadTicketConversation(ticketId) {
    const panel = document.querySelector("[data-ticket-detail-panel]");
    if (!panel) return;
    const response = await window.PortalApi.ticket(ticketId);
    const ticket = response.ticket;
    panel.hidden = false;
    panel.querySelector("[data-ticket-subject]").textContent = `#${ticket.id} · ${ticket.subject}`;
    panel.querySelector("[data-ticket-status]").textContent = ticket.status?.label || "در انتظار بررسی";
    const conversation = panel.querySelector("[data-ticket-conversation]");
    conversation.replaceChildren();
    for (const message of [ticket, ...(ticket.replies || [])]) {
        const article = document.createElement("article");
        article.className = "ticket-message";
        const heading = document.createElement("strong");
        heading.textContent = message.creator?.full_name || "کاربر سامانه";
        const body = document.createElement("p");
        body.textContent = message.content || "";
        const time = document.createElement("time");
        time.textContent = message.created_at ? new Date(message.created_at).toLocaleString() : "";
        article.append(heading, body, time);
        conversation.append(article);
    }
    const replyForm = panel.querySelector("[data-ticket-reply-form]");
    if (replyForm) {
        replyForm.dataset.ticketId = String(ticket.id);
        replyForm.hidden = Boolean(ticket.is_closed);
    }
}

async function loadPortalPage() {
    const shell = document.querySelector(".portal-shell[data-page-api-url]");
    if (!shell) return;
    try {
        const page = await window.PortalApi.portalPage(pageApiUrl(shell));
        const loadedShell = replacePortalShell(page.html);
        bindPortalShell(loadedShell);
        void loadActiveTerm(loadedShell);
        void loadCourseOfferings(loadedShell);
        if (loadedShell.dataset.portalPage === "tuition") void loadEnrollmentTuitionQuote(loadedShell);
    } catch (error) {
        showLoadFailure(shell, error);
    }
}

document.addEventListener("keydown", event => {
    if (event.key === "Escape") document.body.classList.remove("sidebar-open");
});
document.addEventListener("DOMContentLoaded", loadPortalPage);
