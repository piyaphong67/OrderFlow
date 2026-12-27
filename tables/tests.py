from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import User

from .models import DiningTable


def login(client, role):
    user = User.objects.create_user(username=f"u-{role}", password="x-pass-12345", role=role)
    client.force_login(user)
    return user


class DiningTableModelTests(TestCase):
    def test_duplicate_number_rejected_case_insensitive(self):
        DiningTable.objects.create(table_number="A1")
        with self.assertRaises(ValidationError):
            DiningTable(table_number="a1").full_clean()

    def test_number_is_trimmed(self):
        t = DiningTable.objects.create(table_number="  7 ")
        self.assertEqual(t.table_number, "7")

    def test_cannot_deactivate_occupied(self):
        t = DiningTable.objects.create(table_number="1", status=DiningTable.Status.OCCUPIED)
        with self.assertRaises(ValidationError):
            t.deactivate()
        t.refresh_from_db()
        self.assertEqual(t.status, DiningTable.Status.OCCUPIED)

    def test_deactivate_and_activate(self):
        t = DiningTable.objects.create(table_number="1")
        t.deactivate()
        self.assertEqual(t.status, DiningTable.Status.INACTIVE)
        t.activate()
        self.assertEqual(t.status, DiningTable.Status.AVAILABLE)


class SeedTablesTests(TestCase):
    def test_seed_is_idempotent_and_not_a_cap(self):
        call_command("seed_tables", verbosity=0)
        call_command("seed_tables", verbosity=0)
        self.assertEqual(DiningTable.objects.count(), 38)
        DiningTable.objects.create(table_number="39")
        self.assertEqual(DiningTable.objects.count(), 39)


class TableViewTests(TestCase):
    def test_select_page_reads_tables_from_database(self):
        login(self.client, User.Role.STAFF)
        for n in ("1", "2", "3"):
            DiningTable.objects.create(table_number=n)
        DiningTable.objects.create(table_number="9", status=DiningTable.Status.INACTIVE)
        resp = self.client.get(reverse("tables:select"))
        self.assertEqual(len(resp.context["tables"]), 3)

    def test_numeric_ordering(self):
        login(self.client, User.Role.STAFF)
        for n in ("10", "2", "1"):
            DiningTable.objects.create(table_number=n)
        numbers = [t.table_number for t in self.client.get(reverse("tables:select")).context["tables"]]
        self.assertEqual(numbers, ["1", "2", "10"])

    def test_manager_can_create_table(self):
        login(self.client, User.Role.MANAGER)
        resp = self.client.post(reverse("tables:create"), {"table_number": "40", "display_name": ""})
        self.assertRedirects(resp, reverse("tables:manage"), fetch_redirect_response=False)
        self.assertTrue(DiningTable.objects.filter(table_number="40").exists())

    def test_duplicate_table_rejected_in_form(self):
        login(self.client, User.Role.MANAGER)
        DiningTable.objects.create(table_number="5")
        resp = self.client.post(reverse("tables:create"), {"table_number": "5", "display_name": ""})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(DiningTable.objects.filter(table_number="5").count(), 1)

    def test_staff_cannot_toggle(self):
        login(self.client, User.Role.STAFF)
        t = DiningTable.objects.create(table_number="1")
        resp = self.client.post(reverse("tables:toggle", args=[t.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_toggle_requires_post(self):
        login(self.client, User.Role.MANAGER)
        t = DiningTable.objects.create(table_number="1")
        self.assertEqual(self.client.get(reverse("tables:toggle", args=[t.pk])).status_code, 405)
