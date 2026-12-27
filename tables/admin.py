from django.contrib import admin

from .models import DiningTable


@admin.register(DiningTable)
class DiningTableAdmin(admin.ModelAdmin):
    list_display = ("table_number", "display_name", "status")
    list_filter = ("status",)
    search_fields = ("table_number", "display_name")
