from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from menu.models import Category, MenuItem
from tables.models import DiningTable

from . import services
from .models import Order, OrderItem


class OrderTestBase(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("staff", password="x-pass-12345", role=User.Role.STAFF)
        self.kitchen = User.objects.create_user("kitchen", password="x-pass-12345", role=User.Role.KITCHEN)
        self.manager = User.objects.create_user("manager", password="x-pass-12345", role=User.Role.MANAGER)
        self.table = DiningTable.objects.create(table_number="1")
        self.table2 = DiningTable.objects.create(table_number="2")
        self.cat = Category.objects.create(name="ผัด")
        self.pad = MenuItem.objects.create(category=self.cat, name="ผัดไทย", price=Decimal("90.00"))
        self.rice = MenuItem.objects.create(category=self.cat, name="ข้าวสวย", price=Decimal("15.00"))

    def place(self, table=None, lines=None, note=""):
        return services.place_order(
            table_id=(table or self.table).pk,
            lines=lines if lines is not None else {self.pad.pk: 2, self.rice.pk: 1},
            note=note, user=self.staff,
        )


class PlaceOrderTests(OrderTestBase):
    def test_creates_order_and_occupies_table(self):
        order = self.place()
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, DiningTable.Status.OCCUPIED)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.items.count(), 2)
        self.assertEqual(order.total, Decimal("195.00"))

    def test_price_snapshot_survives_menu_price_change(self):
        order = self.place()
        self.pad.price = Decimal("120.00")
        self.pad.name = "ผัดไทยพิเศษ"
        self.pad.save()
        item = order.items.get(menu_item=self.pad)
        self.assertEqual(item.unit_price, Decimal("90.00"))
        self.assertEqual(item.item_name, "ผัดไทย")

    def test_price_comes_from_database_not_input(self):
        order = self.place(lines={self.pad.pk: 1})
        self.assertEqual(order.items.get().unit_price, Decimal("90.00"))

    def test_second_order_appends_to_open_order(self):
        first = self.place(lines={self.pad.pk: 1})
        second = self.place(lines={self.rice.pk: 3}, note="ไม่เผ็ด")
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(second.items.count(), 2)
        second.refresh_from_db()
        self.assertEqual(second.note, "ไม่เผ็ด")

    def test_rejects_empty_unavailable_inactive_and_bad_qty(self):
        with self.assertRaises(ValidationError):
            self.place(lines={})
        with self.assertRaises(ValidationError):
            self.place(lines={self.pad.pk: 0})
        with self.assertRaises(ValidationError):
            self.place(lines={self.pad.pk: 100})
        with self.assertRaises(ValidationError):
            self.place(lines={self.pad.pk: -1})
        with self.assertRaises(ValidationError):
            self.place(lines={999999: 1})
        self.rice.is_available = False
        self.rice.save()
        with self.assertRaises(ValidationError):
            self.place(lines={self.rice.pk: 1})
        self.cat.is_active = False
        self.cat.save()
        with self.assertRaises(ValidationError):
            self.place(lines={self.pad.pk: 1})
        self.table2.status = DiningTable.Status.INACTIVE
        self.table2.save()
        self.cat.is_active = True
        self.cat.save()
        with self.assertRaises(ValidationError):
            self.place(table=self.table2, lines={self.pad.pk: 1})
        self.assertEqual(Order.objects.count(), 0)

    def test_failed_order_leaves_no_partial_data(self):
        with self.assertRaises(ValidationError):
            self.place(lines={self.pad.pk: 1, 999999: 1})
        self.assertEqual(OrderItem.objects.count(), 0)
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, DiningTable.Status.AVAILABLE)

    def test_database_blocks_two_open_orders_on_one_table(self):
        self.place()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(table=self.table, created_by=self.staff)


