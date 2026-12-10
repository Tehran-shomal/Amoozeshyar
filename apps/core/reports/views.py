import csv
import re

from django.db.models import Count, OuterRef, Subquery, Sum
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

from apps.core.accounts.services import current_student
from apps.core.api import APIError, error_response
from apps.core.models import Attendance, Enrollment, Grade, Payment


def _get_academic_summary(request):
    if not request.user.is_authenticated:
        raise APIError("authentication_required", "Authentication is required.", 401)
    try:
        student = current_student(request.user)
    except APIError as exc:
        raise

    enrollments = Enrollment.objects.filter(student=student)
    latest_grade_id = Grade.objects.filter(
        enrollment_id=OuterRef("enrollment_id")
    ).order_by("-pk").values("pk")[:1]
    grades = Grade.objects.filter(
        enrollment__student=student,
        pk=Subquery(latest_grade_id),
        status=Grade.Status.FINALIZED,
    )
    attendance = Attendance.objects.filter(enrollment__student=student)
    payments = Payment.objects.filter(student=student)
    grade_count = grades.count()
    scored = [float(value) for value in grades.exclude(score__isnull=True).values_list("score", flat=True)]
    attendance_counts = {row["attendance_status__code"] or "unknown": row["total"] for row in attendance.values("attendance_status__code").annotate(total=Count("id"))}
    paid = payments.aggregate(total=Sum("amount"))["total"]
    return {
        "student_code": student.student_code,
        "enrollments": enrollments.count(),
        "grades_recorded": grade_count,
        "average_grade": round(sum(scored) / len(scored), 2) if scored else None,
        "attendance_sessions": attendance.count(),
        "attendance_by_status": attendance_counts,
        "payment_count": payments.count(),
        "payment_total": str(paid or 0),
    }


@require_GET
def academic_summary_view(request):
    try:
        summary = _get_academic_summary(request)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"summary": summary})


@require_GET
def academic_summary_csv_view(request):
    try:
        summary = _get_academic_summary(request)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response.write("\ufeff")  # Excel detects UTF-8 Persian text correctly.
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "_", str(summary["student_code"]))
    response["Content-Disposition"] = f'attachment; filename="academic-summary-{safe_code}.csv"'
    writer = csv.writer(response)

    def safe_cell(value):
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + value
        return value
    writer.writerow(["metric", "value"])
    labels = {
        "student_code": "کد دانشجویی",
        "enrollments": "تعداد انتخاب واحدها",
        "grades_recorded": "تعداد نمرات ثبت‌شده",
        "average_grade": "میانگین نمرات",
        "attendance_sessions": "تعداد جلسات حضور و غیاب",
        "payment_count": "تعداد پرداخت‌ها",
        "payment_total": "مجموع مبالغ پرداخت‌شده",
    }
    for key, label in labels.items():
        writer.writerow([label, safe_cell(summary[key]) if summary[key] is not None else ""])
    writer.writerow(["وضعیت حضور و غیاب", "تعداد"])
    for status, count in sorted(summary["attendance_by_status"].items()):
        writer.writerow([safe_cell(status), count])
    return response
