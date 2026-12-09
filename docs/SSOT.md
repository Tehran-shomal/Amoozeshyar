# SSOT — Amoozeshyar (Single Source of Truth) v2.0

Rule: this file defines names and contracts. If another document or code disagrees, this wins, unless the requirements file `نیازمندی_های_آموزشیار.md` says otherwise.

## 1. Sources
1. `نیازمندی_های_آموزشیار.md` — requirements (152). Authoritative for behaviour.
2. This file — structure and naming.
3. `ADR.md` — rationale for decisions.
4. `PROJECT_STRUCTURE.md` — the real current layout, produced by the agent (see `AGENT_INSTRUCTIONS.md`).

## 2. Project layout
```
apps/
  core/
    models.py        # the only place models are defined
    admin.py         # admin panel for all models
    <feature>/       # views, urls, templates, forms, services, tests
```
Features (registered sub-apps):
- `apps/core/enrollment/` — Course registration, drop/add, schedules (18 reqs)
- `apps/core/tuition/` — Tuition, payments, loans, refunds (10 reqs)
- `apps/core/grading/` — Grades, GPA, probation (12 reqs)
- `apps/core/requests/` — Administrative requests and student records (17 reqs)
- `apps/core/scheduling/` — Terms, windows, class offerings (7 reqs)
- `apps/core/attendance/` — Attendance (3 reqs)
- `apps/core/classroom/` — Class content, announcements, reviews (6 reqs)
- `apps/core/tickets/` — Support tickets (1 reqs)
- `apps/core/online_exam/` — Online exams/meetings (2 reqs)
- `apps/core/people/` — Student/professor management (4 reqs)
- `apps/core/student_services/` — Meals, dormitory, other services (3 reqs)
- `apps/core/notifications/` — News and notifications (2 reqs)
- `apps/core/thesis/` — Thesis/proposal workflow (11 reqs)
- `apps/core/accounts/` — Authentication, sessions, roles (3 reqs)
- `apps/core/counseling/` — Advisor/counseling sessions (6 reqs)
- `apps/core/reports/` — Reports (PDF/Excel) (1 reqs)
- `apps/core/internship/` — Internship (5 reqs)
- `apps/core/scholarships/` — Scholarships (6 reqs)

## 3. Conventions
- Requirement code is the key; write it in docstrings/tests, e.g. `# FUFP01`. When a code repeats, add the # from SDD.
- Dependent requirement lives in the same sub-app as its Ref code.
- Backend URLs: `/api/<feature>/...`; route names are namespaced by feature.
- Roles: student, professor/advisor, education officer, student-affairs officer, scholarship officer, admin (role-based access: FUOP16).
- Dates shown in Jalali; stored in UTC/Gregorian. UI Persian, RTL.
- Request workflow status enum: `submitted`, `in_review`, `approved`, `rejected`. Add `cancelled` only when the relevant behavior requirement allows it. Existing `pending` records are legacy submitted requests.
- Registration/drop operations are atomic transactions.
- DateTimeField values are timezone-aware and stored in UTC; user-facing dates remain Gregorian in the API until a Jalali presentation layer is specified. Migration `0004` requires the source timezone for existing naive values before conversion and aborts without changing data when retained rows exist but that setting is missing (see ADR-008).

## 4. Backend contracts implemented in this checkout
- JSON API errors use `{"error":{"code":"...","message":"..."}}`.
- Browser clients call `GET /api/accounts/csrf/` first, retain the `csrftoken` cookie, send its value in `X-CSRFToken` on unsafe requests, and retain the session cookie after login. Use same-origin requests; cross-origin credentials are not configured.
- Login uses the Django `Person` password hash. `UserAccount.password` is not an authentication source.
- Session idle lifetime is 900 seconds, refreshed on requests. Login lockout is five consecutive failures for 900 seconds; both values are configurable in Django settings.
- Person usernames take precedence over colliding role-account aliases. Failed attempts for people with active role accounts share the earliest active account's lockout; superusers without one use lockout fields on `Person`.
- Enrollment mutation routes require a session and the student role; they resolve the acting user's own Student record.
- Request-review transitions require a session and a role mapped to the request type. Existing student-facing form submissions are available through the authenticated portal-page JSON boundary and the dedicated student-service, scholarship, thesis, internship, counseling, ticket, and tuition endpoints. Dedicated list/create/detail REST coverage is not yet uniform across every request model.
- The current mounted API inventory is tracked in `API_AUDIT.md`: 24 feature URL modules and 174 named feature routes, plus one portal-page route, plus the portal-page JSON boundary. This count is route inventory, not proof that every requirement is complete.

