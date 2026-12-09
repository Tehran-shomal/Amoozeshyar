from datetime import date

from django.test import RequestFactory, TestCase

from apps.core.frontend.management.selectors import build
from apps.core.models import Person, Role, UserAccount


class ManagementResourceAccessTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.person = Person.objects.create_user(
            username="finance-manager-test",
            password="test-password",
            first_name="Finance",
            last_name="Manager",
            birth_date=date(2000, 1, 1),
        )

    def build_for_role(self, role_name):
        role = Role.objects.create(role_name=role_name)
        account = UserAccount.objects.create(
            person=self.person,
            role=role,
            username=f"{role_name}-account",
            password="unused",
        )
        request = self.factory.get("/portal/management-center/")
        request.user = self.person
        request.session = {"user_account_id": account.pk}
        return build("management-center", None, None, request)["management_resources"]

    def test_finance_officer_can_create_and_approve_fee_schedules(self):
        resources = self.build_for_role("finance_officer")
        by_key = {resource["key"]: resource for resource in resources}

        self.assertEqual(set(by_key), {"payment-transactions", "finance-overview", "financial-ledger", "finance-reconciliation", "student-account-statements", "secure-payment", "refunds", "fee-schedules"})
        self.assertEqual(by_key["payment-transactions"]["endpoint"], "/api/tuition/management/payments/")
        self.assertEqual(by_key["finance-overview"]["endpoint"], "/api/tuition/management/finance-summary/")
        self.assertEqual(by_key["secure-payment"]["endpoint"], "/api/tuition/management/secure-payment-status/")
        self.assertTrue(by_key["fee-schedules"]["can_create"])
        self.assertTrue(by_key["fee-schedules"]["can_toggle"])
        self.assertFalse(by_key["fee-schedules"]["can_update"])
        self.assertFalse(by_key["fee-schedules"]["can_review"])

    def test_education_officer_does_not_get_finance_fee_schedule_controls(self):
        resources = self.build_for_role("education_officer")
        self.assertNotIn("fee-schedules", {resource["key"] for resource in resources})

    def test_admin_can_create_and_activate_fee_schedules(self):
        resources = self.build_for_role("admin")
        fee_schedule = next(item for item in resources if item["key"] == "fee-schedules")
        self.assertTrue(fee_schedule["can_create"])
        self.assertTrue(fee_schedule["can_toggle"])
