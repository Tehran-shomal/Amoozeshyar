"""Role-aware resource catalogue for the management workspace."""

from apps.core.accounts.services import current_account_role

RESOURCES = [
    ("faculties", "دانشکده‌ها", "ساختار دانشکده‌ها", "/api/academic_structure/faculties/"),
    ("departments", "گروه‌های آموزشی", "گروه‌ها و محدوده‌های آموزشی", "/api/academic_structure/departments/"),
    ("fields", "رشته‌ها و گرایش‌ها", "فهرست رشته‌های تحصیلی", "/api/academic_structure/fields/"),
    ("lessons", "درس‌ها", "اطلاعات دروس و واحدها", "/api/academic_structure/lessons/"),
    ("prerequisites", "پیش‌نیازها و هم‌نیازها", "روابط پیش‌نیازی دروس", "/api/academic_structure/prerequisites/"),
    ("terms", "نیمسال‌های تحصیلی", "تقویم و وضعیت نیمسال‌ها", "/api/scheduling/terms/"),
    ("offerings", "گروه‌های درسی ارائه‌شده", "گروه‌ها، استاد، ظرفیت و زمان‌بندی", "/api/scheduling/offerings/manage/"),
    ("classrooms", "کلاس‌های فیزیکی", "ساختمان، شماره اتاق، ظرفیت و نوع کلاس", "/api/classroom/"),
    ("people", "فهرست اشخاص", "دایرکتوری اشخاص با رعایت سطح دسترسی", "/api/people/directory/"),
    ("accounts", "حساب‌ها و نقش‌ها", "حساب‌های نقش‌محور فعال", "/api/accounts/role-accounts/"),
    ("scopes", "محدوده‌های مدیریت آموزشی", "محدوده دسترسی مدیران دانشکده و گروه", "/api/campus_operations/admin/academic-scopes/"),
    ("constants", "ثابت‌ها و مقادیر پایه", "دسته‌بندی‌ها و مقادیر مرجع سامانه", "/api/campus_operations/admin/constants/"),
    ("roles", "تعریف نقش‌ها", "نقش‌های تعریف‌شده در سامانه", "/api/campus_operations/admin/roles/"),
    ("lesson-groups", "گروه‌های کلاسی", "گروه‌ها و اعضای کلاس", "/api/campus_operations/lesson-groups/"),
    ("online-classes", "کلاس‌های آنلاین", "کلاس‌های مجازی ثبت‌شده", "/api/campus_operations/online-classes/"),
    ("parking-passes", "مجوزهای پارکینگ", "مجوزهای صادرشده و وضعیت آن‌ها", "/api/campus_operations/parking-passes/"),
    ("exams", "مدیریت امتحانات", "امتحانات و تنظیمات برگزاری", "/api/online_exam/manage/"),
    ("grade-appeals", "صف اعتراض به نمره", "درخواست‌های در انتظار بررسی", "/api/grading/appeals/review-queue/"),
    ("payment-transactions", "مدیریت پرداخت‌ها", "دفتر تراکنش‌ها؛ جستجو و پیگیری وضعیت پرداخت دانشجویان", "/api/tuition/management/payments/"),
    ("finance-overview", "مدیریت مالی", "نمای تجمیعی پرداخت‌ها، مانده اسناد دفترکل و وضعیت تعرفه‌ها", "/api/tuition/management/finance-summary/"),
    ("financial-ledger", "دفترکل مالی", "گردش اسناد ثبت‌شده با فیلترهای تاریخ، نیمسال، نوع و جهت سند و خروجی Excel", "/api/tuition/management/ledger/"),
    ("finance-reconciliation", "کنترل و تطبیق مالی", "شناسایی پرداخت‌های موفق بدون سند دفترکل و مغایرت میان پرداخت و سند ثبت‌شده", "/api/tuition/management/finance-reconciliation/"),
    ("student-account-statements", "صورتحساب دانشجویان", "گردش بدهکار و بستانکار هر دانشجو در هر نیمسال بر اساس اسناد دفترکل", "/api/tuition/management/account-statements/"),
    ("secure-payment", "خدمات پرداخت امن", "وضعیت آمادگی درگاه، تنظیمات اتصال و کنترل‌های ایمنی پرداخت", "/api/tuition/management/secure-payment-status/"),
    ("refunds", "درخواست‌های بازپرداخت", "صف بررسی و تعیین وضعیت درخواست‌های استرداد وجه", "/api/tuition/refunds/review-queue/"),
    ("fee-schedules", "تعرفه‌های شهریه", "تعریف نسخه‌های پیش‌نویس و تصویب تعرفهٔ واحدهای نظری و عملی", "/api/tuition/fee-schedules/"),
    ("teacher-surveys", "گزارش ارزشیابی اساتید", "خلاصه نتایج ارزشیابی با رعایت حداقل پاسخ", "/api/grading/teacher-surveys/summary/"),
    ("internships", "درخواست‌های کارآموزی", "صف درخواست‌های کارآموزی برای بررسی امور دانشجویی", "/api/internship/management/"),
    ("scholarships", "درخواست‌های بورسیه", "صف درخواست‌های بورسیه برای بررسی کارشناس بورسیه", "/api/scholarships/applications/management/"),
    ("thesis-proposals", "پیشنهادهای پایان‌نامه", "پیشنهادها و وضعیت بررسی", "/api/thesis/proposals/management/"),
    ("graduation-audits", "بررسی فارغ‌التحصیلی", "ممیزی شرایط دانش‌آموختگی", "/api/academic_records/graduation-audits/"),
    ("change-logs", "تاریخچه تغییرات آموزشی", "سوابق تغییرات ثبت‌شده و قابل مشاهده", "/api/academic_records/educational-change-logs/"),
    ("thesis-progress", "گزارش‌های پیشرفت پایان‌نامه", "گزارش‌های ثبت‌شده و قابل بررسی", "/api/academic_records/thesis-progress-reports/"),
    ("counseling", "مشاوره و نوبت‌ها", "نوبت‌های تخصیص‌یافته به مشاور", "/api/counseling/appointments/assigned/"),
    ("reports", "گزارش‌های آموزشی", "خلاصه آمار آموزشی و گزارش‌ها", "/api/reports/academic-summary/"),
    ("student-services", "درخواست‌های خدمات دانشجویی", "درخواست‌ها و وضعیت رسیدگی", "/api/student_services/requests/management/"),
    ("transfers", "درخواست‌های انتقالی", "درخواست‌های انتقال دانشجو", "/api/requests/management/transfers/"),
    ("credit-transfers", "درخواست‌های تطبیق واحد", "درخواست‌های تطبیق و معادل‌سازی", "/api/requests/management/credit-transfers/"),
    ("tickets", "تیکت‌های پشتیبانی", "تیکت‌ها و گفتگوهای پشتیبانی", "/api/tickets/"),
    ("system-settings", "تنظیمات سامانه", "پارامترهای قابل مدیریت سامانه", "/api/system_settings/"),
]


