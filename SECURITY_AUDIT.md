# ثبت رخدادهای امنیتی

## مدل داده

مدل `SecurityAuditEvent` در migration `core.0010_securityauditevent` اضافه شده است. رخدادها شامل نوع رویداد، شخص مرتبط (در صورت شناسایی)، حساب نقش‌محور، زمان، موفقیت/شکست، IP مبدأ، User-Agent و metadata محدود هستند.

## رویدادهای ثبت‌شده در این مرحله

- `login_succeeded`: ورود موفق.
- `login_failed`: ورود ناموفق یا حساب غیرفعال.
- `account_locked`: رد ورود به دلیل قفل حساب.
- `logout_succeeded`: خروج موفق.

رمز عبور، بدنهٔ درخواست و نام کاربری خام در رخدادها ذخیره نمی‌شوند. برای تلاش‌هایی که شخص متناظر ندارند، `actor` `NULL` می‌ماند. IP فقط از `REMOTE_ADDR` گرفته می‌شود و به هدرهای ارسالی کاربر مانند `X-Forwarded-For` اعتماد نمی‌شود.

## یکپارچگی و محدودیت‌ها

- از طریق API مدل، ویرایش و حذف رخداد ثبت‌شده ممنوع است.
- این محافظت، جایگزین کنترل دسترسی دیتابیس، مجوزهای عملیاتی و نگهداری نسخهٔ پشتیبان غیرقابل‌تغییر نیست؛ `QuerySet.update()` یا دسترسی مستقیم دیتابیس می‌تواند محدودیت سطح مدل را دور بزند.
- فعلاً فقط رخدادهای احراز هویت و خروج ثبت می‌شوند؛ تغییر نقش‌ها، عملیات مالی، مشاهدهٔ داده‌های حساس، تغییر نمره و سایر عملیات مدیریتی هنوز باید به این سامانه متصل شوند.
- صفحه/endpoint مدیریتی مشاهدهٔ گزارش، سیاست نگهداری و حذف زمان‌بندی‌شده، هشداردهی و همگام‌سازی با سامانهٔ ثبت رخداد بیرونی هنوز پیاده‌سازی نشده‌اند.
- ثبت رخداد best-effort است: خطای دیتابیس در ثبت گزارش، تصمیم احراز هویت را تغییر نمی‌دهد و با logger برنامه گزارش می‌شود.

## حریم خصوصی

IP و User-Agent دادهٔ مرتبط با دستگاه/اتصال کاربر هستند. پیش از بهره‌برداری واقعی باید دورهٔ نگهداری، دسترسی محدود، هدف پردازش و الزامات حریم خصوصی در سیاست عملیاتی پروژه مشخص شود.


## توسعهٔ پوشش رخدادها

- `grade_saved`: ثبت یا به‌روزرسانی نمره توسط استاد؛ فقط شناسهٔ ثبت‌نام و شناسهٔ رکورد ذخیره می‌شود و مقدار نمره در گزارش امنیتی ثبت نمی‌شود.

## 2026-12-08 — MFA cryptographic foundation (not yet enabled)

- Added apps/core/accounts/mfa.py with Base32 160-bit TOTP secret generation, Fernet encryption/decryption, RFC 6238 / HMAC-SHA1 six-digit code generation and bounded-window verification, and otpauth:// URI construction.
- Added the dedicated MFA_ENCRYPTION_KEY setting. It defaults to empty and encryption fails closed until an operator provisions a separate Fernet key in the private environment/deployment secret store. The example file documents generation but contains no real key.
- Added cryptography==46.0.7 as a pinned runtime dependency.
- Added ten isolated tests covering encrypted-at-rest round trips, missing key failure, tamper rejection, an RFC 6238 known-answer vector, time-window behavior, malformed codes, and authenticator URI parameters.
- Important: this is only the cryptographic foundation. MFA is NOT active for any account. Enrollment, encrypted secret persistence, confirmation, replay prevention (last accepted time-step), recovery codes, rate limiting, CSRF-safe UI/API challenge flow, audit events, and integration into BOTH API and HTML login paths remain required before production use.
- Do not set MFA_ENCRYPTION_KEY and assume MFA is enabled; no login path currently enforces a second factor.

