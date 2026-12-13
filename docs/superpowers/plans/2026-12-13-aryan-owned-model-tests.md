# Aryan Zeynali Owned Model Tests and RTM

## Goal

On the updated `master` base, reuse the team's owned-model test branch and add six focused tests for each Aryan Zeynali-owned entity: `CourseOffering` and `Attendance`. Record the requirement-to-test links in a scoped RTM without claiming that model tests prove full API or UI behavior.

## Scope

- Keep the peer-owned tests already merged from `origin/add-owned-model-tests`.
- Add exactly 12 tests: two scenarios with three cases each for each entity.
- Cover model calculations, database constraints, nullable fields, timestamps, and delete relationships already defined by the models.
- Map test cases to the applicable requirement identifiers and mark coverage as model-level/partial where API or UI behavior is not exercised.
- Do not add attendance-recording API behavior; the agreed user scope is the student's report.

## Steps

1. [x] Add test fixtures and the 12 behavior-focused cases to `apps/core/test_owned_models.py`.
2. [x] Run the focused Django tests and fix fixture issues revealed by the tests.
3. [x] Add a scoped RTM under `docs/sdd/traceability/` linking each requirement, scenario, case, source model, and test method.
4. [x] Run the full Django test suite and whitespace checks.

## Verification

- `\.venv\Scripts\python.exe manage.py test apps.core.test_owned_models`
- `\.venv\Scripts\python.exe manage.py test`
- `git diff --check`

## Execution record

- Focused run: 17 tests passed (5 tests from the peer branch and 12 new tests).
- Full run: 642 tests passed. The local `.env` enables HTTPS redirection and secure cookies, so this run used temporary process-only overrides for `DEBUG`, `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, and `CSRF_COOKIE_SECURE`; no environment file was changed.
- `git diff --check` reported no whitespace errors.
