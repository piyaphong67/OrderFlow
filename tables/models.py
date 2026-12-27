from django.core.exceptions import ValidationError
from django.db import models


class DiningTable(models.Model):
    """โต๊ะอาหารภายในร้าน (ไม่ใช่ระบบจองโต๊ะ) จำนวนโต๊ะไม่ถูกจำกัดและไม่ hard-code"""

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "ว่าง"
        OCCUPIED = "OCCUPIED", "กำลังใช้งาน"
        INACTIVE = "INACTIVE", "ปิดใช้งาน"

    table_number = models.CharField("หมายเลขโต๊ะ", max_length=20, unique=True)
    display_name = models.CharField("ชื่อแสดงผล", max_length=50, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.AVAILABLE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "โต๊ะอาหาร"
        verbose_name_plural = "โต๊ะอาหาร"

    def __str__(self):
        return self.label

    @property
    def label(self):
        return self.display_name or f"โต๊ะ {self.table_number}"

    def clean(self):
        super().clean()
        self.table_number = (self.table_number or "").strip()
        if not self.table_number:
            raise ValidationError({"table_number": "กรุณาระบุหมายเลขโต๊ะ"})
        duplicate = DiningTable.objects.filter(table_number__iexact=self.table_number)
        if self.pk:
            duplicate = duplicate.exclude(pk=self.pk)
        if duplicate.exists():
            raise ValidationError({"table_number": "หมายเลขโต๊ะนี้มีอยู่แล้ว"})

    def save(self, *args, **kwargs):
        self.table_number = (self.table_number or "").strip()
        super().save(*args, **kwargs)

    def deactivate(self):
        # Phase 2 จะทำให้ OCCUPIED สอดคล้องกับออเดอร์ที่เปิดอยู่จริง
        if self.status == self.Status.OCCUPIED:
            raise ValidationError("โต๊ะนี้ยังมีออเดอร์เปิดอยู่ จึงปิดใช้งานไม่ได้")
        self.status = self.Status.INACTIVE
        self.save(update_fields=["status", "updated_at"])

    def activate(self):
        if self.status == self.Status.INACTIVE:
            self.status = self.Status.AVAILABLE
            self.save(update_fields=["status", "updated_at"])
