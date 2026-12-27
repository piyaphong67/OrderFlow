from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class Category(models.Model):
    name = models.CharField("ชื่อหมวดหมู่", max_length=100, unique=True)
    description = models.CharField("คำอธิบาย", max_length=255, blank=True)
    is_active = models.BooleanField("เปิดใช้งาน", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "หมวดหมู่"
        verbose_name_plural = "หมวดหมู่"

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items", verbose_name="หมวดหมู่")
    name = models.CharField("ชื่อเมนู", max_length=150)
    description = models.TextField("รายละเอียด", blank=True)
    # ใช้ Decimal เสมอสำหรับเงิน ห้ามใช้ Float
    price = models.DecimalField("ราคา (บาท)", max_digits=8, decimal_places=2,
                                validators=[MinValueValidator(Decimal("0"))])
    image = models.ImageField("รูปภาพ", upload_to="menu/", blank=True, null=True)
    is_available = models.BooleanField("เปิดขาย", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__name", "name"]
        verbose_name = "เมนูอาหาร"
        verbose_name_plural = "เมนูอาหาร"
        constraints = [
            models.UniqueConstraint(fields=["category", "name"], name="unique_menu_name_per_category"),
        ]

    def __str__(self):
        return self.name
