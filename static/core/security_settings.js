/* Security settings: all writes use the shared CSRF-aware PortalApi client. */
(() => {
    const message = (panel, text) => {
        const node = panel.querySelector("[data-mfa-message]");
        if (!node) return;
        node.querySelector("p").textContent = text;
        node.hidden = false;
    };

    async function initializeSecurityPanel() {
        const panel = document.querySelector("[data-mfa-settings]");
        if (!panel || panel.dataset.initialized === "true") return;
        panel.dataset.initialized = "true";

        const startForm = panel.querySelector("[data-mfa-start-form]");
        const startButton = panel.querySelector("[data-mfa-start]");
        const disableOpen = panel.querySelector("[data-mfa-disable-open]");
        const enrollment = panel.querySelector("[data-mfa-enrollment]");
        const recovery = panel.querySelector("[data-mfa-recovery]");
        const disableForm = panel.querySelector("[data-mfa-disable-form]");
        const status = panel.querySelector("[data-mfa-status]");
        const stateTitle = panel.querySelector("[data-mfa-state-title]");
        const stateDescription = panel.querySelector("[data-mfa-state-description]");
        let recoveryCodes = [];

        const refresh = async () => {
            const result = await window.PortalApi.mfaStatus();
            status.textContent = result.enabled ? "فعال" : result.enrollment_pending ? "ثبت‌نام ناتمام" : "غیرفعال";
            stateTitle.textContent = result.enabled ? "تأیید دومرحله‌ای فعال است" : "تأیید دومرحله‌ای فعال نیست";
            stateDescription.textContent = result.enabled
                ? "برای ورود به حساب، پس از گذرواژه باید کد برنامهٔ احراز هویت یا یک کد بازیابی استفاده‌نشده را وارد کنید."
                : result.enrollment_pending
                    ? "یک ثبت‌نام قبلی ناتمام مانده است. برای شروع دوباره، ثبت‌نام جدید را آغاز کنید."
                    : "حساب شما فعلاً فقط با گذرواژه محافظت می‌شود.";
            startForm.hidden = Boolean(result.enabled);
            startButton.textContent = result.enrollment_pending ? "شروع دوبارهٔ ثبت‌نام" : "فعال‌سازی تأیید دومرحله‌ای";
            disableOpen.hidden = !result.enabled;
        };

        try { await refresh(); }
        catch (error) {
            status.textContent = "نامشخص";
            message(panel, window.PortalUI.errorMessage(error));
        }

        startForm.addEventListener("submit", async event => {
            event.preventDefault();
            startButton.disabled = true;
            try {
                const password = new FormData(startForm).get("password");
                const result = await window.PortalApi.startMfaEnrollment(password);
                startForm.reset();
                panel.querySelector("[data-mfa-secret]").textContent = result.secret;
                panel.querySelector("[data-mfa-uri]").textContent = result.otpauth_uri;
                panel.querySelector("[data-mfa-qr]").src = result.qr_code_data_uri;
                enrollment.hidden = false;
                recovery.hidden = true;
                disableForm.hidden = true;
                panel.querySelector('[data-mfa-confirm-form] [name="code"]').focus();
                message(panel, "کلید راه‌اندازی را در برنامهٔ احراز هویت وارد کنید؛ سپس کد شش‌رقمی را تأیید کنید.");
            } catch (error) { message(panel, window.PortalUI.errorMessage(error)); }
            finally { startButton.disabled = false; }
        });

        panel.querySelector("[data-mfa-copy]")?.addEventListener("click", async () => {
            const secret = panel.querySelector("[data-mfa-secret]").textContent;
            try { await navigator.clipboard.writeText(secret); message(panel, "کلید محرمانه کپی شد."); }
            catch (_error) { message(panel, "کپی خودکار ممکن نیست؛ کلید را به‌صورت دستی انتخاب و کپی کنید."); }
        });

        panel.querySelector("[data-mfa-cancel]")?.addEventListener("click", () => {
            enrollment.hidden = true;
            panel.querySelector("[data-mfa-secret]").textContent = "";
            panel.querySelector("[data-mfa-uri]").textContent = "";
            panel.querySelector("[data-mfa-qr]").removeAttribute("src");
        });

        panel.querySelector("[data-mfa-confirm-form]")?.addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const button = form.querySelector('[type="submit"]');
            button.disabled = true;
            try {
                const code = window.PortalApi.normalizeDigits(new FormData(form).get("code")).trim();
                const result = await window.PortalApi.confirmMfaEnrollment(code);
                recoveryCodes = Array.isArray(result.recovery_codes) ? result.recovery_codes : [];
                panel.querySelector("[data-mfa-recovery-codes]").replaceChildren(
                    ...recoveryCodes.map(codeValue => {
                        const item = document.createElement("code");
                        item.textContent = codeValue;
                        return item;
                    })
                );
                form.reset();
                enrollment.hidden = true;
                recovery.hidden = false;
                panel.querySelector("[data-mfa-secret]").textContent = "";
                panel.querySelector("[data-mfa-uri]").textContent = "";
                panel.querySelector("[data-mfa-qr]").removeAttribute("src");
                await refresh();
                message(panel, result.warning || "تأیید دومرحله‌ای فعال شد. کدهای بازیابی را اکنون ذخیره کنید.");
            } catch (error) { message(panel, window.PortalUI.errorMessage(error)); }
            finally { button.disabled = false; }
        });

        const recoveryText = () => recoveryCodes.join("\n") + "\n";
        panel.querySelector("[data-mfa-download]")?.addEventListener("click", () => {
            if (!recoveryCodes.length) return;
            const blob = new Blob([recoveryText()], { type: "text/plain;charset=utf-8" });
            const url = URL.createObjectURL(blob);
            const anchor = document.createElement("a");
            anchor.href = url;
            anchor.download = "amoozeshyar-mfa-recovery-codes.txt";
            anchor.click();
            URL.revokeObjectURL(url);
        });
        panel.querySelector("[data-mfa-copy-recovery]")?.addEventListener("click", async () => {
            try { await navigator.clipboard.writeText(recoveryText()); message(panel, "کدهای بازیابی کپی شدند."); }
            catch (_error) { message(panel, "امکان کپی خودکار وجود ندارد؛ کدها را دستی ذخیره کنید."); }
        });
        panel.querySelector("[data-mfa-recovery-done]")?.addEventListener("click", () => {
            recoveryCodes = [];
            panel.querySelector("[data-mfa-recovery-codes]").replaceChildren();
            recovery.hidden = true;
            message(panel, "کدهای بازیابی از این صفحه پاک شدند. آن‌ها را در محل امنی که انتخاب کرده‌اید نگه دارید.");
        });

        disableOpen.addEventListener("click", () => {
            disableForm.hidden = false;
            enrollment.hidden = true;
            recovery.hidden = true;
            disableForm.querySelector('[name="password"]').focus();
        });
        panel.querySelector("[data-mfa-disable-cancel]")?.addEventListener("click", () => {
            disableForm.reset();
            disableForm.hidden = true;
        });
        disableForm.addEventListener("submit", async event => {
            event.preventDefault();
            const button = disableForm.querySelector('[type="submit"]');
            button.disabled = true;
            try {
                await window.PortalApi.disableMfa(new FormData(disableForm).get("password"));
                disableForm.reset();
                disableForm.hidden = true;
                await refresh();
                message(panel, "تأیید دومرحله‌ای غیرفعال شد.");
            } catch (error) { message(panel, window.PortalUI.errorMessage(error)); }
            finally { button.disabled = false; }
        });
    }

    document.addEventListener("DOMContentLoaded", initializeSecurityPanel);
    document.addEventListener("portal:content-loaded", initializeSecurityPanel);
})();
