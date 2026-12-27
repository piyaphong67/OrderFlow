from django.core.management.base import BaseCommand

from tables.models import DiningTable


class Command(BaseCommand):
    help = "สร้างโต๊ะเริ่มต้น (ค่าเริ่มต้น 38 โต๊ะ หมายเลข 1-38) ไม่ใช่เพดานสูงสุด เพิ่มภายหลังได้จากหน้าผู้จัดการ"

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=38)
        parser.add_argument("--start", type=int, default=1)

    def handle(self, *args, **options):
        created = 0
        for n in range(options["start"], options["start"] + options["count"]):
            _, was_created = DiningTable.objects.get_or_create(table_number=str(n))
            created += was_created
        self.stdout.write(self.style.SUCCESS(f"สร้างโต๊ะใหม่ {created} โต๊ะ (ที่มีอยู่แล้วจะไม่ถูกแตะ)"))
