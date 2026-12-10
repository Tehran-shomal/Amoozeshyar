"""Staff-facing management workspace page manifest."""

PAGES = {
    "management-center": {
        "title": "مرکز مدیریت و عملیات سامانه",
        "subtitle": "دسترسی یکپارچه به اطلاعات و عملیات ماژول‌های مدیریتی، آموزشی و پشتیبانی",
        "group": "مدیریت و عملیات سامانه",
        "template": "management/center.html",
        "script": "core/management_workspace.js",
        "staff": True,
    },
}
