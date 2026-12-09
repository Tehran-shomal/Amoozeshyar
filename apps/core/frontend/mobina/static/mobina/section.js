/* مبینا: ورود واقعی و انتخاب درس با شناسهٔ قطعی ارائه. */
document.addEventListener("DOMContentLoaded", () => {
    const api = window.PortalApi, ui = window.PortalUI;
    const form = document.querySelector("[data-login-form]");
    const mfaForm = document.querySelector("[data-mfa-login-form]");
    const status = document.querySelector("[data-login-status]");
    form?.addEventListener("submit", async event => {
        event.preventDefault();
        const button = form.querySelector('[type="submit"]');
        button.disabled = true;
        const values = new FormData(form);
        try {
            const result = await api.login({
                username: values.get("username"),
                password: values.get("password"),
                remember_me: values.get("remember_me") === "on",
            });
            if (result?.mfa_required) {
                form.hidden = true;
                mfaForm.hidden = false;
                mfaForm.querySelector('[name="mfa_code"]').focus();
                ui.showStatus("رمز عبور تأیید شد؛ کد برنامهٔ احراز هویت را وارد کنید.", "[data-login-status]");
                return;
            }
            const session = await api.me();
            if (!session.user) throw new Error("نشست تأیید نشد.");
            window.location.assign(form.dataset.loginRedirect);
        } catch (error) { ui.showStatus(ui.errorMessage(error), "[data-login-status]"); }
        finally { button.disabled = false; }
    });
    mfaForm?.addEventListener("submit", async event => {
        event.preventDefault();
        const button = mfaForm.querySelector('[type="submit"]');
        button.disabled = true;
        try {
            const csrf = form.querySelector('[name="csrfmiddlewaretoken"]')?.value;
            const response = await fetch("/api/accounts/login/mfa/", {
                method: "POST",
                credentials: "same-origin",
                headers: {"Content-Type": "application/json", "X-CSRFToken": csrf || ""},
                body: JSON.stringify({code: new FormData(mfaForm).get("mfa_code")})
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result?.error?.message || "کد تأیید معتبر نیست.");
            if (!result.user) throw new Error("نشست تأیید نشد.");
            window.location.assign(form.dataset.loginRedirect);
        } catch (error) { ui.showStatus(error.message || ui.errorMessage(error), "[data-login-status]"); }
        finally { button.disabled = false; }
    });
});

// Course rows arrive from the scheduling API after this script has loaded.
document.addEventListener("click", async event => {
    const button = event.target.closest('[data-enrollment-action="register"]');
    if (!button || button.disabled) return;
    button.disabled = true;
    try {
        await window.PortalApi.register(Number(button.dataset.recordId), window.PortalUI.profile());
        window.location.reload();
    } catch (error) {
        window.PortalUI.showStatus(window.PortalUI.errorMessage(error));
        button.disabled = false;
    }
});
