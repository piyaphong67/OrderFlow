from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """ผู้ใช้ระบบ OrderFlow: ใช้ระบบ auth ของ Django (รหัสผ่านถูก hash เสมอ) เพิ่มบทบาทและชื่อแสดงผล"""

    class Role(models.TextChoices):
        STAFF = "STAFF", "พนักงาน"
        KITCHEN = "KITCHEN", "พนักงานครัว"
        MANAGER = "MANAGER", "ผู้จัดการ/ผู้ดูแลระบบ"

    display_name = models.CharField("ชื่อที่แสดง", max_length=100, blank=True)
    role = models.CharField("บทบาท", max_length=10, choices=Role.choices, default=Role.STAFF)
    # หมวดหมู่อาหารที่พนักงานครัวคนนี้รับผิดชอบ (ว่าง = ดูได้ทุกหมวด) ใช้กับหน้า Order Detail ของครัว
    responsible_categories = models.ManyToManyField(
        "menu.Category", blank=True, related_name="kitchen_staff", verbose_name="หมวดหมู่ที่รับผิดชอบ"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # superuser ที่สร้างด้วย createsuperuser ต้องเป็นผู้จัดการเสมอ
        if self.is_superuser:
            self.role = self.Role.MANAGER
        super().save(*args, **kwargs)

    @property
    def name(self):
        return self.display_name or self.username

    @property
    def is_manager(self):
        return self.role == self.Role.MANAGER

    def __str__(self):
        return self.name
