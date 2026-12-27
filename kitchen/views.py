from collections import Counter

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import KITCHEN, MANAGER, role_required
from config.utils import safe_next
from orders import services
from menu.models import Category
from orders.models import Order, OrderItem

KITCHEN_STATUSES = (OrderItem.Status.PENDING, OrderItem.Status.PREPARING, OrderItem.Status.READY)


@role_required(KITCHEN, MANAGER)
def board(request):
    """Kitchen Display

    group=order (ค่าเริ่มต้น): การ์ดแยกตามโต๊ะ/ออเดอร์ (เหมือน mockup) แสดงทุกเมนูของออเดอร์ที่ยังเปิดอยู่
    group=category: รายการที่ยังต้องทำ (ยังไม่เสิร์ฟ) จัดกลุ่มตามหมวดหมู่อาหาร
    """
    status = request.GET.get("status", "")
    category = request.GET.get("category", "")
    group = request.GET.get("group", "order")
    if group not in ("category", "order"):
        group = "order"

    # ตัวเลขสรุปด้านบนนับเป็นระดับออเดอร์ (ไม่ขึ้นกับตัวกรอง)
    by_status = Counter(Order.objects.filter(status__in=Order.OPEN_STATUSES).values_list("status", flat=True))
    stats = {
        "total": sum(by_status.values()),
        "pending": by_status.get(Order.Status.PENDING, 0),
        "preparing": by_status.get(Order.Status.PREPARING, 0),
        "ready": by_status.get(Order.Status.READY, 0),
    }

    items = list(
        OrderItem.objects.filter(order__status__in=Order.OPEN_STATUSES)
        .select_related("order__table", "menu_item__category")
        .order_by("order__created_at", "pk")
    )
    if group == "category":
        items = [i for i in items if i.status in KITCHEN_STATUSES]

    names = {i.menu_item.category_id: i.menu_item.category.name for i in items}
    categories = sorted(({"id": cid, "name": name} for cid, name in names.items()), key=lambda c: c["name"])

    if status in KITCHEN_STATUSES:
        items = [i for i in items if i.status == status]
    else:
        status = ""
    if category.isdigit():
        items = [i for i in items if i.menu_item.category_id == int(category)]
    else:
        category = ""

    groups = {}
    if group == "category":
        for i in items:
            key = i.menu_item.category_id
            groups.setdefault(key, {"title": i.menu_item.category.name, "items": []})["items"].append(i)
        groups = sorted(groups.values(), key=lambda g: g["title"])
    else:
        for i in items:
            groups.setdefault(i.order_id, {
                "title": f"{i.order.table.label} · ออเดอร์ #{i.order_id}",
                "order": i.order, "items": [],
            })["items"].append(i)
        # ออเดอร์ที่เสิร์ฟครบแล้วไปอยู่ท้าย เพื่อให้งานที่ยังค้างอยู่ด้านบนเสมอ
        groups = sorted(groups.values(), key=lambda g: (g["order"].status == Order.Status.SERVED, g["order"].created_at))

    return render(request, "kitchen/board.html", {
        "groups": groups, "group": group, "status": status, "category": category,
        "categories": categories, "stats": stats, "total": stats["total"],
        "status_filters": [
            ("PENDING", "⏳ รอทำ"), ("PREPARING", "🔥 กำลังทำ"), ("READY", "✅ พร้อมเสิร์ฟ"),
        ],
    })


