"""Page metadata owned by neyousha_pouya."""

# Page labels and any specialized renderer or script stay with this team.
PAGES = {
 "professor-communications": {
     "title": "ارتباط با دانشجویان کلاس",
     "subtitle": "ارسال اطلاعیه و پیام رسمی به دانشجویان ثبت‌نام‌شده در کلاس‌های شما",
     "group": "خدمات استاد",
     "roles": ("professor",),
     "template": "neyousha_pouya/professor_communications.html",
     "script": "core/professor_communications.js",
 },
 "professor-online-classes": {
     "title": "مدیریت کلاس‌های مجازی",
     "subtitle": "زمان‌بندی، ویرایش و مدیریت لینک جلسات مجازی کلاس‌های متعلق به شما",
     "group": "خدمات استاد",
     "roles": ("professor",),
     "template": "neyousha_pouya/professor_online_classes.html",
     "script": "core/professor_online_classes.js",
 },
 "professor-exams": {
     "title": "مدیریت آزمون‌های کلاس‌ها",
     "subtitle": "زمان‌بندی، تعریف سؤال، مدیریت گزینه‌ها و انتشار آزمون مجازی برای کلاس‌های متعلق به شما",
     "group": "خدمات استاد",
     "roles": ("professor",),
     "template": "neyousha_pouya/professor_exams.html",
     "script": "core/professor_exams.js",
 },
 "professor-grades": {
     "title": "ثبت و نهایی‌سازی نمرات کلاس‌ها",
     "subtitle": "ثبت موقت نمره، نهایی‌سازی رسمی و قفل ویرایش پس از انتشار",
     "group": "خدمات استاد",
     "roles": ("professor",),
     "template": "neyousha_pouya/professor_grades.html",
     "script": "core/professor_grades.js",
 },
 "professor-attendance": {
     "title": "مدیریت حضور و غیاب کلاس‌ها",
     "subtitle": "انتخاب کلاس، مشاهده فهرست دانشجویان و ثبت یا اصلاح وضعیت هر جلسه",
     "group": "خدمات استاد",
     "roles": ("professor",),
     "template": "neyousha_pouya/professor_attendance.html",
     "script": "core/professor_attendance.js",
 },'internship': {'title': 'کارآموزی',
                'subtitle': 'ثبت محل کارآموزی و پیگیری تأیید استاد و گزارش\u200cها',
                'group': 'برنامه آموزشی و امتحانات'},
 'notifications': {'title': 'مرکز اعلان\u200cها',
                   'subtitle': 'اعلان\u200cهای آموزشی، مالی و درخواست\u200cهای شما در یک محل',
                   'group': 'ارتباط و خدمات دانشجویی',
                   'template': 'neyousha_pouya/notifications.html'},
 'announcements': {'title': 'اطلاعیه\u200cهای اساتید',
                   'subtitle': '',
                   'group': 'ارتباط و خدمات دانشجویی',
                   'template': 'neyousha_pouya/notifications.html'},
 'calendar': {'title': 'تقویم آموزشی ترم', 'subtitle': '', 'group': 'برنامه آموزشی و امتحانات'},
 'schedule': {'title': 'برنامه هفتگی کامل', 'subtitle': '', 'group': 'برنامه آموزشی و امتحانات'},
 'settings': {'title': 'تنظیمات حساب و امنیت',
              'subtitle': 'مدیریت اطلاعات حساب، اعلان‌ها و تأیید دومرحله‌ای',
              'group': 'ارتباط و خدمات دانشجویی',
              'template': 'core/security_settings.html',
              'script': 'core/security_settings.js'}}

# The lead team owns the shared semester picker in the portal header.
COMPONENTS = ("term_picker",)