## 2026-12-08 — MFA persistence schema

- Added PersonMFADevice (one-to-one with Person) to hold only encrypted TOTP secret ciphertext, enabled/confirmation state, and the last accepted TOTP counter for replay prevention.
- Added MFARecoveryCode to hold password hashes of one-time recovery codes, with a used_at timestamp and a device/usage lookup index.
- Migration 0011_personmfadevice_mfarecoverycode was applied after creating and verifying a SQLite backup: db.sqlite3.backup-before-mfa-model-20261208-093854 (backup integrity_check=ok).
- Schema is present, but no enrollment or login endpoints use it yet. No account is enrolled and MFA remains disabled. Enrollment confirmation, transactional one-time code consumption, password-protected disable, recovery code issuance, and login challenge integration remain pending.

## 2026-12-08 — MFA lifecycle service layer (not yet connected to login)

- Added transactional service functions in apps/core/accounts/mfa_services.py for starting enrollment, confirming the first TOTP, issuing ten recovery codes, consuming a fresh TOTP counter, consuming a one-time recovery code, and deleting an MFA device.
- Recovery codes are generated from cryptographically secure randomness and stored only as Django password hashes. The plaintext codes are returned once from confirmation and must be displayed once to the user by a future enrollment endpoint; they must never be logged.
- TOTP validation returns the matched counter step, which is stored to reject replay. Device operations use database transactions and row-level locking where supported.
- The service functions are not exposed through URLs and are not integrated into either login path yet. In particular, disable_mfa is a low-level service and MUST only be called after a future endpoint re-authenticates the user's password and applies rate limits.
- SQLite does not provide the same row-level locking guarantees as PostgreSQL. Race-condition and concurrent one-time-code tests must be run against the production database engine before relying on these operations in production.

## 2026-12-08 — MFA enrollment and login integration

- Connected API login and the browser login form to the MFA challenge. For an enabled device, a correct password creates only a short-lived, session-bound challenge; it does not authenticate the user until a fresh TOTP or unused recovery code is accepted.
- Added a five-minute challenge lifetime, a five-attempt ceiling, session-key rotation when creating the challenge, and session rotation through Django login after successful verification.
- Added API endpoints: POST /api/accounts/login/mfa/, POST /api/accounts/mfa/enrollment/start/, POST /api/accounts/mfa/enrollment/confirm/, and POST /api/accounts/mfa/disable/.
- Enrollment start returns the TOTP secret and otpauth URI once to an authenticated caller. Confirmation enables the device and returns ten recovery codes once. Recovery codes remain stored as password hashes.
- Disabling MFA requires password re-authentication and applies a five-failure / fifteen-minute session lockout. Security audit events are recorded without secrets, passwords, TOTP values, or recovery codes.
- Both the JavaScript login flow and the no-JavaScript HTML form now support the second-factor challenge. Existing non-MFA login behavior is retained.
- Added regression tests for challenge enforcement, valid TOTP login, five invalid attempts, enrollment/recovery-code issuance, and password-protected MFA disable.
- Verification after integration: 31 account/MFA service tests passed; Django system check passed; Python compilation and JavaScript syntax check passed.
- Operational requirements before production: provision a unique MFA_ENCRYPTION_KEY through a secret manager; test concurrency against PostgreSQL; add IP/device-level throttling and monitoring; design QR-code presentation and account settings UI; ensure recovery codes are safely displayed and downloaded once; verify reverse-proxy HTTPS, secure cookies, and backup/restore procedures. Session-based throttling is not a substitute for distributed IP/user rate limiting.

