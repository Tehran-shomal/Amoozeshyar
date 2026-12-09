"""Safe tuition quote calculation using only explicitly approved fee schedules."""
from decimal import Decimal

from apps.core.models import TuitionFeeSchedule


class TuitionRateNotConfigured(ValueError):
    """Raised when an authoritative, active tariff is not available."""


def calculate_course_tuition(student, term, lesson):
    """Calculate one course's base tuition; never invent missing rates or post a charge."""
    if not student.educational_level_id or not student.field_id:
        raise TuitionRateNotConfigured("Student educational level and field must be configured.")
    if not lesson.lesson_type_id:
        raise TuitionRateNotConfigured("Course lesson type is not configured.")

    schedule = TuitionFeeSchedule.objects.filter(
        term=term,
        educational_level_id=student.educational_level_id,
        field_id=student.field_id,
        lesson_type_id=lesson.lesson_type_id,
        is_active=True,
        approved_by__isnull=False,
        approved_at__isnull=False,
    ).first()
    if schedule is None or not schedule.is_configured:
        raise TuitionRateNotConfigured(
            "No approved active tuition schedule exists for this term, level, field and lesson type."
        )

    theory_units = lesson.theory_units or 0
    practical_units = lesson.practical_units or 0
    theory_amount = Decimal(theory_units) * schedule.theory_unit_rate
    practical_amount = Decimal(practical_units) * schedule.practical_unit_rate
    return {
        "lesson_id": lesson.pk,
        "lesson_code": lesson.lesson_code,
        "lesson_title": lesson.title,
        "term_id": term.pk,
        "schedule_id": schedule.pk,
        "currency": schedule.currency_code,
        "theory_units": theory_units,
        "practical_units": practical_units,
        "theory_unit_rate": str(schedule.theory_unit_rate),
        "practical_unit_rate": str(schedule.practical_unit_rate),
        "theory_amount": str(theory_amount),
        "practical_amount": str(practical_amount),
        "total": str(theory_amount + practical_amount),
        "is_invoice": False,
        "posted_to_ledger": False,
    }
