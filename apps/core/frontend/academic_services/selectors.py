"""Database-backed page contexts for Shahsavand's and Omid's routes."""

from decimal import Decimal

from django.db.models import Q

from apps.core import models as m
from apps.core.enrollment.services import active_enrollments as filter_active_enrollments
from apps.core.system_settings.reader import get_system_setting
from ..common import active_enrollment_rows, display, form_for, table, term_code_display
from .forms import (
    CertificateForm,
    CreditTransferForm,
    GraduationReviewForm,
    GuestRequestForm,
    MessageForm,
    ServiceRequestForm,
    SupportForm,
    SurveyForm,
)
from .pages import OMID_PAGES, SHAHSAVAND_PAGES


def _omid_page(slug, student, term, request):
    if slug in {"requests", "education-certificate", "graduation-certificate"}:
        rows = m.StudentServiceRequest.objects.filter(service_requester=student).select_related(
            "service_request_kind", "service_decision_state")
        form_class = ServiceRequestForm
        if slug != "requests":
            rows = rows.filter(service_request_kind__code="certificate")
            form_class = CertificateForm
        rows = list(rows.order_by("-student_service_case_key"))
        requests_table = table(
            "پیگیری درخواست‌ها", ["شناسه", "نوع درخواست", "توضیحات", "وضعیت"],
            ((x.pk, x.service_request_kind, x.service_request_data, x.service_decision_state)
             for x in rows))
        for row, item in zip(requests_table["rows"], rows):
            row.update(action="student-service-detail", id=item.pk, action_label="جزئیات")
        requests_table["has_actions"] = True
        requests_table["action_type"] = "student-service-detail"
        return {"form": form_for(form_class, request, student, term),
            "form_title": "ثبت درخواست خدمات دانشجویی",
            "student_service_api_form": True,
            "student_service_detail_panel": True,
            "tables": [requests_table]}

    if slug == "transcript":
        active_ids = filter_active_enrollments(
            m.Enrollment.objects.filter(student=student)
        ).values("pk")
        grade_rows = m.Grade.objects.filter(enrollment_id__in=active_ids).select_related(
            "enrollment__offering__lesson", "enrollment__offering__term"
        ).order_by("enrollment_id", "pk")
        latest_by_enrollment = {}
        for grade in grade_rows:
            latest_by_enrollment[grade.enrollment_id] = grade
        grouped = {}
        minimum_passing_grade = get_system_setting(
            "minimum_passing_grade", default=Decimal("10"), cast=Decimal
        )
        for grade in latest_by_enrollment.values():
            if grade.status != m.Grade.Status.FINALIZED:
                continue
            offering = grade.enrollment.offering
            lesson = offering.lesson
            credits = (lesson.theory_units or 0) + (lesson.practical_units or 0)
            bucket = grouped.setdefault(offering.term_id, {
                "term": offering.term, "grades": [], "credits": 0,
                "graded_credits": 0, "weighted_score": Decimal("0"),
                "passed_units": 0, "passed_lessons": set(),
            })
            bucket["grades"].append({
                "lesson_code": lesson.lesson_code, "lesson_title": lesson.title,
                "score": grade.score, "credits": credits,
                "result": ("در انتظار نمره" if grade.score is None else
                           "قبول" if grade.score >= minimum_passing_grade else "مردود"),
            })
            bucket["credits"] += credits
            if grade.score is not None:
                bucket["graded_credits"] += credits
                bucket["weighted_score"] += grade.score * credits
            if grade.score is not None and grade.score >= minimum_passing_grade and lesson.pk not in bucket["passed_lessons"]:
                bucket["passed_lessons"].add(lesson.pk)
                bucket["passed_units"] += credits
        transcript_terms = []
        for bucket in sorted(grouped.values(), key=lambda item: item["term"].start_date, reverse=True):
            transcript_terms.append({
                "term_code": bucket["term"].term_code,
                "academic_year": bucket["term"].academic_year,
                "grades": sorted(bucket["grades"], key=lambda item: item["lesson_code"]),
                "credits": bucket["credits"],
                "graded_credits": bucket["graded_credits"],
                "passed_units": bucket["passed_units"],
                "gpa": (bucket["weighted_score"] / bucket["graded_credits"]).quantize(Decimal("0.01")) if bucket["graded_credits"] else None,
            })

        # Graded virtual-exam results are shown as assessment records, not
        # silently promoted to final course grades or included in GPA.
        exam_attempts = m.ExamAttempt.objects.filter(
            student=student,
            status=m.ExamAttempt.Status.SUBMITTED,
            grading_status=m.ExamAttempt.GradingStatus.GRADED,
        ).select_related(
            "exam__offering__lesson", "exam__offering__term"
        ).order_by("-exam__offering__term__start_date", "-submitted_at", "-pk")
        exam_results_by_term = {}
        for attempt in exam_attempts:
            term_obj = attempt.exam.offering.term
            bucket = exam_results_by_term.setdefault(term_obj.pk, {
                "term_code": term_obj.term_code,
                "academic_year": term_obj.academic_year,
                "results": [],
            })
            bucket["results"].append({
                "course": attempt.exam.offering.lesson.title,
                "exam_date": attempt.exam.exam_date,
                "submitted_at": attempt.submitted_at,
                "earned_points": attempt.earned_points,
                "max_points": attempt.max_points,
                "feedback_available": attempt.answers.filter(feedback__gt="").exists(),
            })
        exam_result_terms = list(exam_results_by_term.values())

        return {
            "transcript_summary": [
                ("معدل کل", display(student.total_gpa)),
                ("معدل نیمسال قبل", display(student.previous_term_gpa)),
                ("واحد گذرانده", student.passed_units),
                ("وضعیت تحصیلی", "مشروط" if student.is_on_probation else "عادی"),
                ("حداکثر واحد مجاز", student.max_allowed_units),
            ],
            "transcript_terms": transcript_terms,
            "exam_result_terms": exam_result_terms,
        }

    if slug == "attendance":
        rows = m.Attendance.objects.filter(
            enrollment__student=student, enrollment__offering__term=term
        ).select_related("enrollment__offering__lesson", "attendance_status").order_by(
            "session_date", "enrollment__offering__lesson__lesson_code", "session_number"
        )
        summary = {}
        for record in rows:
            label = record.attendance_status.label if record.attendance_status_id else "بدون وضعیت"
            summary[label] = summary.get(label, 0) + 1
        return {
            "facts": [("تعداد جلسات ثبت‌شده", rows.count())] + [
                (label, count) for label, count in sorted(summary.items())
            ],
            "tables": [table("جزئیات حضور و غیاب", ["درس", "جلسه", "تاریخ", "وضعیت", "ساعت ثبت", "توضیحات"],
                ((x.enrollment.offering.lesson.title, x.session_number, x.session_date,
                  x.attendance_status, x.attendance_time, x.description) for x in rows))],
        }

    if slug == "academic-activities":
        active_enrollments = list(active_enrollment_rows(student, term).select_related("offering__lesson"))
        changes = m.EducationalChangeLog.objects.filter(student=student).select_related(
            "change_type").order_by("-changed_at")[:8]
        return {
            "page_subtitle": (
                f"نیمسال {term_code_display(term)} • {student.person.full_name} • اطلاعات ثبت‌شده"
            ),
            "activity_summary": [
                ("درس‌های ثبت‌شده", len(active_enrollments)),
                ("واحدهای فعال", sum(
                    row.offering.lesson.theory_units + row.offering.lesson.practical_units
                    for row in active_enrollments
                )),
                ("وضعیت دانشجو", display(student.status)),
            ],
            "recent_activities": changes,
            "activity_links": [
                {"slug": "schedule", "title": "برنامه هفتگی کامل", "text": "نمایش برنامهٔ نیمسال"},
                {"slug": "attendance", "title": "حضور و غیاب درس‌ها", "text": "وضعیت حضور در کلاس‌ها"},
                {"slug": "exam-card", "title": "کارت ورود به جلسه امتحان", "text": "برنامهٔ امتحانات"},
                {"slug": "calendar", "title": "تقویم آموزشی ترم", "text": "مهلت‌های ثبت‌نام و امتحان"},
            ],
        }

    if slug == "exam-card":
        active_enrollments = active_enrollment_rows(student, term)
        evaluated_ids = m.TeacherSurvey.objects.filter(
            enrollment__in=active_enrollments).values_list("enrollment_id", flat=True)
        unfinished_evaluation = active_enrollments.exclude(pk__in=evaluated_ids).exists()
        exam_enrollments = active_enrollments.select_related(
            "status", "offering__lesson", "offering__classroom", "offering__term"
        ).order_by("offering__exam_date", "offering__exam_time", "offering__lesson__lesson_code")
        exam_map = {}
        for exam in m.Exam.objects.filter(offering_id__in=exam_enrollments.values("offering_id")).order_by("exam_date", "pk"):
            exam_map.setdefault(exam.offering_id, []).append(exam)
        exam_rows = []
        for enrollment in exam_enrollments:
            explicit_exams = exam_map.get(enrollment.offering_id, [])
            if explicit_exams:
                exam_rows.extend({"enrollment": enrollment, "exam": exam} for exam in explicit_exams)
            else:
                exam_rows.append({"enrollment": enrollment, "exam": None})
        blockers = []
        if student.tuition_debt and student.tuition_debt > 0:
            blockers.append("بدهی شهریه در پرونده ثبت شده است.")
        if unfinished_evaluation:
            blockers.append("ارزشیابی یک یا چند درس تکمیل نشده است.")
        if exam_enrollments.filter(offering__exam_date__isnull=True).exists():
            blockers.append("زمان امتحان یک یا چند درس هنوز در سامانه ثبت نشده است.")
        return {
            "exam_card": {"enrollments": exam_enrollments, "rows": exam_rows, "blockers": blockers},
            "printable": True,
        }

    if slug == "student-card":
        return {"printable": True}

    if slug == "support":
        rows = list(m.Ticket.objects.filter(
            creator=request.user, parent__isnull=True
        ).select_related("status", "category").order_by("-created_at"))
        tickets_table = table(
            "پیگیری پشتیبانی", ["شناسه", "موضوع", "متن", "وضعیت"],
            ((x.pk, x.subject, x.content, x.status) for x in rows))
        for item, ticket in zip(tickets_table["rows"], rows):
            item.update(action="ticket-detail", id=ticket.pk, action_label="مشاهده گفتگو")
        tickets_table["has_actions"] = True
        tickets_table["action_type"] = "ticket-detail"
        return {
            "form": form_for(SupportForm, request, student, term),
            "form_title": "ثبت تیکت جدید",
            "support_api_form": True,
            "tables": [tickets_table],
            "support_ticket_panel": True,
        }

    return {"notice": "از منوی سامانه بخش موردنظر را انتخاب کنید."}


