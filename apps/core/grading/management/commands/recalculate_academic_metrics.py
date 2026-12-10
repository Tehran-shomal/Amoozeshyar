"""Audit or backfill derived GPA and passed-unit metrics for students."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.grading.services import calculate_student_academic_metrics
from apps.core.models import Student


class Command(BaseCommand):
    help = "Audit student academic metrics; use --apply to persist recalculated values."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Persist calculated values (default is dry-run).")
        parser.add_argument("--student-code", help="Limit the operation to one student code.")

    def handle(self, *args, **options):
        students = Student.objects.select_related("person").order_by("student_code")
        if options["student_code"]:
            students = students.filter(student_code=options["student_code"])
            if not students.exists():
                raise CommandError(f"Student code not found: {options['student_code']}")
        changed_students = 0
        changed_values = 0
        with transaction.atomic():
            for student in students.iterator(chunk_size=200):
                metrics = calculate_student_academic_metrics(student)
                differences = {
                    field: (getattr(student, field), value)
                    for field, value in metrics.items()
                    if getattr(student, field) != value
                }
                if not differences:
                    continue
                changed_students += 1
                changed_values += len(differences)
                if options["apply"]:
                    for field, (_, value) in differences.items():
                        setattr(student, field, value)
                    student.save(update_fields=list(differences))
                self.stdout.write(
                    f"{student.student_code}: " + ", ".join(
                        f"{field}={old!s} -> {new!s}" for field, (old, new) in differences.items()
                    )
                )
            if not options["apply"]:
                transaction.set_rollback(True)
        mode = "اعمال شد" if options["apply"] else "فقط بررسی شد؛ تغییری در دیتابیس ثبت نشد"
        self.stdout.write(self.style.SUCCESS(
            f"{mode}. دانشجویان نیازمند اصلاح: {changed_students}؛ فیلدهای متفاوت: {changed_values}."
        ))
