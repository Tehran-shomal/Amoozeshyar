"""Derived academic metrics kept in sync with recorded course grades."""

import logging
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.core.enrollment.services import active_enrollments
from apps.core.models import Constant, Enrollment, Grade, Notification, Student, UserAccount
from apps.core.system_settings.reader import get_system_setting

logger = logging.getLogger(__name__)

ZERO = Decimal("0")
TWO_PLACES = Decimal("0.01")


def notify_grade_change(grade_id, *, correction=False):
    """Create an in-app notification for the student after a grade is published or corrected."""
    try:
        grade = Grade.objects.select_related(
            "enrollment__student__person",
            "enrollment__offering__lesson",
            "enrollment__offering__term",
        ).get(pk=grade_id)
        student_person_id = grade.enrollment.student.person_id
        student_account = (
            UserAccount.objects.filter(
                person_id=student_person_id,
                role__role_name="student",
                is_active=True,
            )
            .order_by("pk")
            .first()
        )
        notification_type = Constant.objects.filter(
            category="notification_type", code="grade"
        ).first()
        if student_account is None or notification_type is None:
            logger.warning(
                "Grade notification skipped: student account or grade notification type is missing (grade_id=%s).",
                grade_id,
            )
            return False

        lesson = grade.enrollment.offering.lesson.title
        term = grade.enrollment.offering.term.term_code
        title = "اصلاح نمره نهایی" if correction else "نمره نهایی شد"
        message = (
            f"نمره درس «{lesson}» در نیمسال {term} "
            f"{'اصلاح شد' if correction else 'نهایی شد'}. "
            f"نمره ثبت‌شده: {grade.score} از ۲۰."
        )
        Notification.objects.create(
            user=student_account,
            title=title,
            message=message,
            notification_type=notification_type,
            sent_at=timezone.now(),
        )
        return True
    except (DatabaseError, Grade.DoesNotExist):
        logger.exception("Could not create grade notification (grade_id=%s).", grade_id)
        return False


def _grade_rows(student):
    """Return one latest grade row per active enrollment."""
    rows = (
        active_enrollments(
            Enrollment.objects.filter(student=student).select_related(
                "status", "offering__term", "offering__lesson"
            )
        )
        # Select the latest row even when its score is blank. Filtering out
        # null scores here would incorrectly resurrect an older value after
        # a newer draft/cleared row was created.
        .values(
            "EnrollmentId", "offering__term_id", "offering__term__end_date",
            "offering__lesson_id", "offering__lesson__theory_units",
            "offering__lesson__practical_units", "grades__id", "grades__score",
            "grades__status",
        )
        .order_by("EnrollmentId", "grades__id")
    )
    by_enrollment = {}
    for row in rows:
        by_enrollment[row["EnrollmentId"]] = row
    return list(by_enrollment.values())


def _weighted_average(rows):
    weighted_total = ZERO
    total_units = 0
    for row in rows:
        score = row["grades__score"]
        if score is None or row["grades__status"] != "finalized":
            continue
        units = (row["offering__lesson__theory_units"] or 0) + (row["offering__lesson__practical_units"] or 0)
        if units <= 0:
            continue
        weighted_total += score * units
        total_units += units
    if not total_units:
        return None
    return (weighted_total / Decimal(total_units)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_student_academic_metrics(student):
    """Calculate persisted metrics without writing, suitable for audits/dry-runs."""
    rows = _grade_rows(student)
    total_gpa = _weighted_average(rows)
    minimum_passing_grade = get_system_setting("minimum_passing_grade", default=Decimal("10"), cast=Decimal)
    passed_units_by_lesson = {}
    for row in rows:
        score = row["grades__score"]
        if (
            row["grades__status"] == "finalized"
            and score is not None
            and score >= minimum_passing_grade
        ):
            passed_units_by_lesson[row["offering__lesson_id"]] = (
                (row["offering__lesson__theory_units"] or 0) + (row["offering__lesson__practical_units"] or 0)
            )
    passed_units = sum(passed_units_by_lesson.values())

    today = timezone.localdate()
    graded_rows_by_term = defaultdict(list)
    for row in rows:
        if row["grades__score"] is not None and row["grades__status"] == "finalized":
            graded_rows_by_term[row["offering__term_id"]].append(row)
    term_ids = set(active_enrollments(Enrollment.objects.filter(student=student)).values_list("offering__term_id", flat=True))
    completed_term_candidates = []
    if term_ids:
        from apps.core.models import Term
        for term in Term.objects.filter(pk__in=term_ids, end_date__lt=today):
            active_count = active_enrollments(Enrollment.objects.filter(student=student, offering__term=term)).count()
            graded_count = len(graded_rows_by_term.get(term.pk, ()))
            if active_count and active_count == graded_count:
                term_gpa = _weighted_average(graded_rows_by_term[term.pk])
                if term_gpa is not None:
                    completed_term_candidates.append((term.end_date, term.pk, term_gpa))

    previous_term_gpa = (
        max(completed_term_candidates, key=lambda item: (item[0], item[1]))[2]
        if completed_term_candidates else student.previous_term_gpa
    )
    return {
        "total_gpa": total_gpa,
        "previous_term_gpa": previous_term_gpa,
        "passed_units": passed_units,
    }


@transaction.atomic
def refresh_student_academic_metrics(student_or_id):
    """Recalculate and persist GPA and passed units from active enrollments."""
    student_id = getattr(student_or_id, "pk", student_or_id)
    student = Student.objects.select_for_update().get(pk=student_id)
    metrics = calculate_student_academic_metrics(student)
    changed_fields = []
    for field, value in metrics.items():
        if getattr(student, field) != value:
            setattr(student, field, value)
            changed_fields.append(field)
    if changed_fields:
        student.save(update_fields=changed_fields)
    return student
