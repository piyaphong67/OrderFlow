from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from menu.models import MenuItem
from tables.models import DiningTable


class Order(models.Model):
    """ออเดอร์ของโต๊ะ: โต๊ะหนึ่งมีออเดอร์ที่เปิดอยู่ได้ครั้งละ 1 ใบ สถานะรวมสรุปจากสถานะรายเมนู"""

    class Status(models.TextChoices):
        PENDING = "PENDING", "รอทำ"
        PREPARING = "PREPARING", "กำลังทำ"
        READY = "READY", "พร้อมเสิร์ฟ"
        SERVED = "SERVED", "เสิร์ฟแล้ว"
        CANCELLED = "CANCELLED", "ยกเลิก"

    # ออเดอร์ที่ยังเปิดอยู่ (Phase 4 จะเพิ่มสถานะ "ชำระแล้ว" ซึ่งเป็นสถานะปิด)
    OPEN_STATUSES = (Status.PENDING, Status.PREPARING, Status.READY, Status.SERVED)

    table = models.ForeignKey(DiningTable, on_delete=models.PROTECT, related_name="orders", verbose_name="โต๊ะ")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    note = models.CharField("หมายเหตุ", max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "ออเดอร์"
        verbose_name_plural = "ออเดอร์"
        constraints = [
            # กันเปิดออเดอร์ซ้อนบนโต๊ะเดียวกัน แม้มีการกดพร้อมกัน
            models.UniqueConstraint(
                fields=["table"],
                condition=Q(status__in=["PENDING", "PREPARING", "READY", "SERVED"]),
                name="one_open_order_per_table",
            ),
        ]

    def __str__(self):
        return f"#{self.pk} {self.table.label}"

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def total(self):
        return sum((item.line_total for item in self.items.all()), Decimal("0"))

    def recalculate_status(self):
        """สรุปสถานะออเดอร์จากสถานะรายเมนู (เหมือนที่ mockup ทำ)"""
        if self.status == self.Status.CANCELLED:
            return
        item_status = OrderItem.Status
        statuses = list(self.items.values_list("status", flat=True))
        if not statuses:
            return
        if all(s == item_status.SERVED for s in statuses):
            new = self.Status.SERVED
        elif all(s in (item_status.READY, item_status.SERVED) for s in statuses):
            new = self.Status.READY
        elif any(s in (item_status.PREPARING, item_status.READY, item_status.SERVED) for s in statuses):
            new = self.Status.PREPARING
        else:
            new = self.Status.PENDING
        if new != self.status:
            self.status = new
            self.save(update_fields=["status", "updated_at"])


class OrderItem(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "รอทำ"
        PREPARING = "PREPARING", "กำลังทำ"
        READY = "READY", "พร้อมเสิร์ฟ"
        SERVED = "SERVED", "เสิร์ฟแล้ว"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    menu_item = models.ForeignKey(MenuItem, on_delete=models.PROTECT, related_name="order_items")
    # เก็บชื่อและราคา ณ ตอนสั่งไว้ แม้ภายหลังผู้จัดการแก้ราคาหรือชื่อเมนู ประวัติจะไม่เปลี่ยน
    item_name = models.CharField(max_length=150)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    quantity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(99)])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    served_at = models.DateTimeField(null=True, blank=True)

    BORDER_CLASSES = {
        "PENDING": "border-slate-300", "PREPARING": "border-amber-400",
        "READY": "border-blue-500", "SERVED": "border-green-500",
    }
    TEXT_CLASSES = {
        "PENDING": "text-slate-500", "PREPARING": "text-amber-600",
        "READY": "text-blue-600", "SERVED": "text-green-600",
    }

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = "รายการอาหารในออเดอร์"
        verbose_name_plural = "รายการอาหารในออเดอร์"

    def __str__(self):
        return f"{self.item_name} x{self.quantity}"

    @property
    def border_class(self):
        return self.BORDER_CLASSES.get(self.status, "border-slate-300")

    @property
    def text_class(self):
        return self.TEXT_CLASSES.get(self.status, "text-slate-500")

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    def stamp(self, new_status):
        now = timezone.now()
        field = {"PREPARING": "started_at", "READY": "ready_at", "SERVED": "served_at"}.get(new_status)
        if field:
            setattr(self, field, now)
