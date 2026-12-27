from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import MANAGER, role_required

from .forms import CategoryForm, MenuItemForm
from .models import Category, MenuItem


@role_required(MANAGER)
def item_list(request):
    items = MenuItem.objects.select_related("category")
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if q:
        items = items.filter(Q(name__icontains=q) | Q(description__icontains=q))
    if category.isdigit():
        items = items.filter(category_id=int(category))
    return render(request, "menu/item_list.html", {
        "items": items, "categories": Category.objects.all(), "q": q, "category": category,
    })


@role_required(MANAGER)
def item_create(request):
    form = MenuItemForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "เพิ่มเมนูเรียบร้อย")
        return redirect("menu:item_list")
    return render(request, "form_page.html", {"title": "เพิ่มเมนู", "form": form, "back_url": "menu:item_list"})


@role_required(MANAGER)
def item_edit(request, pk):
    item = get_object_or_404(MenuItem, pk=pk)
    form = MenuItemForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "บันทึกการแก้ไขเมนูเรียบร้อย")
        return redirect("menu:item_list")
    return render(request, "form_page.html", {
        "title": f"แก้ไขเมนู: {item.name}", "form": form, "back_url": "menu:item_list",
    })


@role_required(MANAGER)
@require_POST
def item_toggle(request, pk):
    item = get_object_or_404(MenuItem, pk=pk)
    item.is_available = not item.is_available
    item.save(update_fields=["is_available", "updated_at"])
    messages.success(request, f"{'เปิดขาย' if item.is_available else 'ซ่อน'}เมนู {item.name} แล้ว")
    return redirect("menu:item_list")


@role_required(MANAGER)
def category_list(request):
    return render(request, "menu/category_list.html", {"categories": Category.objects.all()})


@role_required(MANAGER)
def category_create(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "เพิ่มหมวดหมู่เรียบร้อย")
        return redirect("menu:category_list")
    return render(request, "form_page.html", {"title": "เพิ่มหมวดหมู่", "form": form, "back_url": "menu:category_list"})


@role_required(MANAGER)
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "บันทึกการแก้ไขหมวดหมู่เรียบร้อย")
        return redirect("menu:category_list")
    return render(request, "form_page.html", {
        "title": f"แก้ไขหมวดหมู่: {category.name}", "form": form, "back_url": "menu:category_list",
    })


@role_required(MANAGER)
@require_POST
def category_toggle(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.is_active = not category.is_active
    category.save(update_fields=["is_active"])
    messages.success(request, f"{'เปิดใช้งาน' if category.is_active else 'ปิดใช้งาน'}หมวดหมู่ {category.name} แล้ว")
    return redirect("menu:category_list")