### API surface

| Method and path | Access and contract |
|---|---|
| `GET /api/accounts/csrf/` | Public; sets the CSRF cookie and returns `{"csrf_token":"..."}`. |
| `POST /api/accounts/login/` | CSRF-protected; accepts `username` and `password`; starts a session and returns the safe user summary. |
| `POST /api/accounts/logout/` | Authenticated session; ends the session. |
| `GET /api/accounts/me/` | Authenticated session; returns the safe user summary. |
| `GET /api/scheduling/active-term/` | Public read; returns the active term and registration-window flags, or `null`. |
| `GET /api/scheduling/offerings/` | Public read; returns active offerings for the active term. |
| `POST /api/enrollment/register/<offering_id>/` | Student session; optional JSON `{ "student_code": "..." }` selects an owned profile when the person has multiple student records; probation status caps the term load at 14 units (`suspended` is accepted as the legacy seed alias); returns 201 for a new enrollment and 200 for an existing one. |
| `POST /api/enrollment/drop/<enrollment_id>/` | Owning student session; accepts the same optional `student_code` selector when needed; returns the resulting enrollment. |
| `POST /api/requests/<request_type>/<request_id>/review/` | Reviewer session; accepts `target_status` (`in_review`, `approved`, or `rejected`). Registered request types: `student-service`, `scholarship-application`, `proposal`, `transfer`, `credit-transfer`, `internship-request`, `internship`, `refund`, `grade-appeal`, `thesis-progress-report`. |
| `GET/POST /api/portal/pages/<slug>/` | Authenticated JSON page boundary; GET returns rendered database-backed page HTML and profile/term metadata; POST validates and submits the page's existing Django form. |
| `GET /api/tuition/payments/`, `/ledger/`, `/receipts/`, `/refunds/`; `POST /api/tuition/refunds/create/` | Current student's payment history, student-scoped ledger statement, receipt metadata and refund requests. The ledger contains immutable/idempotent posted movements and currently backfills successful historical payments; it does not yet include tuition charges or final invoice computation. Refund review stores reviewer, decision timestamp and note; approval is not settlement. No live payment gateway/callback, secure receipt file download or refund settlement exists. `Student.tuition_debt` remains a legacy snapshot and is not overwritten by ledger totals. Loan requests and installment schedules have student-facing and two-stage reviewer APIs; installment payment settlement remains open. |
| `/api/tickets/` and `/api/notifications/` | Session-authenticated, user-scoped ticket and notification operations. |
| `/api/student-services/` | Current student's generic service request types, submissions, list and detail. |
| `/api/scholarships/`, `/api/thesis/`, `/api/counseling/`, `/api/internship/` | Student-scoped applications, proposals, counseling appointments and internship requests. |
| `/api/online_exam/` | Student-scoped exam schedule/results plus published online exam attempts; students can start, retrieve, answer and submit only their own attempt. Teachers/admins manage scheduled exams and question banks through protected routes. |
| `/api/reports/academic-summary/` | Student-scoped academic summary JSON; PDF/Excel exports are not yet implemented. |

## 5. Entities and model coverage
The current inventory of models is in `PROJECT_STRUCTURE.md`; all current model classes remain in `apps/core/models.py` and admin registrations remain in `apps/core/admin.py`. Reuse those entities before adding a model.

The following SSOT concepts are not represented by a dedicated current model: `WaitlistEntry`, `EnrollmentWindow`, قرارداد نهایی `Loan` (مدل `LoanRequest` و برنامهٔ `Installment` موجودند)، generic `AdminRequest`, profile-correction/leave/withdrawal/major-change/graduation requests, `Scholarship`, meal reservation, dorm request, and `AuditLog`/`ErrorLog`. The original behavior requirements are needed before designing the remaining schemas. `LoanRequest` and `Installment` now exist for the two-stage tuition-loan workflow. Existing related models such as `StudentServiceRequest`, `RefundRequest`, `CreditTransferRequest`, `ScholarshipApplication`, `Proposal`, and `InternshipRequest` must be checked before adding alternatives.

## 6. Traceability
The full code-to-module index is in `SDD.md` §5; the 19 domain tables are split under `docs/sdd/traceability/`. They preserve all 152 row identifiers but do not replace the missing behavioral requirement source.

## 7. API implementation status (2026-12-06)

