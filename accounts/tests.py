from django.test import TestCase
from django.urls import reverse

from .models import User


def make_user(username, role, **kw):
    return User.objects.create_user(username=username, password="pass-12345-x", role=role, **kw)


class RoleAccessTests(TestCase):
    def setUp(self):
        self.staff = make_user("s", User.Role.STAFF)
        self.kitchen = make_user("k", User.Role.KITCHEN)
        self.manager = make_user("m", User.Role.MANAGER)

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(reverse("tables:select"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp["Location"])

    def test_home_redirects_by_role(self):
        expected = {
            self.staff: reverse("tables:select"),
            self.kitchen: reverse("kitchen:board"),
            self.manager: reverse("tables:manage"),
        }
        for user, url in expected.items():
            self.client.force_login(user)
            self.assertRedirects(self.client.get(reverse("home")), url, fetch_redirect_response=False)

    def test_login_redirects_by_role(self):
        resp = self.client.post(reverse("accounts:login"), {"username": "k", "password": "pass-12345-x"})
        self.assertRedirects(resp, reverse("kitchen:board"), fetch_redirect_response=False)

    def test_wrong_password_rejected(self):
        resp = self.client.post(reverse("accounts:login"), {"username": "k", "password": "wrong"})
        self.assertEqual(resp.status_code, 200)

    def test_kitchen_cannot_open_manager_or_table_pages(self):
        self.client.force_login(self.kitchen)
        for name in ("tables:manage", "tables:select", "menu:item_list", "orders:list"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_staff_cannot_open_manager_pages(self):
        self.client.force_login(self.staff)
        for name in ("tables:manage", "menu:item_list", "menu:category_list", "kitchen:board", "menu:item_create"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_manager_can_open_every_page(self):
        self.client.force_login(self.manager)
        for name in ("tables:select", "tables:manage", "orders:list", "kitchen:board",
                     "menu:item_list", "menu:category_list", "menu:item_create"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_superuser_is_manager(self):
        su = User.objects.create_superuser("root", password="pass-12345-x")
        self.assertEqual(su.role, User.Role.MANAGER)

    def test_password_is_hashed(self):
        self.assertNotEqual(self.staff.password, "pass-12345-x")

    def test_manager_and_superuser_can_open_every_page(self):
        from menu.models import Category
        from tables.models import DiningTable
        table = DiningTable.objects.create(table_number="1")
        cat = Category.objects.create(name="ผัด")
        urls = [
            reverse("tables:select"),
            reverse("tables:manage"), reverse("tables:create"),
            reverse("menu:item_list"), reverse("menu:item_create"),
            reverse("menu:category_list"), reverse("menu:category_create"),
            reverse("menu:category_edit", args=[cat.pk]),
            reverse("orders:list"), reverse("orders:create", args=[table.pk]),
            reverse("kitchen:board"),
        ]
        admin = User.objects.create_superuser("root", password="pass-12345-x")
        for user in (self.manager, admin):
            self.client.force_login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, (user.username, url))
