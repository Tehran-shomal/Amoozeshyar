(() => {
    "use strict";

    const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);

    const toLocalInput = (value) => {
        if (!value) return "";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "";
        const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
        return local.toISOString().slice(0, 16);
    };

    const toIso = (value) => value ? new Date(value).toISOString() : null;

    const init = () => {
        const root = document.querySelector("[data-professor-exams]");
        if (!root || root.dataset.bound === "true" || !window.PortalApi) return;
        root.dataset.bound = "true";

        const api = window.PortalApi;
        const form = root.querySelector("[data-exam-form]");
        const offeringSelect = root.querySelector("[data-exam-offering]");
        const typeSelect = root.querySelector("[data-exam-type]");
        const message = root.querySelector("[data-exam-message]");
        const body = document.querySelector("[data-exam-body]");
        const count = document.querySelector("[data-exam-count]");
        const questionPanel = document.querySelector("[data-professor-question-panel]");
        let offerings = [];
        let types = [];
        let exams = [];

        const status = (text, state = "info") => {
            message.textContent = text;
            message.dataset.state = state;
        };

        const offeringLabel = (offering) => [
            offering.lesson?.code, offering.lesson?.title, offering.term?.code,
        ].filter(Boolean).join(" — ");

        const render = () => {
            count.textContent = `${exams.length} امتحان`;
            if (!exams.length) {
                body.innerHTML = '<tr><td colspan="5" class="empty-state">هنوز امتحان مستقلی ثبت نشده است.</td></tr>';
                return;
            }
            body.innerHTML = exams.map((exam) => {
                const id = Number(exam.id);
                const locked = Boolean(exam.is_published);
                return `<tr data-exam-row="${id}">
                    <td>${escapeHtml(exam.course)}<small>${escapeHtml(exam.term || "")}</small></td>
                    <td>
                        <input type="date" data-edit-date value="${escapeHtml(exam.exam_date)}" aria-label="تاریخ امتحان" ${locked ? "disabled" : ""}>
                        <input type="datetime-local" data-edit-start value="${escapeHtml(toLocalInput(exam.starts_at))}" aria-label="زمان شروع آزمون مجازی" ${locked ? "disabled" : ""}>
                        <input type="number" min="1" max="32767" data-edit-duration value="${escapeHtml(exam.duration_minutes || "")}" aria-label="مدت آزمون به دقیقه" ${locked ? "disabled" : ""}>
                    </td>
                    <td><select data-edit-type aria-label="نوع امتحان" ${locked ? "disabled" : ""}>
                        <option value="">بدون تعیین نوع</option>
                        ${types.map((type) => `<option value="${Number(type.id)}" ${Number(exam.exam_type?.id) === Number(type.id) ? "selected" : ""}>${escapeHtml(type.label)}</option>`).join("")}
                    </select></td>
                    <td>${locked ? '<span class="status-badge status-badge--success">منتشر شده و قفل</span>' : '<span class="status-badge">پیش‌نویس</span>'}</td>
                    <td><div class="professor-exam-actions">
                        <button class="button button--soft button--small" type="button" data-exam-questions="${id}">سؤال‌ها</button>
                        ${locked ? `<button class="button button--primary button--small" type="button" data-exam-attempts="${id}">پاسخ‌ها و تصحیح</button>` : `<button class="button button--primary button--small" type="button" data-update-exam="${id}">ذخیره</button><button class="button button--soft button--small" type="button" data-publish-exam="${id}">انتشار</button><button class="button button--danger button--small" type="button" data-delete-exam="${id}">حذف</button>`}
                    </div></td>
                </tr>`;
            }).join("");
        };

        const load = async () => {
            status("در حال دریافت کلاس‌ها، انواع امتحان و برنامه‌های ثبت‌شده…");
            offeringSelect.disabled = true;
            try {
                const [offeringResult, examResult, typeResult] = await Promise.all([
                    api.professorOfferings({ is_active: "true" }),
                    api.managedExams(),
                    api.constants("exam_type"),
                ]);
                offerings = offeringResult.offerings || [];
                exams = examResult.exams || [];
                types = typeResult.constants || [];
                offeringSelect.innerHTML = '<option value="">یک کلاس انتخاب کنید</option>' +
                    offerings.map((item) => `<option value="${Number(item.id)}">${escapeHtml(offeringLabel(item))}</option>`).join("");
                typeSelect.innerHTML = '<option value="">بدون تعیین نوع</option>' +
                    types.map((item) => `<option value="${Number(item.id)}">${escapeHtml(item.label)}</option>`).join("");
                offeringSelect.disabled = false;
                render();
                status(`${offerings.length} کلاس و ${exams.length} امتحان دریافت شد.`, "success");
            } catch (error) {
                status(error.message || "دریافت اطلاعات ناموفق بود.", "error");
                offeringSelect.innerHTML = '<option value="">خطا در دریافت کلاس‌ها</option>';
            }
        };

        const openQuestions = async (examId) => {
            questionPanel.hidden = false;
            questionPanel.textContent = "در حال دریافت سؤال‌ها…";
            questionPanel.dataset.examId = String(examId);
            try {
                const result = await api.examQuestions(examId);
                const exam = exams.find((item) => Number(item.id) === Number(examId));
                const locked = Boolean(exam && exam.is_published);
                const questions = result.questions || [];
                questionPanel.innerHTML = `
                    <div class="panel-heading"><h2>بانک سؤال آزمون</h2><button class="button button--soft" type="button" data-close-questions>بستن</button></div>
                    <ol class="professor-exam-question-list">
                        ${questions.map((question) => `<li><strong>${escapeHtml(question.prompt)}</strong><span>${escapeHtml(question.question_type)} · ${escapeHtml(question.points)} نمره</span><ul>${(question.choices || []).map((choice) => `<li>${escapeHtml(choice.text)} ${choice.is_correct ? "✓" : ""}</li>`).join("")}</ul></li>`).join("") || '<li class="empty-state">هنوز سؤالی تعریف نشده است.</li>'}
                    </ol>
                    ${locked ? '<p class="inline-notice">آزمون منتشر شده است؛ سؤال‌ها و گزینه‌ها قابل تغییر نیستند.</p>' : `
                        <form data-question-form class="professor-question-form">
                            <h3>افزودن سؤال</h3>
                            <label class="form-field">متن سؤال<textarea name="prompt" rows="3" required maxlength="10000"></textarea></label>
                            <div class="form-grid">
                                <label class="form-field">نوع سؤال<select name="question_type"><option value="single_choice">چهارگزینه‌ای</option><option value="true_false">درست/نادرست</option><option value="short_answer">پاسخ کوتاه</option><option value="essay">تشریحی</option></select></label>
                                <label class="form-field">بارم سؤال<input name="points" type="number" min="0.01" step="0.01" value="1" required></label>
                            </div>
                            <div data-choice-fields>
                                <label class="form-field">گزینه‌ها (هر گزینه در یک خط)<textarea name="choices" rows="4" placeholder="گزینه اول&#10;گزینه دوم"></textarea></label>
                                <label class="form-field">شماره گزینه صحیح<input name="correct_choice" type="number" min="1" step="1" value="1"></label>
                            </div>
                            <button class="button button--primary" type="submit">افزودن سؤال</button>
                        </form>
                    `}
                `;
                questionPanel.querySelector("[data-close-questions]").addEventListener("click", () => { questionPanel.hidden = true; });
                const questionForm = questionPanel.querySelector("[data-question-form]");
                if (questionForm) {
                    const typeField = questionForm.elements.question_type;
                    const choiceFields = questionForm.querySelector("[data-choice-fields]");
                    typeField.addEventListener("change", () => {
                        choiceFields.hidden = !["single_choice", "true_false"].includes(typeField.value);
                    });
                    questionForm.addEventListener("submit", async (event) => {
                        event.preventDefault();
                        const type = typeField.value;
                        const payload = {
                            prompt: questionForm.elements.prompt.value.trim(),
                            question_type: type,
                            points: questionForm.elements.points.value,
                            order: questions.length + 1,
                        };
                        if (["single_choice", "true_false"].includes(type)) {
                            const options = questionForm.elements.choices.value.split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
                            const correct = Number(questionForm.elements.correct_choice.value);
                            payload.choices = options.map((text, index) => ({ text, is_correct: index + 1 === correct }));
                        }
                        const button = questionForm.querySelector("button[type=submit]");
                        button.disabled = true;
                        try {
                            await api.createExamQuestion(examId, payload);
                            status("سؤال با موفقیت اضافه شد.", "success");
                            await openQuestions(examId);
                        } catch (error) {
                            status(error.message || "ثبت سؤال انجام نشد.", "error");
                        } finally {
                            button.disabled = false;
                        }
                    });
                }
            } catch (error) {
                questionPanel.textContent = error.message || "دریافت سؤال‌ها ناموفق بود.";
            }
        };

        const openAttempts = async (examId) => {
            questionPanel.hidden = false;
            questionPanel.textContent = "در حال دریافت پاسخ‌های دانشجویان…";
            try {
                const result = await api.examAttempts(examId);
                const attempts = result.attempts || [];
                questionPanel.innerHTML = `
                    <div class="panel-heading"><h2>پاسخ‌ها و تصحیح آزمون</h2><button class="button button--soft" type="button" data-close-questions>بستن</button></div>
                    <p class="inline-notice">تعداد شرکت‌کنندگان: ${attempts.length}</p>
                    ${attempts.map((attempt) => {
                        const manual = attempt.grading_status === "manual_review" ? (attempt.answers || []).filter((answer) => ["essay", "short_answer"].includes(answer.question_type) && answer.answer_text) : [];
                        return `<article class="professor-exam-attempt">
                            <h3>${escapeHtml(attempt.student.full_name)} <small>${escapeHtml(attempt.student.student_code)}</small></h3>
                            <p>وضعیت: ${escapeHtml(attempt.grading_status)} · ${attempt.submitted_at ? "ارسال‌شده" : "در حال برگزاری"}</p>
                            ${attempt.grading_status === "graded" ? `<p class="status-badge status-badge--success">نمره: ${escapeHtml(attempt.earned_points)} از ${escapeHtml(attempt.max_points)}</p>` : ""}
                            ${manual.length ? `
                                <form data-attempt-grade-form="${Number(attempt.id)}">
                                    ${manual.map((answer) => `<fieldset class="professor-manual-answer">
                                        <legend>${escapeHtml(answer.prompt)} · حداکثر ${escapeHtml(answer.max_points)}</legend>
                                        <p>${escapeHtml(answer.answer_text)}</p>
                                        <label class="form-field">نمره کسب‌شده
                                            <input type="number" min="0" max="${escapeHtml(answer.max_points)}" step="0.01" required data-grade-points="${Number(answer.id)}" value="${escapeHtml(answer.awarded_points ?? "")}">
                                        </label>
                                        <label class="form-field">بازخورد
                                            <textarea rows="2" maxlength="4000" data-grade-feedback="${Number(answer.id)}">${escapeHtml(answer.feedback || "")}</textarea>
                                        </label>
                                    </fieldset>`).join("")}
                                    <button class="button button--primary" type="submit">ثبت تصحیح</button>
                                </form>
                            ` : attempt.grading_status === "manual_review" ? '<p>پاسخ متنی برای تصحیح وجود ندارد.</p>' : ""}
                        </article>`;
                    }).join("") || '<p class="empty-state">هنوز دانشجویی در این آزمون شرکت نکرده است.</p>'}
                `;
                questionPanel.querySelector("[data-close-questions]").addEventListener("click", () => { questionPanel.hidden = true; });
                questionPanel.querySelectorAll("[data-attempt-grade-form]").forEach((gradeForm) => {
                    gradeForm.addEventListener("submit", async (event) => {
                        event.preventDefault();
                        const attemptId = Number(gradeForm.dataset.attemptGradeForm);
                        const grades = [...gradeForm.querySelectorAll("[data-grade-points]")].map((input) => {
                            const answerId = Number(input.dataset.gradePoints);
                            return {
                                answer_id: answerId,
                                points: input.value,
                                feedback: gradeForm.querySelector(`[data-grade-feedback="${answerId}"]`)?.value || "",
                            };
                        });
                        const button = gradeForm.querySelector("button[type=submit]");
                        button.disabled = true;
                        try {
                            await api.gradeExamAttempt(attemptId, grades);
                            status("تصحیح پاسخ‌ها با موفقیت ثبت شد.", "success");
                            await openAttempts(examId);
                        } catch (error) {
                            status(error.message || "ثبت تصحیح ناموفق بود.", "error");
                            button.disabled = false;
                        }
                    });
                });
            } catch (error) {
                questionPanel.textContent = error.message || "دریافت پاسخ‌ها ناموفق بود.";
            }
        };

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const offeringId = Number(offeringSelect.value);
            const date = form.elements.exam_date.value;
            if (!offeringId || !date) {
                status("کلاس و تاریخ امتحان را مشخص کنید.", "error");
                return;
            }
            const startValue = form.elements.starts_at.value;
            const durationValue = form.elements.duration_minutes.value;
            const button = form.querySelector("[data-exam-submit]");
            button.disabled = true;
            try {
                await api.createExam({
                    offering_id: offeringId,
                    exam_date: date,
                    exam_type_id: typeSelect.value || null,
                    starts_at: toIso(startValue),
                    duration_minutes: durationValue ? Number(durationValue) : null,
                });
                form.reset();
                status("امتحان با موفقیت ثبت شد. برای آزمون مجازی، سؤال‌ها را تعریف و سپس منتشر کنید.", "success");
                await load();
            } catch (error) {
                status(error.message || "ثبت امتحان انجام نشد.", "error");
            } finally {
                button.disabled = false;
            }
        });

        body.addEventListener("click", async (event) => {
            const update = event.target.closest("[data-update-exam]");
            const remove = event.target.closest("[data-delete-exam]");
            const questions = event.target.closest("[data-exam-questions]");
            const attempts = event.target.closest("[data-exam-attempts]");
            const publish = event.target.closest("[data-publish-exam]");
            if (attempts) {
                await openAttempts(Number(attempts.dataset.examAttempts));
                questionPanel.scrollIntoView({ behavior: "smooth", block: "start" });
                return;
            }
            if (questions) {
                await openQuestions(Number(questions.dataset.examQuestions));
                questionPanel.scrollIntoView({ behavior: "smooth", block: "start" });
                return;
            }
            if (publish) {
                const examId = Number(publish.dataset.publishExam);
                if (!window.confirm("پس از انتشار، زمان و سؤال‌های آزمون قفل می‌شوند. آزمون منتشر شود؟")) return;
                publish.disabled = true;
                try {
                    await api.publishExam(examId);
                    status("آزمون منتشر شد و دانشجویان واجد شرایط می‌توانند در زمان تعیین‌شده وارد شوند.", "success");
                    await load();
                } catch (error) {
                    status(error.message || "انتشار آزمون انجام نشد.", "error");
                    publish.disabled = false;
                }
                return;
            }
            if (!update && !remove) return;
            const button = update || remove;
            const row = button.closest("[data-exam-row]");
            const examId = Number(button.dataset.updateExam || button.dataset.deleteExam);
            button.disabled = true;
            try {
                if (update) {
                    const startValue = row.querySelector("[data-edit-start]").value;
                    const durationValue = row.querySelector("[data-edit-duration]").value;
                    const date = row.querySelector("[data-edit-date]").value;
                    if (!date) throw new Error("تاریخ امتحان الزامی است.");
                    await api.updateExam(examId, {
                        exam_date: date,
                        exam_type_id: row.querySelector("[data-edit-type]").value || null,
                        starts_at: toIso(startValue),
                        duration_minutes: durationValue ? Number(durationValue) : null,
                    });
                    status("برنامه امتحان اصلاح شد.", "success");
                } else {
                    if (!window.confirm("این برنامه امتحان حذف شود؟")) {
                        button.disabled = false;
                        return;
                    }
                    await api.deleteExam(examId);
                    status("برنامه امتحان حذف شد.", "success");
                }
                await load();
            } catch (error) {
                status(error.message || "عملیات انجام نشد.", "error");
                button.disabled = false;
            }
        });

        root.querySelector("[data-refresh-exams]").addEventListener("click", load);
        load();
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init, { once: true });
    } else {
        init();
    }
    document.addEventListener("portal:content-loaded", init);
})();