The active route inventory and remaining API gaps are maintained in `API_AUDIT.md`. There are 24 mounted feature URL modules with 174 named feature routes, plus one portal-page route. The portal JSON boundary serves the registered pages and their existing forms. These counts describe the current implementation only; they do not imply that the missing SSOT entities or all behavioural requirements have been completed. A local ODS requirements workbook was recovered outside the repository with 153 coded rows (all marked approved and not deleted); this differs by one row from the 152 traceability identifiers in the repository and still requires version reconciliation.


### API additions for non-financial records (2026-12-06)

`academic_records` now exposes student-scoped graduation audit and educational change history reads, admin-controlled audit/log creation, thesis progress report list/detail/create, and assigned-teacher status review. `campus_operations` exposes authenticated active constants, admin-only constant/role maintenance, teacher-scoped lesson groups, owner-scoped parking passes, and student/teacher-scoped online class sessions with HTTPS meeting links. The current API inventory is 24 feature modules and 158 feature routes plus one portal-page route; see `API_AUDIT.md` for exact paths, authorization, and limitations. No financial tables or migrations were changed in this non-financial pass.

The `online_exam` feature also exposes role-scoped management routes for explicit `Exam` records, question banks and publication by the assigned teacher or an administrator. Student attempts are unique per exam/student, time-bounded, and restricted to the enrolled student; answers are tied to the attempt and question. The student portal exposes the published exam card, timer, answer save and final submission. Manual grading, essay review, result reporting, proctoring and retry policy remain incomplete.


Person directory and role-account management are administrator-only. The directory omits national identifiers, birth details, address and authentication data. Role account APIs manage role aliases only: Person's Django password hash remains the sole authentication credential; the legacy UserAccount password column is never accepted or exposed. Administrator-role assignment is superuser-only. The legacy `InternshipRequest` table has student-owned read-only compatibility endpoints; new submissions use `Internship`, and legacy records continue to use the generic request-review transition.


Latest API inventory: 24 feature URL modules, 174 named feature routes, plus one portal page API route (175 API routes total). The latest full validation on 2026-12-06 passed 439 Django tests and 21 JavaScript tests; Django system checks, migration drift checks, and `git diff --check` were clean.

Grading adds a staff-scoped grade-appeal review queue; decisions continue through the shared grade-appeal transition endpoint. Teacher survey reporting is aggregated by course offering and term, scoped to the current teacher unless the viewer is an administrator. Results are suppressed until at least five responses exist to protect respondent privacy.

Latest complete suite after grading staff APIs: 439 Django tests and 21 JavaScript tests passed.



## وضعیت گردش‌کار نمرات — 2026-12-08

- مدل `Grade` دارای `draft/finalized`، `finalized_at` و `finalized_by` است. رکوردهای قدیمی دارای نمره در migration 0013 به finalized تبدیل شدند تا کارنامهٔ فعلی حفظ شود.
- استاد ابتدا draft ثبت می‌کند؛ فقط پس از فراخوانی endpoint نهایی‌سازی، نمره برای دانشجو و محاسبات معدل/پیش‌نیاز قابل استفاده می‌شود.
- استاد پس از نهایی‌سازی اجازهٔ ویرایش مستقیم ندارد. education_officer/admin می‌توانند با علت اجباری از مسیر override اصلاح کنند؛ اصلاح اعتراض نیز به همین نقش‌ها محدود شده است.
- آخرین draft جدیدتر مانع از نمایش مجدد نمرهٔ قدیمی در کارنامه می‌شود. آخرین finalized تنها منبع نمره برای GPA، passed units و prerequisite است.
- پنجرهٔ زمانی رسمی ثبت نمره هنوز در مدل Term یا تنظیمات تعریف نشده و باید بر اساس سیاست دانشگاه پیکربندی شود. اعلان انتشار، مؤلفه‌های جداگانهٔ نمره و رمزنگاری score در حالت سکون نیز باز هستند.


### اعلان انتشار نمره — 2026-12-08

- پس از commit نهایی‌سازی، اصلاح مدیریتی یا اصلاح ناشی از اعتراض تأییدشده، اعلان درون‌برنامه‌ای نوع `grade` برای حساب دانشجویی فعال ایجاد می‌شود.
- اعلان نمره فقط برای صاحب ثبت‌نام و حساب دانشجویی همان Person ساخته می‌شود؛ در retry نهایی‌سازی اعلان تکراری تولید نمی‌شود.
- ارسال پیامک، ایمیل و push خارج از سامانه هنوز پیاده‌سازی نشده است.


