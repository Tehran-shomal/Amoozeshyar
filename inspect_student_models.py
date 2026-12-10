import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.apps import apps

for model_name in ["Student", "UserAccount"]:
    model = next(
        m for m in apps.get_models()
        if m.__name__ == model_name
    )

    print(f"\n{'=' * 20} {model_name} {'=' * 20}")

    for field in model._meta.get_fields():
        if hasattr(field, "column"):
            print({
                "name": field.name,
                "type": field.get_internal_type(),
                "null": getattr(field, "null", None),
                "blank": getattr(field, "blank", None),
                "unique": getattr(field, "unique", None),
                "default": str(getattr(field, "default", None)),
                "related_model": (
                    field.related_model.__name__
                    if getattr(field, "related_model", None)
                    else None
                ),
            })

    print("Constraints:")
    for constraint in model._meta.constraints:
        print(constraint)