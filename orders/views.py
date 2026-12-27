import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Prefetch
from django.db.models.functions import Length
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import MANAGER, STAFF, role_required
from config.utils import safe_next
from menu.models import Category, MenuItem
from tables.models import DiningTable

from . import services
from .models import Order, OrderItem

TOKEN_KEY = "order_form_token"


@role_required(STAFF, MANAGER)
def order_create(request, table_id):
    table = get_object_or_404(DiningTable, pk=table_id)
    if table.status == DiningTable.Status.INACTIVE:
        messages.error(request, "โต๊ะนี้ปิดใช้งานอยู่")
        return redirect("tables:select")

    if request.method == "POST":
        # token ใช้ได้ครั้งเดียว กันกดส่งซ้ำ/รีเฟรชหน้าแล้วได้ออเดอร์ซ้อน
        expected = request.session.pop(TOKEN_KEY, None)
        if not expected or request.POST.get("token") != expected:
            messages.warning(request, "ออเดอร์นี้ถูกส่งไปแล้ว กรุณาตรวจสอบในหน้าติดตามออเดอร์")
            return redirect("orders:list")

        lines = {}
        try:
            for key, value in request.POST.items():
                if key.startswith("qty_"):
                    qty = int(value or 0)
                    if qty < 0:
                        raise ValueError
                    if qty:
                        lines[int(key[4:])] = qty
        except ValueError:
            messages.error(request, "จำนวนที่ระบุไม่ถูกต้อง")
            return redirect(request.path)

        try:
            order = services.place_order(
                table_id=table.pk, lines=lines, note=request.POST.get("note", ""), user=request.user
            )
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
            return redirect(request.path)
        messages.success(request, f"บันทึกออเดอร์ #{order.pk} ของ {table.label} เรียบร้อย")
        return redirect("orders:list")

    token = uuid.uuid4().hex
    request.session[TOKEN_KEY] = token
    categories = Category.objects.filter(is_active=True).prefetch_related(
        Prefetch("items", queryset=MenuItem.objects.filter(is_available=True), to_attr="available_items")
    )
    categories = [c for c in categories if c.available_items]
    current_order = Order.objects.filter(table=table, status__in=Order.OPEN_STATUSES).first()
    return render(request, "orders/create.html", {
        "table": table, "categories": categories, "token": token, "current_order": current_order,
    })


@role_required(STAFF, MANAGER)
def order_list(request):
    status = request.GET.get("status", "")
    table = request.GET.get("table", "")
    if status in Order.Status.values:
        orders = Order.objects.filter(status=status)
    else:
        status = ""
        orders = Order.objects.filter(status__in=Order.OPEN_STATUSES)
    if table.isdigit():
        orders = orders.filter(table_id=int(table))
    else:
        table = ""
    orders = (
        orders.select_related("table")
        .prefetch_related(Prefetch("items", queryset=OrderItem.objects.select_related("menu_item")))
        .order_by("created_at")[:100]
    )

    open_per_table = dict(
        Order.objects.filter(status__in=Order.OPEN_STATUSES).order_by().values_list("table_id").annotate(n=Count("pk"))
    )
    # ปุ่มกรองโต๊ะ: แสดงเฉพาะโต๊ะที่ยังมีออเดอร์เปิดอยู่
    tables = DiningTable.objects.filter(pk__in=open_per_table.keys()).order_by(Length("table_number"), "table_number")
    return render(request, "orders/list.html", {
        "orders": orders, "status": status, "table": table,
        "table_chips": [(t, open_per_table[t.pk]) for t in tables],
        "open_count": sum(open_per_table.values()),
        "cancelled_count": Order.objects.filter(status=Order.Status.CANCELLED).count(),
    })


@role_required(STAFF, MANAGER)
def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.select_related("table").prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("menu_item"))
        ),
        pk=pk,
    )
    return render(request, "orders/detail.html", {"order": order})


@role_required(STAFF, MANAGER)
@require_POST
def item_serve(request, pk):
    try:
        item = services.advance_item(pk, OrderItem.Status.SERVED, request.user)
        messages.success(request, f"เสิร์ฟ {item.item_name} แล้ว")
    except OrderItem.DoesNotExist:
        raise Http404
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect(safe_next(request, "orders:list"))


@role_required(MANAGER)
@require_POST
def order_cancel(request, pk):
    try:
        order = services.cancel_order(pk, request.user)
        messages.success(request, f"ยกเลิกออเดอร์ #{order.pk} แล้ว")
    except Order.DoesNotExist:
        raise Http404
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect("orders:list")