## دفترکل مالی — وضعیت به‌روزشده (2026-12-08)

- `FinancialLedgerEntry` با migrationهای 0015 (schema) و 0016 (backfill) فعال است؛ ۲۲ پرداخت موفق تاریخی با مبلغ مجموع ۸۱٬۰۰۰٬۰۰۰ به‌صورت credit و با کلید یکتای `payment:<id>` ثبت شدند.
- سرویس `post_successful_payment` پرداخت موفق را idempotent ثبت می‌کند؛ پرداخت ناموفق/در انتظار رد می‌شود. رکوردهای دفترکل از مسیر Model API قابل ویرایش یا حذف نیستند و برای اصلاح باید reversal تعریف شود.
- `GET /api/tuition/ledger/` گردش حساب دانشجوی جاری را فقط در محدودهٔ پروندهٔ خودش نمایش می‌دهد؛ خروجی صریحاً اعلام می‌کند invoice نهایی نیست.
- `get_student_ledger_net_due` فقط debit-credit را محاسبه می‌کند. چون تعرفه و tuition charge هنوز وجود ندارد، این عدد بدهی قطعی نیست و `Student.tuition_debt` legacy همچنان منبع مسدودسازی انتخاب واحد است.
- refund settlement، gateway/callback، installment settlement، reversal workflow، دفترکل دوبل کامل و reconciliation با ماندهٔ قدیمی هنوز باز هستند.

- migration 0017 مدل TuitionFeeSchedule را برای تعرفهٔ هر نیمسال، مقطع، رشته و نوع درس اضافه کرده است؛ نرخ واحد نظری/عملی باید جداگانه و با تأییدکننده/زمان تأیید ثبت شود. هیچ تعرفهٔ عددی به‌صورت پیش‌فرض وارد نشده است.
- تعرفهٔ تأییدشده از طریق Model API قابل ویرایش یا حذف نیست. تابع calculate_course_tuition فقط با تعرفهٔ فعال و تأییدشده محاسبه می‌کند و در نبود آن fail-closed است؛ خروجی یک برآورد درس است، نه invoice و نه سند دفترکل.


## تعرفه و quote شهریه — وضعیت 2026-12-08

- مدل `TuitionFeeSchedule` نرخ نظری/عملی را به تفکیک ترم، مقطع، رشته و نوع درس نگه می‌دارد. فقط schedule فعال و تأییدشده در محاسبه قابل استفاده است؛ نسخهٔ تأییدشده immutable است.
- `calculate_course_tuition` quote یک درس را برمی‌گرداند و آن را invoice یا ledger entry نمی‌کند. اگر نرخ رسمی وجود نداشته باشد، خطای `TuitionRateNotConfigured` می‌دهد.
- جدول تعرفه در دیتابیس خالی است و نرخ رسمی در فایل نیازمندی‌ها وجود ندارد؛ بنابراین محاسبهٔ بدهی کل ترم، invoice و posting بدهی تا زمان تأمین تعرفهٔ مصوب غیرفعال می‌ماند.


### API و UI مدیریت تعرفه — 2026-12-08

- Finance officer/admin از مرکز مدیریت می‌توانند draft تعرفه ایجاد کنند و آن را فعال یا غیرفعال کنند؛ ایجاد و تصویب در SecurityAuditEvent ثبت می‌شود.
- دانشجو فقط از مسیر `GET /api/tuition/offerings/<id>/quote/` و فقط برای ارائه‌ای که ثبت‌نام فعال دارد می‌تواند quote بگیرد.
- quote به invoice یا سند ledger تبدیل نمی‌شود؛ تا زمان ورود نرخ‌های مصوب، endpoint با `tuition_rate_not_configured` پاسخ می‌دهد.

## آزمون مجازی — وضعیت 2026-12-08

- آزمون صریح می‌تواند زمان شروع و مدت داشته باشد و توسط استاد مسئول یا مدیر منتشر شود. تعریف سؤال و گزینه قبل از انتشار انجام می‌شود؛ پس از انتشار تنظیمات و محتوا قفل می‌شوند.
- دانشجوی دارای ثبت‌نام فعال می‌تواند در پنجرهٔ زمانی فقط یک تلاش برای هر آزمون شروع کند، پاسخ‌ها را ذخیره کند و در پایان ارسال نهایی انجام دهد. پاسخ‌ها به آزمون و دانشجوی مالک محدودند و کلید پاسخ به دانشجو برگردانده نمی‌شود.
- کارت امتحان دانشجو دکمهٔ ورود به آزمون مجازی منتشرشده را نمایش می‌دهد.
- این قابلیت فعلاً تعریف سؤال و مشارکت پایه را فراهم می‌کند؛ نمره‌دهی، تصحیح پاسخ تشریحی، اتصال به Grade، مراقبت آنلاین، تلاش مجدد و کارت رسمی PDF هنوز تکمیل نشده‌اند.