class StatusFlowTests(OrderTestBase):
    def test_item_flow_and_order_status_sync(self):
        order = self.place(lines={self.pad.pk: 1, self.rice.pk: 1})
        pad, rice = order.items.get(menu_item=self.pad), order.items.get(menu_item=self.rice)

        services.advance_item(pad.pk, "PREPARING", self.kitchen)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PREPARING)

        services.advance_item(pad.pk, "READY", self.kitchen)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PREPARING)  # ข้าวสวยยังรอทำ

        services.advance_item(rice.pk, "PREPARING", self.kitchen)
        services.advance_item(rice.pk, "READY", self.kitchen)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)

        services.advance_item(pad.pk, "SERVED", self.staff)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)
        services.advance_item(rice.pk, "SERVED", self.staff)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SERVED)
        pad.refresh_from_db()
        self.assertIsNotNone(pad.started_at)
        self.assertIsNotNone(pad.ready_at)
        self.assertIsNotNone(pad.served_at)

    def test_adding_items_after_ready_moves_order_back(self):
        order = self.place(lines={self.pad.pk: 1})
        item = order.items.get()
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        services.advance_item(item.pk, "READY", self.kitchen)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)
        self.place(lines={self.rice.pk: 1})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PREPARING)

    def test_cannot_skip_or_go_backwards(self):
        item = self.place(lines={self.pad.pk: 1}).items.get()
        with self.assertRaises(ValidationError):
            services.advance_item(item.pk, "READY", self.kitchen)
        with self.assertRaises(ValidationError):
            services.advance_item(item.pk, "SERVED", self.staff)
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        with self.assertRaises(ValidationError):
            services.advance_item(item.pk, "PREPARING", self.kitchen)
        with self.assertRaises(ValidationError):
            services.advance_item(item.pk, "PENDING", self.kitchen)
        with self.assertRaises(ValidationError):
            services.advance_item(item.pk, "BOGUS", self.kitchen)

    def test_roles_are_enforced(self):
        item = self.place(lines={self.pad.pk: 1}).items.get()
        with self.assertRaises(PermissionDenied):
            services.advance_item(item.pk, "PREPARING", self.staff)
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        services.advance_item(item.pk, "READY", self.kitchen)
        with self.assertRaises(PermissionDenied):
            services.advance_item(item.pk, "SERVED", self.kitchen)
        services.advance_item(item.pk, "SERVED", self.manager)

    def test_manager_can_do_every_step(self):
        item = self.place(lines={self.pad.pk: 1}).items.get()
        services.advance_item(item.pk, "PREPARING", self.manager)
        services.advance_item(item.pk, "READY", self.manager)
        services.advance_item(item.pk, "SERVED", self.manager)
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.SERVED)


class CancelOrderTests(OrderTestBase):
    def test_manager_cancels_and_table_is_released(self):
        order = self.place()
        services.cancel_order(order.pk, self.manager)
        order.refresh_from_db()
        self.table.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(self.table.status, DiningTable.Status.AVAILABLE)
        self.place()  # โต๊ะเปิดบิลใหม่ได้
        self.assertEqual(Order.objects.filter(table=self.table).count(), 2)

    def test_non_manager_cannot_cancel(self):
        order = self.place()
        for user in (self.staff, self.kitchen):
            with self.assertRaises(PermissionDenied):
                services.cancel_order(order.pk, user)

    def test_cannot_cancel_twice_or_advance_cancelled(self):
        order = self.place(lines={self.pad.pk: 1})
        item = order.items.get()
        services.cancel_order(order.pk, self.manager)
        with self.assertRaises(ValidationError):
            services.cancel_order(order.pk, self.manager)
        with self.assertRaises(ValidationError):
            services.advance_item(item.pk, "PREPARING", self.kitchen)