def _shahsavand_page(slug, student, term, request):
    if slug == "credit-transfer":
        rows = list(m.CreditTransferRequest.objects.filter(student=student).select_related(
            "status").order_by("-request_date"))
        requests_table = table(
            "درخواست‌های تطبیق واحد", ["شناسه", "دانشگاه مبدأ", "تاریخ ثبت", "وضعیت"],
            ((item.pk, item.source_university, item.request_date, item.status) for item in rows))
        for row, item in zip(requests_table["rows"], rows):
            row.update(action="credit-transfer-detail", id=item.pk, action_label="جزئیات")
        requests_table["has_actions"] = True
        requests_table["action_type"] = "credit-transfer-detail"
        return {
            "form": form_for(CreditTransferForm, request, student, term),
            "form_title": "ثبت درخواست تطبیق واحد",
            "form_submit_label": "ثبت درخواست",
            "credit_transfer_api_form": True,
            "credit_transfer_request_panel": True,
            "tables": [requests_table],
        }
    if slug == "guest-request":
        rows = list(m.TransferRequest.objects.filter(student=student).select_related(
            "review_status").order_by("-created_at"))
        requests_table = table(
            "درخواست‌های مهمانی", ["شناسه", "مقصد", "تاریخ ثبت", "وضعیت"],
            ((x.pk, x.destination_university, x.created_at, x.review_status) for x in rows))
        for item, transfer_request in zip(requests_table["rows"], rows):
            item.update(action="transfer-detail", id=transfer_request.pk, action_label="جزئیات")
        requests_table["has_actions"] = True
        requests_table["action_type"] = "transfer-detail"
        return {
            "form": form_for(GuestRequestForm, request, student, term),
            "form_title": "ثبت درخواست مهمانی",
            "form_submit_label": "ارسال درخواست",
            "transfer_request_api_form": True,
            "transfer_request_panel": True,
            "tables": [requests_table],
        }
    if slug in {"evaluation", "evaluation-form"}:
        rows = m.TeacherSurvey.objects.filter(
            enrollment__student=student, enrollment__offering__term=term
        ).select_related("enrollment__offering__teacher__person", "enrollment__offering__lesson")
        return {"form": form_for(SurveyForm, request, student, term), "tables": [table(
            "ارزشیابی‌های ثبت‌شده", ["درس", "استاد", "امتیاز", "دیدگاه"],
            ((x.enrollment.offering.lesson.title, x.enrollment.offering.teacher.person.full_name,
              x.overall_rating, x.comment) for x in rows))]}
    if slug == "messages":
        form = form_for(MessageForm, request, student, term)
        sender_account = m.UserAccount.objects.filter(
            person=request.user, is_active=True, role__is_active=True
        ).order_by("pk").first()
        return {
            "form": form,
            "form_title": "ارسال پیام آموزشی",
            "form_submit_label": "ارسال پیام",
            "communications_api_form": True,
            "communication_sender_account_id": sender_account.pk if sender_account else "",
            "communications_center": True,
        }
    rows = m.GraduationAudit.objects.filter(student=student).select_related(
        "graduation_status", "curriculum")
    return {"form": form_for(GraduationReviewForm, request, student, term),
        "form_title": "درخواست بررسی فارغ‌التحصیلی",
        "notice": "ثبت درخواست به معنی تأیید فارغ‌التحصیلی نیست؛ نتیجه توسط آموزش اعلام می‌شود.",
        "tables": [table("نتیجه بررسی آموزش", ["تاریخ", "واحد باقیمانده", "وضعیت"],
            ((x.audit_date, x.remaining_units, x.graduation_status) for x in rows))],
        "student_service_detail_panel": True}


def build(slug, student, term, request):
    """Dispatch pages to the contributor's existing selectors in this group."""
    if slug in OMID_PAGES:
        return _omid_page(slug, student, term, request)
    if slug in SHAHSAVAND_PAGES:
        return _shahsavand_page(slug, student, term, request)
    return {"notice": "از منوی سامانه بخش موردنظر را انتخاب کنید."}