@role_required(KITCHEN, MANAGER)
def detail(request):
    """Order Detail ของครัว: แสดงอาหารที่ต้องทำ แยกตามหมวดหมู่ที่ตนรับผิดชอบ พร้อมจำนวนที่ต้องทำรวมต่อเมนู

    scope=mine: เฉพาะหมวดที่ตนรับผิดชอบ (ค่าเริ่มต้นถ้าเคยเลือกไว้) | scope=all: ทุกหมวดหมู่
    """
    my_ids = set(request.user.responsible_categories.values_list("pk", flat=True))
    scope = request.GET.get("scope", "")
    if scope not in ("mine", "all"):
        scope = "mine" if my_ids else "all"
    if scope == "mine" and not my_ids:
        scope = "all"
    category = request.GET.get("category", "")

    items = list(
        OrderItem.objects.filter(order__status__in=Order.OPEN_STATUSES, status__in=KITCHEN_STATUSES)
        .select_related("order__table", "menu_item__category")
        .order_by("order__created_at", "pk")
    )
    categories = list(Category.objects.order_by("name"))
    if scope == "mine":
        categories = [c for c in categories if c.pk in my_ids]
        items = [i for i in items if i.menu_item.category_id in my_ids]
    in_scope = {c.pk for c in categories}
    items = [i for i in items if i.menu_item.category_id in in_scope]

    by_category = {}
    for i in items:
        by_category.setdefault(i.menu_item.category_id, []).append(i)

    focus = int(category) if category.isdigit() and int(category) in in_scope else None
    if focus is None:
        category = ""

    sections = []
    for cat in categories:
        cat_items = by_category.get(cat.pk, [])
        if focus is not None and cat.pk != focus:
            continue
        if not cat_items and scope == "all":
            continue
        dishes = {}
        for i in cat_items:
            d = dishes.setdefault(i.menu_item_id, {"name": i.item_name, "to_cook": 0, "ready": 0, "tables": set()})
            if i.status == OrderItem.Status.READY:
                d["ready"] += i.quantity
            else:
                d["to_cook"] += i.quantity
            d["tables"].add(i.order.table_id)
        dish_list = sorted(
            ({**d, "tables": len(d["tables"])} for d in dishes.values()),
            key=lambda d: (-d["to_cook"], d["name"]),
        )
        counts = Counter(i.status for i in cat_items)
        sections.append({
            "category": cat, "items": cat_items, "dishes": dish_list,
            "counts": {
                "pending": counts.get(OrderItem.Status.PENDING, 0),
                "preparing": counts.get(OrderItem.Status.PREPARING, 0),
                "ready": counts.get(OrderItem.Status.READY, 0),
            },
        })

    return render(request, "kitchen/detail.html", {
        "sections": sections, "scope": scope, "category": category, "has_assignment": bool(my_ids),
        "chips": [(c, len(by_category.get(c.pk, []))) for c in categories],
        "settings_categories": [(c, c.pk in my_ids) for c in Category.objects.filter(is_active=True).order_by("name")],
    })


@role_required(KITCHEN, MANAGER)
@require_POST
def set_categories(request):
    """บันทึกหมวดหมู่ที่ผู้ใช้ (พนักงานครัว/ผู้จัดการ) รับผิดชอบ ว่าง = ดูทุกหมวด"""
    try:
        ids = {int(x) for x in request.POST.getlist("categories")}
    except ValueError:
        messages.error(request, "ข้อมูลหมวดหมู่ไม่ถูกต้อง")
        return redirect("kitchen:detail")
    valid = Category.objects.filter(pk__in=ids, is_active=True)
    if valid.count() != len(ids):
        messages.error(request, "มีหมวดหมู่ที่ไม่ถูกต้องหรือปิดใช้งานอยู่")
        return redirect("kitchen:detail")
    request.user.responsible_categories.set(valid)
    messages.success(request, "บันทึกหมวดหมู่ที่รับผิดชอบแล้ว" if ids else "ล้างหมวดหมู่ที่รับผิดชอบแล้ว (จะเห็นทุกหมวด)")
    return redirect("kitchen:detail")


@role_required(KITCHEN, MANAGER)
@require_POST
def item_advance(request, pk):
    try:
        item = services.advance_item(pk, request.POST.get("to", ""), request.user)
        messages.success(request, f"{item.item_name} → {item.get_status_display()}")
    except OrderItem.DoesNotExist:
        raise Http404
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect(safe_next(request, "kitchen:board"))
