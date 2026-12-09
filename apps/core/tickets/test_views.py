import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import Constant, Person, Ticket, TicketCategory


class TicketAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = Person.objects.create_user(
            username="ticket-owner", password="TestPassword@123",
            first_name="مالک", last_name="تیکت", email="ticket-owner@example.com",
            national_id="9910000011", birth_date=date(1990, 1, 1), birth_place="تهران",
        )
        cls.other = Person.objects.create_user(
            username="ticket-other", password="TestPassword@123",
            first_name="کاربر", last_name="دیگر", email="ticket-other@example.com",
            national_id="9910000012", birth_date=date(1991, 1, 1), birth_place="تهران",
        )
        cls.staff = Person.objects.create_user(
            username="ticket-staff", password="TestPassword@123", is_staff=True,
            first_name="پشتیبان", last_name="سامانه", email="ticket-staff@example.com",
            national_id="9910000013", birth_date=date(1985, 1, 1), birth_place="تهران",
        )
        cls.category = TicketCategory.objects.create(name="آزمایش API")
        cls.open_status = Constant.objects.create(category="ticket_status", code="open", label="باز")
        cls.closed_status = Constant.objects.create(category="ticket_status", code="closed", label="بسته")

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def create_ticket(self, **kwargs):
        defaults = {"creator": self.owner, "category": self.category, "subject": "موضوع", "content": "متن"}
        defaults.update(kwargs)
        return Ticket.objects.create(**defaults)

    def test_anonymous_user_is_rejected(self):
        response = self.client.get(reverse("tickets:list-create"))
        self.assertEqual(response.status_code, 401)

    def test_owner_can_create_ticket(self):
        self.client.force_login(self.owner)
        response = self.post_json(reverse("tickets:list-create"), {
            "category_id": self.category.pk, "subject": "درخواست", "content": "شرح درخواست",
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Ticket.objects.count(), 1)
        self.assertEqual(Ticket.objects.get().creator, self.owner)

    def test_user_cannot_read_another_users_ticket(self):
        ticket = self.create_ticket()
        self.client.force_login(self.other)
        response = self.client.get(reverse("tickets:detail", args=[ticket.pk]))
        self.assertEqual(response.status_code, 403)

    def test_owner_can_reply_to_open_ticket(self):
        ticket = self.create_ticket()
        self.client.force_login(self.owner)
        response = self.post_json(reverse("tickets:reply", args=[ticket.pk]), {"content": "پیگیری"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Ticket.objects.filter(parent=ticket).count(), 1)

    def test_closed_ticket_rejects_replies(self):
        ticket = self.create_ticket(status=self.closed_status)
        self.client.force_login(self.owner)
        response = self.post_json(reverse("tickets:reply", args=[ticket.pk]), {"content": "پیگیری"})
        self.assertEqual(response.status_code, 409)

    def test_only_staff_or_assignee_can_change_status(self):
        ticket = self.create_ticket()
        self.client.force_login(self.owner)
        denied = self.post_json(reverse("tickets:status", args=[ticket.pk]), {"status_code": "closed"})
        self.assertEqual(denied.status_code, 403)
        self.client.force_login(self.staff)
        allowed = self.post_json(reverse("tickets:status", args=[ticket.pk]), {"status_code": "closed"})
        self.assertEqual(allowed.status_code, 200)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, self.closed_status)

    def test_ticket_list_is_scoped_to_owner(self):
        self.create_ticket()
        self.create_ticket(creator=self.other)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("tickets:list-create"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["tickets"]), 1)
