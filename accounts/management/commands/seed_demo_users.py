from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "สร้างผู้ใช้ตัวอย่าง 3 บทบาท สำหรับทดสอบตอนพัฒนาเท่านั้น (ต้องเปิด DJANGO_DEBUG=True)"

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="รหัสผ่านที่ใช้กับผู้ใช้ตัวอย่างทั้งหมด")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("คำสั่งนี้ใช้ได้เฉพาะโหมดพัฒนา (DJANGO_DEBUG=True)")
        demo = [
            ("staff1", "พนักงาน (ตัวอย่าง)", User.Role.STAFF),
            ("kitchen1", "ครัว (ตัวอย่าง)", User.Role.KITCHEN),
            ("manager1", "ผู้จัดการ (ตัวอย่าง)", User.Role.MANAGER),
        ]
        for username, display_name, role in demo:
            user, created = User.objects.get_or_create(
                username=username, defaults={"display_name": display_name, "role": role}
            )
            if created:
                user.set_password(options["password"])
                user.save()
            self.stdout.write(f"{'สร้าง' if created else 'มีอยู่แล้ว'}: {username} ({role})")
