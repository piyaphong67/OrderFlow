from decimal import Decimal

from django.core.management.base import BaseCommand

from menu.models import Category, MenuItem

NOTE = "ข้อมูลตัวอย่างจาก mockup สำหรับทดสอบระบบ ไม่ใช่เมนูจริงของร้าน"

# หมวดหมู่และเมนูด้านล่างมาจากไฟล์ mockup (Phase1 UX) เพื่อทดสอบเท่านั้น
DEMO = {
    "ต้ม": [("ต้มยำกุ้ง", "150.00")],
    "ผัด": [("ผัดไทยกุ้งสด", "90.00"), ("กะเพราหมูสับไข่ดาว", "70.00")],
    "แกง": [("ข้าวซอยไก่", "95.00"), ("แกงเขียวหวานเนื้อ", "120.00")],
    "ทอด": [("หมูปิ้งนมสด (ไม้)", "15.00"), ("ไก่ทอดหาดใหญ่", "85.00")],
    "ยำ": [("ส้มตำไทย", "60.00"), ("ยำวุ้นเส้นทะเล", "120.00")],
    "ข้าว": [("ข้าวสวย", "15.00")],
    "เครื่องดื่ม": [("ชาไทยเย็น", "40.00"), ("น้ำเปล่า", "10.00")],
    "ของหวาน": [("ข้าวเหนียวมะม่วง", "80.00"), ("ลอดช่องสิงคโปร์", "45.00")],
}


class Command(BaseCommand):
    help = "สร้างหมวดหมู่และเมนูตัวอย่างจาก mockup (ระบุว่าเป็นข้อมูลตัวอย่าง) ผู้จัดการแก้เป็นเมนูจริงได้ภายหลัง"

    def handle(self, *args, **options):
        for cat_name, items in DEMO.items():
            category, _ = Category.objects.get_or_create(name=cat_name, defaults={"description": NOTE})
            for name, price in items:
                MenuItem.objects.get_or_create(
                    category=category, name=name,
                    defaults={"price": Decimal(price), "description": NOTE},
                )
        self.stdout.write(self.style.SUCCESS("สร้างข้อมูลเมนูตัวอย่างเรียบร้อย"))
