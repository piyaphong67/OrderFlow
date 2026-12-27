from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.db.models.functions import Length
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import MANAGER, STAFF, role_required

from .forms import DiningTableForm
from .models import DiningTable


def ordered(qs):
    # เรียงเลขโต๊ะแบบตัวเลข (2 ก่อน 10) โดยไม่ต้องกำหนดจำนวนโต๊ะ
    return qs.order_by(Length("table_number"), "table_number")


@role_required(STAFF, MANAGER)
def table_select(request):
    tables = ordered(DiningTable.objects.exclude(status=DiningTable.Status.INACTIVE))
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        tables = tables.filter(Q(table_number__icontains=q) | Q(display_name__icontains=q))
    if status in (DiningTable.Status.AVAILABLE, DiningTable.Status.OCCUPIED):
        tables = tables.filter(status=status)

    all_active = DiningTable.objects.exclude(status=DiningTable.Status.INACTIVE)
    context = {
        "tables": tables,
        "q": q,
        "status": status,
        "count_available": all_active.filter(status=DiningTable.Status.AVAILABLE).count(),
        "count_occupied": all_active.filter(status=DiningTable.Status.OCCUPIED).count(),
    }
    return render(request, "tables/select.html", context)


@role_required(MANAGER)
def table_manage(request):
    return render(request, "tables/manage.html", {"tables": ordered(DiningTable.objects.all())})


@role_required(MANAGER)
def table_create(request):
    form = DiningTableForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "เพิ่มโต๊ะเรียบร้อย")
        return redirect("tables:manage")
    return render(request, "form_page.html", {
        "title": "เพิ่มโต๊ะ", "form": form, "back_url": "tables:manage",
    })


@role_required(MANAGER)
def table_edit(request, pk):
    table = get_object_or_404(DiningTable, pk=pk)
    form = DiningTableForm(request.POST or None, instance=table)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "บันทึกการแก้ไขโต๊ะเรียบร้อย")
        return redirect("tables:manage")
    return render(request, "form_page.html", {
        "title": f"แก้ไข {table.label}", "form": form, "back_url": "tables:manage",
    })


@role_required(MANAGER)
@require_POST
def table_toggle(request, pk):
    table = get_object_or_404(DiningTable, pk=pk)
    if table.status == DiningTable.Status.INACTIVE:
        table.activate()
        messages.success(request, f"เปิดใช้งาน {table.label} แล้ว")
    else:
        try:
            table.deactivate()
            messages.success(request, f"ปิดใช้งาน {table.label} แล้ว")
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
    return redirect("tables:manage")
