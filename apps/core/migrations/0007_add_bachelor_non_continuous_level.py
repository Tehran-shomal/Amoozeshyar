from django.db import migrations


def add_bachelor_non_continuous_level(apps, schema_editor):
    Constant = apps.get_model("core", "Constant")

    Constant.objects.get_or_create(
        category="educational_level",
        code="bachelor_non_continuous",
        defaults={
            "label": "کارشناسی ناپیوسته",
            "is_active": True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_academicmanagementscope"),
    ]

    operations = [
        migrations.RunPython(
            add_bachelor_non_continuous_level,
            migrations.RunPython.noop,
        ),
    ]