> وضعیت جاری: یادداشت‌های اولیهٔ بالا که MFA را «متصل‌نشده» توصیف می‌کنند، با بخش یکپارچه‌سازی مورخ 2026-12-08 superseded شده‌اند. زیرساخت و endpointهای enrollment/login/disable اکنون در کد وجود دارند؛ بااین‌حال هیچ حسابی به‌صورت خودکار enrolled نشده و MFA تا زمان ثبت‌نام و فعال‌سازی توسط خود کاربر برای آن حساب، اعمال نمی‌شود.

## 2026-12-08 — MFA security settings interface

- Added authenticated GET /api/accounts/mfa/status/; it exposes only enabled/pending state and does not return secret material or recovery codes.
- Extended the existing Settings page with a security section and a dedicated JavaScript module using the shared CSRF-aware PortalApi client.
- Users can begin/restart enrollment, enter a six-digit authenticator code, view the one-time recovery-code set, copy/download it, and dismiss the displayed plaintext from the page.
- Users can disable MFA only after re-entering their current password; server-side lockout remains in force.
- Added no-store/no-cache response headers to enrollment-start (secret) and enrollment-confirm (recovery-code) responses.
- Added tests for authenticated/unauthenticated status and Settings page rendering. Manual secret entry is supported; QR image generation is not yet implemented.
- Browser end-to-end testing and production security configuration are still outstanding. Do not treat this UI as a substitute for provisioning MFA_ENCRYPTION_KEY, IP/user throttling, PostgreSQL concurrency validation, and HTTPS/secure cookie configuration.

- Follow-up hardening: MFA login now enforces a durable 15-minute failure budget across sessions (10 failures per person or 30 per trusted REMOTE_ADDR), based on SecurityAuditEvent records. Both JSON/API and no-JavaScript HTML verification paths use the same limiter and emit failed-attempt audit events. The limiter does not trust X-Forwarded-For.
- MFA status and disable endpoints now return controlled 503 responses if the database is temporarily unavailable rather than leaking an unhandled server error.
- Regression test covers cross-session rate limiting.

- MFA enrollment now requires password re-authentication before issuing a new TOTP secret. Failed re-authentication is recorded without storing the password.
- Enrollment QR codes are generated locally as SVG using the pinned qrcode==8.2 dependency; no third-party QR service or CDN receives the otpauth URI. The QR data URI and secret response are marked no-store, and the UI clears the QR and secret from the DOM when enrollment is cancelled or confirmed.



## 2026-12-08 — ثبت و کنترل تغییرات نمره

- رخدادهای `grade_saved` (ذخیرهٔ موقت)، `grade_finalized`، `grade_overridden` و `grade_appeal_adjustment` در SecurityAuditEvent ثبت می‌شوند؛ رخدادها شناسهٔ نمره/ثبت‌نام و حساب عامل را دارند و مقدار score را در telemetry امنیتی ذخیره نمی‌کنند.
- اصلاح نمرهٔ نهایی فقط با نقش education_officer/admin و علت اجباری انجام می‌شود. اصلاح از مسیر اعتراض نیز برای همین نقش‌ها مجاز است و در EducationalChangeLog و SecurityAuditEvent ثبت می‌شود.
- محدودیت مهم: دادهٔ score در خود جدول Grade همچنان به‌صورت Decimal معمولی ذخیره می‌شود؛ الزام رمزنگاری نمرات در حالت سکون (NFSP01) هنوز برآورده نشده است. Audit Log فعلی نیز پوشش همهٔ تغییرات آموزشی/مالی را ندارد و append-only کامل در سطح SQL/DB تضمین نشده است.


- Grade notification فقط به UserAccount فعال با نقش student و متعلق به همان Student.person ارسال می‌شود. هیچ اعلان نمره‌ای به حساب استاد یا شخص دیگر فرستاده نمی‌شود؛ دسترسی خواندن اعلان نیز با `user__person=request.user` محدود شده است.
- محتوای اعلان شامل نمره برای خود دانشجوست؛ مقدار score در SecurityAuditEvent ثبت نمی‌شود. کانال اعلان فعلی فقط داخل سامانه است.
