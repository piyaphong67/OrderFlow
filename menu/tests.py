from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import User

from .models import Category, MenuItem


def login(client, role):
    user = User.objects.create_user(username=f"u-{role}", password="x-pass-12345", role=role)
    client.force_login(user)


class MenuModelTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="ผัด")

    def test_price_is_decimal(self):
        item = MenuItem.objects.create(category=self.cat, name="ผัดไทย", price=Decimal("90.00"))
        item.refresh_from_db()
        self.assertIsInstance(item.price, Decimal)

    def test_negative_price_rejected(self):
        with self.assertRaises(ValidationError):
            MenuItem(category=self.cat, name="x", price=Decimal("-1")).full_clean()

    def test_category_with_items_cannot_be_deleted(self):
        from django.db.models import ProtectedError
        MenuItem.objects.create(category=self.cat, name="a", price=Decimal("1"))
        with self.assertRaises(ProtectedError):
            self.cat.delete()


class MenuViewTests(TestCase):
    def test_manager_creates_item(self):
        login(self.client, User.Role.MANAGER)
        cat = Category.objects.create(name="ต้ม")
        resp = self.client.post(reverse("menu:item_create"), {
            "category": cat.pk, "name": "ต้มยำกุ้ง", "description": "", "price": "150.00", "is_available": "on",
        })
        self.assertRedirects(resp, reverse("menu:item_list"), fetch_redirect_response=False)
        self.assertEqual(MenuItem.objects.get().price, Decimal("150.00"))

    def test_staff_cannot_create_item(self):
        login(self.client, User.Role.STAFF)
        self.assertEqual(self.client.get(reverse("menu:item_create")).status_code, 403)

    def test_inactive_category_not_selectable_for_new_item(self):
        login(self.client, User.Role.MANAGER)
        Category.objects.create(name="ปิด", is_active=False)
        resp = self.client.get(reverse("menu:item_create"))
        self.assertEqual(resp.context["form"].fields["category"].queryset.count(), 0)

    def test_toggle_availability(self):
        login(self.client, User.Role.MANAGER)
        cat = Category.objects.create(name="ผัด")
        item = MenuItem.objects.create(category=cat, name="a", price=Decimal("1"))
        self.client.post(reverse("menu:item_toggle", args=[item.pk]))
        item.refresh_from_db()
        self.assertFalse(item.is_available)

    def test_seed_demo_menu_idempotent(self):
        call_command("seed_demo_menu", verbosity=0)
        n = MenuItem.objects.count()
        call_command("seed_demo_menu", verbosity=0)
        self.assertEqual(MenuItem.objects.count(), n)
