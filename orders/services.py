"""ตรรกะธุรกิจของออเดอร์ทั้งหมดอยู่ที่นี่ เพื่อให้ตรวจสอบฝั่ง Server เสมอ ไม่เชื่อค่าจากหน้าเว็บ"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from accounts.permissions import KITCHEN, MANAGER, STAFF, has_role
from menu.models import MenuItem
from tables.models import DiningTable

from .models import Order, OrderItem

MAX_QTY = 99
MAX_NOTE = 255

# ลำดับสถานะรายเมนูที่อนุญาต (ข้ามขั้นไม่ได้ ย้อนกลับไม่ได้)
TRANSITIONS = {
    OrderItem.Status.PENDING: OrderItem.Status.PREPARING,
    OrderItem.Status.PREPARING: OrderItem.Status.READY,
    OrderItem.Status.READY: OrderItem.Status.SERVED,
}
# ใครเปลี่ยนเป็นสถานะปลายทางนั้นได้: ครัวทำอาหาร, พนักงานเสิร์ฟ, ผู้จัดการ/แอดมินทำได้ทุกขั้น
ROLE_FOR_TARGET = {
    OrderItem.Status.PREPARING: (KITCHEN, MANAGER),
    OrderItem.Status.READY: (KITCHEN, MANAGER),
    OrderItem.Status.SERVED: (STAFF, MANAGER),
}


def release_table_if_idle(table):
    """คืนโต๊ะเป็นว่างเมื่อไม่มีออเดอร์เปิดค้าง (เรียกใช้ตอนยกเลิก และตอนชำระเงินใน Phase 4)"""
    still_open = Order.objects.filter(table=table, status__in=Order.OPEN_STATUSES).exists()
    if not still_open and table.status == DiningTable.Status.OCCUPIED:
        table.status = DiningTable.Status.AVAILABLE
        table.save(update_fields=["status", "updated_at"])


@transaction.atomic
def place_order(*, table_id, lines, note, user):
    """สร้างออเดอร์ หรือเพิ่มรายการเข้าออเดอร์ที่เปิดอยู่ของโต๊ะนั้น

    lines: {menu_item_id: quantity}  ราคาถูกอ่านจากฐานข้อมูลเสมอ ไม่รับราคาจากผู้ใช้
    """
    table = DiningTable.objects.select_for_update().get(pk=table_id)
    if table.status == DiningTable.Status.INACTIVE:
        raise ValidationError("โต๊ะนี้ปิดใช้งานอยู่")

    lines = {mid: qty for mid, qty in lines.items() if qty}
    if not lines:
        raise ValidationError("กรุณาเลือกเมนูอย่างน้อย 1 รายการ")
    if any(qty < 1 or qty > MAX_QTY for qty in lines.values()):
        raise ValidationError(f"จำนวนต่อเมนูต้องอยู่ระหว่าง 1 ถึง {MAX_QTY}")

    note = (note or "").strip()
    if len(note) > MAX_NOTE:
        raise ValidationError(f"หมายเหตุยาวเกิน {MAX_NOTE} ตัวอักษร")

    menu_items = {
        m.pk: m
        for m in MenuItem.objects.filter(pk__in=lines.keys(), is_available=True, category__is_active=True)
    }
    if set(lines) - set(menu_items):
        raise ValidationError("มีเมนูที่ไม่พร้อมขายหรือไม่มีในระบบ กรุณาเลือกใหม่")

    order = Order.objects.select_for_update().filter(table=table, status__in=Order.OPEN_STATUSES).first()
    if order is None:
        order = Order.objects.create(table=table, note=note, created_by=user)
    elif note:
        order.note = f"{order.note} / {note}"[:MAX_NOTE] if order.note else note
        order.save(update_fields=["note", "updated_at"])

    for menu_id, qty in lines.items():
        menu_item = menu_items[menu_id]
        OrderItem.objects.create(
            order=order,
            menu_item=menu_item,
            item_name=menu_item.name,
            unit_price=menu_item.price,
            quantity=qty,
        )

    order.recalculate_status()
    if table.status != DiningTable.Status.OCCUPIED:
        table.status = DiningTable.Status.OCCUPIED
        table.save(update_fields=["status", "updated_at"])
    return order


@transaction.atomic
def advance_item(item_id, to_status, user):
    """เลื่อนสถานะรายเมนูทีละขั้น พร้อมตรวจสิทธิ์ตามบทบาท"""
    item = OrderItem.objects.select_for_update().get(pk=item_id)
    order = Order.objects.select_for_update().get(pk=item.order_id)

    if order.status == Order.Status.CANCELLED:
        raise ValidationError("ออเดอร์นี้ถูกยกเลิกแล้ว")
    if to_status not in OrderItem.Status.values:
        raise ValidationError("สถานะไม่ถูกต้อง")
    to_status = OrderItem.Status(to_status)
    if TRANSITIONS.get(item.status) != to_status:
        raise ValidationError("ลำดับสถานะไม่ถูกต้อง หรือรายการนี้ถูกอัปเดตไปแล้ว")
    if not has_role(user, *ROLE_FOR_TARGET[to_status]):
        raise PermissionDenied

    item.status = to_status
    item.stamp(to_status)
    item.save()
    order.recalculate_status()
    return item


@transaction.atomic
def cancel_order(order_id, user):
    """ยกเลิกทั้งออเดอร์ (เฉพาะผู้จัดการ) ใช้ได้เฉพาะออเดอร์ที่ยังเปิดอยู่"""
    if not has_role(user, MANAGER):
        raise PermissionDenied
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == Order.Status.CANCELLED:
        raise ValidationError("ออเดอร์นี้ถูกยกเลิกไปแล้ว")
    if not order.is_open:
        raise ValidationError("ออเดอร์นี้ปิดแล้ว ยกเลิกไม่ได้")
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    release_table_if_idle(order.table)
    return order