ACADEMIC_MANAGER_RESOURCES = {
    "faculties", "departments", "fields", "lessons", "prerequisites",
    "offerings", "transfers", "credit-transfers", "thesis-proposals",
    "graduation-audits", "change-logs",
}

EDUCATION_OFFICER_RESOURCES = {
    "student-services", "transfers", "credit-transfers", "grade-appeals",
    "thesis-proposals", "graduation-audits", "change-logs",
}

STUDENT_AFFAIRS_RESOURCES = {"internships"}

SCHOLARSHIP_OFFICER_RESOURCES = {"scholarships"}

FINANCE_OFFICER_RESOURCES = {"payment-transactions", "finance-overview", "financial-ledger", "finance-reconciliation", "student-account-statements", "secure-payment", "refunds", "fee-schedules"}

ADMIN_EXCLUDED_RESOURCES = {"reports", "counseling"}


def build(slug, student, term, request):
    role = current_account_role(request)
    resources = (
        [
            item for item in RESOURCES
            if item[0] not in ADMIN_EXCLUDED_RESOURCES
            and (item[0] != "tickets" or request.user.is_staff or request.user.is_superuser)
        ]
        if role == "admin" else []
    )
    if role in {"faculty_manager", "department_manager"}:
        resources = [item for item in RESOURCES if item[0] in ACADEMIC_MANAGER_RESOURCES]
    elif role == "education_officer":
        resources = [item for item in RESOURCES if item[0] in EDUCATION_OFFICER_RESOURCES]
    elif role == "student_affairs_officer":
        resources = [item for item in RESOURCES if item[0] in STUDENT_AFFAIRS_RESOURCES]
    elif role == "scholarship_officer":
        resources = [item for item in RESOURCES if item[0] in SCHOLARSHIP_OFFICER_RESOURCES]
    elif role == "finance_officer":
        resources = [item for item in RESOURCES if item[0] in FINANCE_OFFICER_RESOURCES]
    category_map = {
        "faculties": ("structure", "ساختار آموزشی"), "departments": ("structure", "ساختار آموزشی"),
        "fields": ("structure", "ساختار آموزشی"), "lessons": ("structure", "ساختار آموزشی"),
        "prerequisites": ("structure", "ساختار آموزشی"),
        "terms": ("scheduling", "برنامه‌ریزی و کلاس‌ها"), "offerings": ("scheduling", "برنامه‌ریزی و کلاس‌ها"),
        "classrooms": ("scheduling", "برنامه‌ریزی و کلاس‌ها"), "lesson-groups": ("scheduling", "برنامه‌ریزی و کلاس‌ها"),
        "online-classes": ("scheduling", "برنامه‌ریزی و کلاس‌ها"), "exams": ("scheduling", "برنامه‌ریزی و کلاس‌ها"),
        "people": ("access", "کاربران و دسترسی‌ها"), "accounts": ("access", "کاربران و دسترسی‌ها"),
        "scopes": ("access", "کاربران و دسترسی‌ها"), "roles": ("access", "کاربران و دسترسی‌ها"),
        "constants": ("access", "کاربران و دسترسی‌ها"),
        "grade-appeals": ("student", "امور دانشجویی و درخواست‌ها"),
        "payment-transactions": ("finance", "امور مالی و پرداخت"),
        "finance-overview": ("finance", "امور مالی و پرداخت"), "financial-ledger": ("finance", "امور مالی و پرداخت"), "finance-reconciliation": ("finance", "امور مالی و پرداخت"), "student-account-statements": ("finance", "امور مالی و پرداخت"),
        "secure-payment": ("finance", "امور مالی و پرداخت"),
        "refunds": ("finance", "امور مالی و پرداخت"), "fee-schedules": ("finance", "امور مالی و پرداخت"), "internships": ("student", "امور دانشجویی و درخواست‌ها"),
        "scholarships": ("student", "امور دانشجویی و درخواست‌ها"), "student-services": ("student", "امور دانشجویی و درخواست‌ها"),
        "transfers": ("student", "امور دانشجویی و درخواست‌ها"), "credit-transfers": ("student", "امور دانشجویی و درخواست‌ها"),
        "thesis-proposals": ("records", "پرونده‌ها و سوابق آموزشی"), "graduation-audits": ("records", "پرونده‌ها و سوابق آموزشی"),
        "change-logs": ("records", "پرونده‌ها و سوابق آموزشی"), "thesis-progress": ("records", "پرونده‌ها و سوابق آموزشی"),
        "teacher-surveys": ("records", "پرونده‌ها و سوابق آموزشی"), "reports": ("records", "پرونده‌ها و سوابق آموزشی"),
        "counseling": ("services", "خدمات و پشتیبانی"), "tickets": ("services", "خدمات و پشتیبانی"),
        "parking-passes": ("services", "خدمات و پشتیبانی"), "system-settings": ("services", "خدمات و پشتیبانی"),
    }
    category_order = {"structure": 0, "scheduling": 1, "access": 2, "finance": 3, "student": 4, "records": 5, "services": 6}
    resources.sort(key=lambda item: (category_order.get(category_map.get(item[0], ("services", "خدمات و پشتیبانی"))[0], 99), RESOURCES.index(item)))
    return {
        "management_category_count": len({category_map.get(item[0], ("services", "خدمات و پشتیبانی"))[0] for item in resources}),
        "management_resources": [
        {
            "key": key,
            "title": title,
            "description": description,
            "endpoint": endpoint,
            "category": category_map.get(key, ("services", "خدمات و پشتیبانی"))[0],
            "category_title": category_map.get(key, ("services", "خدمات و پشتیبانی"))[1],
            "can_view_detail": (role == "admin" and key == "people") or (role in {"admin", "finance_officer"} and key == "payment-transactions"),
            "can_create": (
                (role == "admin" and key in {"faculties", "departments", "fields", "lessons", "prerequisites", "exams", "terms", "offerings", "accounts", "scopes", "constants", "roles", "system-settings", "lesson-groups", "online-classes", "parking-passes", "classrooms", "fee-schedules"})
                or (role == "faculty_manager" and key in {"departments", "fields", "lessons", "prerequisites", "offerings"})
                or (role == "department_manager" and key in {"fields", "lessons", "prerequisites", "offerings"})
                or (role == "finance_officer" and key == "fee-schedules")
            ),
            "can_update": (
                (role == "admin" and key in {"faculties", "departments", "fields", "lessons", "prerequisites", "terms", "offerings", "accounts", "scopes", "constants", "roles", "system-settings", "lesson-groups", "online-classes", "parking-passes", "classrooms"})
                or (role == "faculty_manager" and key in {"faculties", "departments", "fields", "lessons", "prerequisites", "offerings"})
                or (role == "department_manager" and key in {"fields", "lessons", "prerequisites", "offerings"})
            ),
            "can_toggle": (
                (role == "admin" and key in {"faculties", "departments", "fields", "lessons", "terms", "offerings", "fee-schedules"})
                or (role == "faculty_manager" and key in {"faculties", "departments", "fields", "lessons", "offerings"})
                or (role == "department_manager" and key in {"fields", "lessons", "offerings"})
                or (role == "finance_officer" and key == "fee-schedules")
            ),
            "can_delete": (key == "prerequisites" and role in {"admin", "faculty_manager", "department_manager"}) or (key in {"scopes", "lesson-groups", "online-classes", "classrooms"} and role == "admin"),
            "can_review": (
                (role == "admin" and key in {"graduation-audits", "grade-appeals", "thesis-proposals", "student-services", "transfers", "credit-transfers", "internships", "scholarships", "refunds"})
                or (role == "education_officer" and key in EDUCATION_OFFICER_RESOURCES - {"change-logs"})
                or (role == "student_affairs_officer" and key == "internships")
                or (role == "scholarship_officer" and key == "scholarships")
                or (role == "finance_officer" and key == "refunds")
                or (role in {"faculty_manager", "department_manager"} and key in {"graduation-audits", "thesis-proposals", "transfers", "credit-transfers"})
            ),
        }
        for key, title, description, endpoint in resources
        ],
    }
