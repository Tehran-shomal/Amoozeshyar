from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, models
from django.db.migrations.loader import MigrationLoader
from django.db.models import Count


class Command(BaseCommand):
    help = "بررسی سلامت ساختار، مهاجرت‌ها و یکپارچگی داده‌های دیتابیس"

    def handle(self, *args, **options):
        errors = []
        warnings = []
        managed_models = [
            model
            for model in apps.get_models()
            if not model._meta.proxy and model._meta.managed
        ]
        tables = set(connection.introspection.table_names())
        missing_tables = [
            model._meta.db_table
            for model in managed_models
            if model._meta.db_table not in tables
        ]
        if missing_tables:
            errors.append(f"جدول‌های مفقود: {', '.join(sorted(set(missing_tables)))}")

        loader = MigrationLoader(connection)
        pending = [
            node for node in loader.graph.leaf_nodes()
            if node not in loader.applied_migrations
        ]
        if pending:
            errors.append(f"مهاجرت‌های اجرا‌نشده: {pending}")

        row_total = 0
        for model in managed_models:
            if model._meta.db_table in tables:
                row_total += model._base_manager.count()

        self.stdout.write(f"مدل‌های بررسی‌شده: {len(managed_models)}")
        self.stdout.write(f"جدول‌های موجود: {len(set(m._meta.db_table for m in managed_models) & tables)}")
        self.stdout.write(f"مجموع رکوردهای مدل‌ها: {row_total}")

        if connection.vendor == "sqlite":
            with connection.cursor() as cursor:
                integrity = cursor.execute("PRAGMA integrity_check").fetchone()[0]
                foreign_key_errors = cursor.execute("PRAGMA foreign_key_check").fetchall()
            if integrity != "ok":
                errors.append(f"SQLite integrity_check: {integrity}")
            if foreign_key_errors:
                errors.append(f"تخلف‌های کلید خارجی SQLite: {foreign_key_errors[:10]}")
            self.stdout.write(f"SQLite integrity_check: {integrity}")
            self.stdout.write(f"SQLite foreign-key violations: {len(foreign_key_errors)}")

        category_errors = []
        duplicate_errors = []
        blank_warnings = []
        for model in managed_models:
            manager = model._base_manager
            for field in model._meta.local_fields:
                if isinstance(field, models.ForeignKey) and field.remote_field.model.__name__ == "Constant":
                    limit = field.get_limit_choices_to()
                    if not limit:
                        continue
                    for obj in manager.exclude(**{f"{field.name}__isnull": True}).only(
                        model._meta.pk.name, field.name
                    ).iterator():
                        target_id = getattr(obj, field.attname)
                        target = field.remote_field.model._base_manager.filter(pk=target_id)
                        valid = target.filter(**limit).exists() if isinstance(limit, dict) else target.filter(limit).exists()
                        if not valid:
                            category_errors.append(
                                f"{model.__name__}.{field.name} pk={obj.pk} constant_id={target_id}"
                            )
                            if len(category_errors) >= 30:
                                break
                if isinstance(field, (models.CharField, models.TextField)) and not field.null and not field.blank:
                    count = manager.filter(**{field.name: ""}).count()
                    if count:
                        blank_warnings.append(f"{model.__name__}.{field.name}: {count}")

            unique_groups = list(model._meta.unique_together)
            unique_groups.extend(
                tuple(constraint.fields)
                for constraint in model._meta.constraints
                if isinstance(constraint, models.UniqueConstraint)
                and constraint.fields
                and constraint.condition is None
            )
            for fields in unique_groups:
                duplicates = list(
                    manager.values(*fields)
                    .annotate(_audit_count=Count(model._meta.pk.name))
                    .filter(_audit_count__gt=1)[:5]
                )
                if duplicates:
                    duplicate_errors.append(f"{model.__name__}{fields}: {duplicates}")

        if category_errors:
            errors.append("مقادیر ثابت با دسته نامعتبر: " + "; ".join(category_errors))
        if duplicate_errors:
            errors.append("تکرار در قیدهای یکتا: " + "; ".join(duplicate_errors))
        if blank_warnings:
            warnings.extend(blank_warnings)

        self.stdout.write(f"تعداد خطاهای دسته‌بندی Constant: {len(category_errors)}")
        self.stdout.write(f"تعداد نقض‌های یکتایی: {len(duplicate_errors)}")
        self.stdout.write(f"فیلدهای متنی اجباری خالی: {len(blank_warnings)}")

        for warning in warnings:
            self.stdout.write(self.style.WARNING(f"هشدار: {warning}"))
        for error in errors:
            self.stderr.write(self.style.ERROR(f"خطا: {error}"))

        if errors:
            raise CommandError(f"بررسی دیتابیس با {len(errors)} خطای بحرانی پایان یافت.")
        self.stdout.write(self.style.SUCCESS("بررسی ساختار و یکپارچگی دیتابیس موفق بود."))
        if warnings:
            self.stdout.write(self.style.WARNING(f"تعداد هشدارهای غیرمسدودکننده: {len(warnings)}"))