class OrderViewTests(OrderTestBase):
    def post_order(self, token, **extra):
        data = {"token": token, f"qty_{self.pad.pk}": "2", "note": "ไม่ใส่ถั่ว"}
        data.update(extra)
        return self.client.post(reverse("orders:create", args=[self.table.pk]), data)

    def test_create_flow_and_double_submit_is_blocked(self):
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("orders:create", args=[self.table.pk]))
        self.assertEqual(resp.status_code, 200)
        token = resp.context["token"]
        self.assertRedirects(self.post_order(token), reverse("orders:list"), fetch_redirect_response=False)
        self.assertRedirects(self.post_order(token), reverse("orders:list"), fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)

    def test_post_without_token_creates_nothing(self):
        self.client.force_login(self.staff)
        self.client.get(reverse("orders:create", args=[self.table.pk]))
        self.post_order("forged")
        self.assertEqual(Order.objects.count(), 0)

    def test_invalid_quantity_text_is_rejected(self):
        self.client.force_login(self.staff)
        token = self.client.get(reverse("orders:create", args=[self.table.pk])).context["token"]
        self.post_order(token, **{f"qty_{self.pad.pk}": "abc"})
        self.assertEqual(Order.objects.count(), 0)

    def test_kitchen_cannot_create_or_list(self):
        self.client.force_login(self.kitchen)
        self.assertEqual(self.client.get(reverse("orders:create", args=[self.table.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("orders:list")).status_code, 403)

    def test_inactive_table_cannot_be_ordered(self):
        self.client.force_login(self.staff)
        self.table.status = DiningTable.Status.INACTIVE
        self.table.save()
        resp = self.client.get(reverse("orders:create", args=[self.table.pk]))
        self.assertRedirects(resp, reverse("tables:select"), fetch_redirect_response=False)

    def test_staff_serves_ready_item_via_view(self):
        order = self.place(lines={self.pad.pk: 1})
        item = order.items.get()
        services.advance_item(item.pk, "PREPARING", self.kitchen)
        services.advance_item(item.pk, "READY", self.kitchen)
        self.client.force_login(self.staff)
        self.client.post(reverse("orders:item_serve", args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.SERVED)

    def test_serve_requires_post_and_blocks_open_redirect(self):
        item = self.place(lines={self.pad.pk: 1}).items.get()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("orders:item_serve", args=[item.pk])).status_code, 405)
        resp = self.client.post(reverse("orders:item_serve", args=[item.pk]), {"next": "https://evil.example/"})
        self.assertRedirects(resp, reverse("orders:list"), fetch_redirect_response=False)

    def test_only_manager_cancels_via_view(self):
        order = self.place()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(reverse("orders:cancel", args=[order.pk])).status_code, 403)
        self.client.force_login(self.manager)
        self.client.post(reverse("orders:cancel", args=[order.pk]))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)

    def test_order_list_shows_open_orders(self):
        order = self.place()
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("orders:list"))
        self.assertEqual([o.pk for o in resp.context["orders"]], [order.pk])


class ManagerAccessTests(OrderTestBase):
    def test_manager_can_do_every_step(self):
        item = self.place(lines={self.pad.pk: 1}).items.get()
        services.advance_item(item.pk, "PREPARING", self.manager)
        services.advance_item(item.pk, "READY", self.manager)
        services.advance_item(item.pk, "SERVED", self.manager)
        item.refresh_from_db()
        self.assertEqual(item.status, OrderItem.Status.SERVED)

    def test_manager_opens_every_page(self):
        order = self.place()
        self.client.force_login(self.manager)
        urls = [
            reverse("tables:select"), reverse("tables:manage"), reverse("menu:item_list"),
            reverse("menu:category_list"), reverse("orders:list"), reverse("orders:detail", args=[order.pk]),
            reverse("orders:create", args=[self.table2.pk]), reverse("kitchen:board"),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_order_list_filters_by_table(self):
        mine = self.place(table=self.table)
        self.place(table=self.table2)
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("orders:list"), {"table": self.table.pk})
        self.assertEqual([o.pk for o in resp.context["orders"]], [mine.pk])
        self.assertEqual(resp.context["open_count"], 2)
        counts = {t.pk: n for t, n in resp.context["table_chips"]}
        self.assertEqual(counts, {self.table.pk: 1, self.table2.pk: 1})

    def test_table_chips_only_list_tables_with_open_orders(self):
        empty = DiningTable.objects.create(table_number="3")
        order = self.place(table=self.table)
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("orders:list"))
        chip_ids = [t.pk for t, n in resp.context["table_chips"]]
        self.assertEqual(chip_ids, [self.table.pk])
        self.assertNotIn(empty.pk, chip_ids)
        services.cancel_order(order.pk, self.manager)  # ออเดอร์ปิดแล้ว โต๊ะหายจากปุ่ม
        resp = self.client.get(reverse("orders:list"))
        self.assertEqual(resp.context["table_chips"], [])
