from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from menu.models import Category, MenuItem
from orders import services
from orders.models import OrderItem
from tables.models import DiningTable


class KitchenBoardTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("staff", password="x-pass-12345", role=User.Role.STAFF)
        self.kitchen = User.objects.create_user("kitchen", password="x-pass-12345", role=User.Role.KITCHEN)
        self.manager = User.objects.create_user("manager", password="x-pass-12345", role=User.Role.MANAGER)
        self.fry = Category.objects.create(name="ผัด")
        self.soup = Category.objects.create(name="ต้ม")
        self.pad = MenuItem.objects.create(category=self.fry, name="ผัดไทย", price=Decimal("90"))
        self.krapao = MenuItem.objects.create(category=self.fry, name="กะเพรา", price=Decimal("70"))
        self.tomyum = MenuItem.objects.create(category=self.soup, name="ต้มยำกุ้ง", price=Decimal("150"))
        self.t1 = DiningTable.objects.create(table_number="1")
        self.t2 = DiningTable.objects.create(table_number="2")
        self.o1 = services.place_order(
            table_id=self.t1.pk, lines={self.pad.pk: 1, self.tomyum.pk: 2}, note="เผ็ดน้อย", user=self.staff)
        self.o2 = services.place_order(table_id=self.t2.pk, lines={self.krapao.pk: 1}, note="", user=self.staff)
        self.client.force_login(self.kitchen)

    def groups(self, **params):
        resp = self.client.get(reverse("kitchen:board"), params)
        self.assertEqual(resp.status_code, 200)
        return {g["title"]: g["items"] for g in resp.context["groups"]}, resp

    def test_kitchen_and_manager_can_open_staff_cannot(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("kitchen:board")).status_code, 403)
        self.client.force_login(self.manager)  # ผู้จัดการ/แอดมินเข้าได้ทุกหน้า
        self.assertEqual(self.client.get(reverse("kitchen:board")).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("kitchen:board")).status_code, 302)

    def test_items_are_grouped_by_category(self):
        groups, _ = self.groups(group="category")
        self.assertEqual(set(groups), {"ผัด", "ต้ม"})
        self.assertEqual(sorted(i.item_name for i in groups["ผัด"]), ["กะเพรา", "ผัดไทย"])
        self.assertEqual([i.item_name for i in groups["ต้ม"]], ["ต้มยำกุ้ง"])

    def test_filter_by_category_and_status(self):
        groups, _ = self.groups(group="category", category=self.soup.pk)
        self.assertEqual(set(groups), {"ต้ม"})
        item = self.o1.items.get(menu_item=self.pad)
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        groups, _ = self.groups(group="category", status="PREPARING")
        self.assertEqual([i.item_name for g in groups.values() for i in g], ["ผัดไทย"])

    def test_default_view_is_one_card_per_order(self):
        groups, resp = self.groups()
        self.assertEqual(resp.context["group"], "order")
        self.assertEqual(len(groups), 2)

    def test_stats_count_orders_by_status(self):
        _, resp = self.groups()
        self.assertEqual(resp.context["stats"], {"total": 2, "pending": 2, "preparing": 0, "ready": 0})
        item = self.o2.items.get()
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        _, resp = self.groups()
        self.assertEqual(resp.context["stats"], {"total": 2, "pending": 1, "preparing": 1, "ready": 0})

    def test_order_view_filters_by_category(self):
        groups, _ = self.groups(category=self.soup.pk)
        items = [i.item_name for g in groups.values() for i in g]
        self.assertEqual(items, ["ต้มยำกุ้ง"])

    def test_served_items_hidden_in_category_view_but_shown_on_table_cards(self):
        item = self.o2.items.get()
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        services.advance_item(item.pk, "READY", self.kitchen)
        services.advance_item(item.pk, "SERVED", self.staff)
        groups, _ = self.groups(group="category")
        self.assertNotIn("กะเพรา", [i.item_name for g in groups.values() for i in g])
        groups, _ = self.groups(group="order")
        self.assertIn("กะเพรา", [i.item_name for g in groups.values() for i in g])

    def test_fully_served_order_is_listed_last(self):
        item = self.o1.items.get(menu_item=self.pad)
        for to, user in (("PREPARING", self.kitchen), ("READY", self.kitchen), ("SERVED", self.staff)):
            services.advance_item(item.pk, to, user)
        for it in self.o1.items.exclude(pk=item.pk):
            for to, user in (("PREPARING", self.kitchen), ("READY", self.kitchen), ("SERVED", self.staff)):
                services.advance_item(it.pk, to, user)
        resp = self.client.get(reverse("kitchen:board"))
        self.assertEqual([g["order"].pk for g in resp.context["groups"]], [self.o2.pk, self.o1.pk])

    def test_cancelled_orders_are_hidden_everywhere(self):
        services.cancel_order(self.o1.pk, self.manager)
        services.cancel_order(self.o2.pk, self.manager)
        for group in ("order", "category"):
            groups, resp = self.groups(group=group)
            self.assertEqual(groups, {})
            self.assertEqual(resp.context["total"], 0)

    def test_advance_via_view_and_invalid_input(self):
        item = self.o2.items.get()
        url = reverse("kitchen:item_advance", args=[item.pk])
        self.client.post(url, {"to": "READY"})  # ข้ามขั้นไม่ได้
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.PENDING)
        self.client.post(url, {"to": "PREPARING"})
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.PREPARING)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_staff_cannot_use_kitchen_advance(self):
        item = self.o2.items.get()
        self.client.force_login(self.staff)
        resp = self.client.post(reverse("kitchen:item_advance", args=[item.pk]), {"to": "PREPARING"})
        self.assertEqual(resp.status_code, 403)
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.PENDING)

    def test_unknown_item_is_404(self):
        resp = self.client.post(reverse("kitchen:item_advance", args=[99999]), {"to": "PREPARING"})
        self.assertEqual(resp.status_code, 404)

    def test_manager_can_advance_items_in_kitchen(self):
        item = self.o2.items.get()
        self.client.force_login(self.manager)
        self.client.post(reverse("kitchen:item_advance", args=[item.pk]), {"to": "PREPARING"})
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.PREPARING)


class KitchenDetailTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("staff", password="x-pass-12345", role=User.Role.STAFF)
        self.kitchen = User.objects.create_user("kitchen", password="x-pass-12345", role=User.Role.KITCHEN)
        self.manager = User.objects.create_user("manager", password="x-pass-12345", role=User.Role.MANAGER)
        self.fry = Category.objects.create(name="ผัด")
        self.soup = Category.objects.create(name="ต้ม")
        self.pad = MenuItem.objects.create(category=self.fry, name="ผัดไทย", price=Decimal("90"))
        self.krapao = MenuItem.objects.create(category=self.fry, name="กะเพรา", price=Decimal("70"))
        self.tomyum = MenuItem.objects.create(category=self.soup, name="ต้มยำกุ้ง", price=Decimal("150"))
        self.t1 = DiningTable.objects.create(table_number="1")
        self.t2 = DiningTable.objects.create(table_number="2")
        self.o1 = services.place_order(
            table_id=self.t1.pk, lines={self.pad.pk: 2, self.tomyum.pk: 1}, note="ไม่เผ็ด", user=self.staff)
        self.o2 = services.place_order(
            table_id=self.t2.pk, lines={self.pad.pk: 1, self.krapao.pk: 1}, note="", user=self.staff)
        self.client.force_login(self.kitchen)
        self.url = reverse("kitchen:detail")

    def names(self, resp):
        return [s["category"].name for s in resp.context["sections"]]

    def test_roles(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_without_assignment_shows_all_categories(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.context["scope"], "all")
        self.assertEqual(self.names(resp), ["ต้ม", "ผัด"])

    def test_dish_totals_are_summed_across_orders(self):
        resp = self.client.get(self.url)
        fry = next(s for s in resp.context["sections"] if s["category"].pk == self.fry.pk)
        pad = next(d for d in fry["dishes"] if d["name"] == "ผัดไทย")
        self.assertEqual((pad["to_cook"], pad["ready"], pad["tables"]), (3, 0, 2))
        self.assertEqual(fry["counts"], {"pending": 3, "preparing": 0, "ready": 0})

    def test_ready_quantity_is_counted_separately(self):
        item = self.o2.items.get(menu_item=self.pad)
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        services.advance_item(item.pk, "READY", self.kitchen)
        resp = self.client.get(self.url)
        fry = next(s for s in resp.context["sections"] if s["category"].pk == self.fry.pk)
        pad = next(d for d in fry["dishes"] if d["name"] == "ผัดไทย")
        self.assertEqual((pad["to_cook"], pad["ready"]), (2, 1))

    def test_assigned_categories_limit_the_default_view(self):
        resp = self.client.post(reverse("kitchen:set_categories"), {"categories": [self.soup.pk]})
        self.assertRedirects(resp, self.url, fetch_redirect_response=False)
        self.assertEqual(list(self.kitchen.responsible_categories.all()), [self.soup])
        resp = self.client.get(self.url)
        self.assertEqual(resp.context["scope"], "mine")
        self.assertEqual(self.names(resp), ["ต้ม"])
        resp = self.client.get(self.url, {"scope": "all"})
        self.assertEqual(self.names(resp), ["ต้ม", "ผัด"])

    def test_assigned_category_with_no_work_is_still_shown(self):
        self.client.post(reverse("kitchen:set_categories"), {"categories": [self.soup.pk]})
        services.cancel_order(self.o1.pk, self.manager)
        resp = self.client.get(self.url)
        self.assertEqual(self.names(resp), ["ต้ม"])
        self.assertEqual(resp.context["sections"][0]["items"], [])

    def test_clearing_assignment_shows_everything_again(self):
        self.client.post(reverse("kitchen:set_categories"), {"categories": [self.soup.pk]})
        self.client.post(reverse("kitchen:set_categories"), {})
        self.assertEqual(self.kitchen.responsible_categories.count(), 0)
        self.assertEqual(self.client.get(self.url).context["scope"], "all")

    def test_category_filter_and_out_of_scope_category_ignored(self):
        resp = self.client.get(self.url, {"category": self.fry.pk})
        self.assertEqual(self.names(resp), ["ผัด"])
        self.client.post(reverse("kitchen:set_categories"), {"categories": [self.soup.pk]})
        resp = self.client.get(self.url, {"scope": "mine", "category": self.fry.pk})
        self.assertEqual(self.names(resp), ["ต้ม"])

    def test_served_items_and_cancelled_orders_are_not_listed(self):
        item = self.o2.items.get(menu_item=self.krapao)
        for to, user in (("PREPARING", self.kitchen), ("READY", self.kitchen), ("SERVED", self.staff)):
            services.advance_item(item.pk, to, user)
        resp = self.client.get(self.url)
        fry = next(s for s in resp.context["sections"] if s["category"].pk == self.fry.pk)
        self.assertNotIn("กะเพรา", [i.item_name for i in fry["items"]])
        services.cancel_order(self.o1.pk, self.manager)
        services.cancel_order(self.o2.pk, self.manager)
        self.assertEqual(self.client.get(self.url).context["sections"], [])

    def test_set_categories_validation_and_permissions(self):
        url = reverse("kitchen:set_categories")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {"categories": ["abc"]})
        self.client.post(url, {"categories": [99999]})
        self.assertEqual(self.kitchen.responsible_categories.count(), 0)
        off = Category.objects.create(name="ปิด", is_active=False)
        self.client.post(url, {"categories": [off.pk]})
        self.assertEqual(self.kitchen.responsible_categories.count(), 0)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url, {"categories": [self.soup.pk]}).status_code, 403)

    def test_assignment_is_per_user(self):
        self.client.post(reverse("kitchen:set_categories"), {"categories": [self.soup.pk]})
        other = User.objects.create_user("kitchen2", password="x-pass-12345", role=User.Role.KITCHEN)
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url).context["scope"], "all")
