from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class OrderFlowUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "role", "is_active")
    list_filter = ("role", "is_active")
    filter_horizontal = UserAdmin.filter_horizontal + ("responsible_categories",)
    fieldsets = UserAdmin.fieldsets + (("OrderFlow", {"fields": ("display_name", "role", "responsible_categories")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("OrderFlow", {"fields": ("display_name", "role")}),)
