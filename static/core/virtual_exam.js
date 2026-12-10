(() => {
    "use strict";

    const make = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    };

    const showError = (panel, error) => {
        const message = make("p", "inline-notice error", error && error.message ? error.message : "انجام عملیات ممکن نشد.");
        panel.prepend(message);
    };

    const renderAttempt = (panel, attempt) => {
        panel.replaceChildren();
        panel.hidden = false;
        const heading = make("h2", "", "آزمون مجازی");
        const timer = make("p", "virtual-exam-timer", "");
        panel.append(heading, timer);

        const submitted = attempt.status === "submitted";
        const forms = new Map();
        for (const question of attempt.questions || []) {
            const fieldset = make("fieldset", "virtual-exam-question");
            const legend = make("legend", "", `${question.order}. ${question.prompt} (${question.points} نمره)`);
            fieldset.append(legend);
            if (question.type === "single_choice" || question.type === "true_false") {
                for (const choice of question.choices || []) {
                    const label = make("label", "virtual-exam-choice");
                    const input = make("input");
                    input.type = "radio";
                    input.name = `question-${question.id}`;
                    input.value = String(choice.id);
                    input.checked = Boolean(question.answer && Number(question.answer.choice_id) === Number(choice.id));
                    input.disabled = submitted;
                    label.append(input, document.createTextNode(choice.text));
                    fieldset.append(label);
                }
            } else {
                const textarea = make("textarea", "form-control");
                textarea.rows = question.type === "essay" ? 6 : 3;
                textarea.maxLength = 10000;
                textarea.value = question.answer ? question.answer.text : "";
                textarea.disabled = submitted;
                textarea.setAttribute("aria-label", `پاسخ سؤال ${question.order}`);
                fieldset.append(textarea);
            }
            const save = make("button", "button button--secondary button--small", "ذخیره پاسخ");
            save.type = "button";
            save.dataset.virtualExamSave = String(question.id);
            save.disabled = submitted;
            fieldset.append(save);
            panel.append(fieldset);
            forms.set(question.id, fieldset);
        }

        const statusText = !submitted
            ? "پاسخ‌ها را ذخیره و در پایان آزمون ارسال نهایی کنید."
            : attempt.grading_status === "graded"
                ? `تصحیح انجام شد: ${attempt.earned_points} از ${attempt.max_points} نمره`
                : attempt.grading_status === "manual_review"
                    ? "آزمون ارسال شده و پاسخ‌های تشریحی در انتظار تصحیح استاد هستند."
                    : "پاسخ‌های شما ثبت نهایی شده‌اند.";
        const status = make("p", "virtual-exam-status", statusText);
        panel.append(status);
        if (submitted && attempt.grading_status === "graded") {
            for (const question of attempt.questions || []) {
                if (!question.answer) continue;
                if (question.answer.awarded_points !== null && question.answer.awarded_points !== undefined) {
                    const score = make("p", "virtual-exam-score", `نمره سؤال: ${question.answer.awarded_points} از ${question.points}`);
                    forms.get(question.id)?.append(score);
                }
                if (question.answer.feedback) {
                    forms.get(question.id)?.append(make("p", "virtual-exam-feedback", `بازخورد استاد: ${question.answer.feedback}`));
                }
            }
        }
        if (!submitted) {
            const submit = make("button", "button button--primary", "ارسال نهایی آزمون");
            submit.type = "button";
            submit.dataset.virtualExamSubmit = String(attempt.id);
            panel.append(submit);
        }

        let timerId = null;
        const updateTimer = () => {
            const remaining = Math.max(0, Date.parse(attempt.deadline_at) - Date.now());
            const seconds = Math.floor(remaining / 1000);
            timer.textContent = `زمان باقی‌مانده: ${Math.floor(seconds / 60)} دقیقه و ${seconds % 60} ثانیه`;
            if (remaining <= 0 && !submitted) {
                if (timerId) window.clearInterval(timerId);
                submitAttempt(panel, attempt.id);
            }
        };
        if (!submitted) {
            if (Date.parse(attempt.deadline_at) <= Date.now()) {
                timer.textContent = "زمان آزمون پایان یافته است؛ پاسخ‌ها در حال ارسال نهایی هستند.";
                submitAttempt(panel, attempt.id);
            } else {
                updateTimer();
                timerId = window.setInterval(updateTimer, 1000);
            }
        } else {
            timer.textContent = "زمان آزمون پایان یافته است.";
        }
        panel.dataset.attemptId = String(attempt.id);
    };

    const submitAttempt = async (panel, attemptId) => {
        const button = panel.querySelector("[data-virtual-exam-submit]");
        if (button) button.disabled = true;
        try {
            const result = await window.PortalApi.submitExamAttempt(attemptId);
            renderAttempt(panel, result.attempt);
        } catch (error) {
            showError(panel, error);
            if (button) button.disabled = false;
        }
    };

    const bind = () => {
        if (document.documentElement.dataset.virtualExamBound === "true") return;
        document.documentElement.dataset.virtualExamBound = "true";

        document.addEventListener("click", async (event) => {
            const startButton = event.target.closest("[data-virtual-exam-start]");
            const saveButton = event.target.closest("[data-virtual-exam-save]");
            const submitButton = event.target.closest("[data-virtual-exam-submit]");
            if (!startButton && !saveButton && !submitButton) return;

            const panel = document.getElementById("virtual-exam-panel");
            if (!panel || !window.PortalApi) return;

            if (startButton) {
                startButton.disabled = true;
                try {
                    const result = await window.PortalApi.startExamAttempt(startButton.dataset.virtualExamStart);
                    renderAttempt(panel, result.attempt);
                    panel.scrollIntoView({ behavior: "smooth", block: "start" });
                } catch (error) {
                    showError(panel, error);
                    panel.hidden = false;
                    startButton.disabled = false;
                }
                return;
            }

            const attemptId = Number(panel.dataset.attemptId);
            if (!Number.isInteger(attemptId) || attemptId <= 0) return;
            if (submitButton) {
                await submitAttempt(panel, attemptId);
                return;
            }

            const questionId = Number(saveButton.dataset.virtualExamSave);
            const fieldset = saveButton.closest("fieldset");
            const selected = fieldset.querySelector('input[type="radio"]:checked');
            const textarea = fieldset.querySelector("textarea");
            const payload = { question_id: questionId };
            if (selected) payload.choice_id = Number(selected.value);
            if (textarea) payload.answer_text = textarea.value;
            saveButton.disabled = true;
            try {
                await window.PortalApi.saveExamAnswer(attemptId, payload);
                const note = make("span", "virtual-exam-saved", "ذخیره شد");
                saveButton.after(note);
            } catch (error) {
                showError(panel, error);
            } finally {
                saveButton.disabled = false;
            }
        });
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", bind, { once: true });
    } else {
        bind();
    }
    document.addEventListener("portal:content-loaded", bind);
})();