### اعتبارسنجی جاری پروژه — 2026-12-08

آخرین اجرای کامل: 597 آزمون Django و 50 آزمون JavaScript همگی موفق؛ system check، migration drift، compileall، pip check و git diff check بدون خطا. SQLite integrity سالم و FK violation صفر. جزئیات دامنه و شکاف‌های باقی‌مانده در `PROJECT_AUDIT.md`، `API_AUDIT.md` و `DATABASE_AUDIT.md` ثبت شده‌اند.

### تصحیح آزمون مجازی — 2026-12-08

- سؤال‌های انتخابی به‌صورت خودکار و سؤال‌های متنی به‌صورت دستی توسط استاد تخصیص‌یافته/مدیر تصحیح می‌شوند. نمره و بازخورد تنها پس از تکمیل تصحیح به دانشجو نمایش داده می‌شود.
- نمره آزمون در `ExamAttempt` به‌صورت امتیاز خام/حداکثر امتیاز ذخیره می‌شود. به `Grade` درس تبدیل نمی‌شود، زیرا وزن آزمون و فرمول رسمی ترکیب ارزیابی‌ها هنوز در نیازمندی‌ها تعریف نشده‌اند.
- تلاش‌های ارسال‌شده و نتیجه تصحیح‌شده از طریق Model API تغییرناپذیرند؛ بازتصحیح رسمی با گردش‌کار جداگانه هنوز نیازمند طراحی است.

### نمره‌دهی آزمون و کارنامه

- آزمون‌های مجازی بعد از ارسال خودکار تصحیح می‌شوند؛ پاسخ کوتاه و تشریحی در صف تصحیح استاد قرار می‌گیرند. استاد مسئول یا مدیر نمره و بازخورد را ثبت می‌کند.
- نتایج آزمون‌های تصحیح‌شده در بخش نتایج و کارنامه دانشجو نمایش داده می‌شوند، اما از Grade نهایی درس و GPA جدا هستند. انتقال خودکار تا زمان تعریف وزن و قواعد ترکیب اجزای ارزیابی ممنوع است.
- انقضای تلاش در هر دو مسیر ذخیره پاسخ و شروع مجدد، به‌صورت پایدار ثبت و تصحیح می‌شود.

### آخرین اعتبارسنجی پس از اتصال نتایج آزمون به کارنامه — 2026-12-08

601 آزمون Django و 50 آزمون JavaScript موفق؛ system check، migration drift، compileall، pip check و syntax checks موفق؛ SQLite integrity سالم و صفر FK violation. وضعیت آزمون‌ها و دفترکل در `PROJECT_AUDIT.md` و `DATABASE_AUDIT.md` ثبت شده است.

### مدیریت بازه‌های زمانی نیمسال — FUIT01 (2026-12-08)

- مدل `Term` بازه‌های انتخاب واحد، حذف و اضافه و حذف اضطراری را نگه می‌دارد. مدیر سامانه از مرکز مدیریت می‌تواند ترم و پنجره‌های زمانی آن را ایجاد/ویرایش و سپس فعال کند.
- سرویس `save_term` ورودی را با `full_clean()` اعتبارسنجی می‌کند؛ فعال‌سازی ترم عملیات جداگانه و اتمیک است. APIهای مدیریت ترم فقط نقش admin را می‌پذیرند.
- آزمون پوشش ایجاد/فعال‌سازی، به‌روزرسانی بازه‌ها، رد ترتیب زمانی نامعتبر و منع دسترسی نقش غیرمدیر را دارد.

### اعتبارسنجی سراسری — 2026-12-08 (پس از ردیابی نیازمندی‌ها)

604 آزمون Django و 50 آزمون JavaScript موفق؛ system check، migration drift، compileall، pip check، syntax checks و git diff check بدون خطا. SQLite integrity سالم و صفر FK violation. فایل `REQUIREMENTS_TRACEABILITY.csv` شامل 153 شناسه منبع و وضعیت ردیابی ردیف‌به‌ردیف است.
