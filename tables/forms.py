from django import forms

from config.forms import StyledFormMixin

from .models import DiningTable


class DiningTableForm(StyledFormMixin, forms.ModelForm):
    # ไม่ให้แก้ status ตรง ๆ: OCCUPIED มาจากออเดอร์ ส่วนเปิด/ปิดใช้งานใช้ปุ่มเฉพาะ
    class Meta:
        model = DiningTable
        fields = ["table_number", "display_name"]
        help_texts = {"table_number": "ต้องไม่ซ้ำกัน เช่น 1, 2, 39 หรือ A1"}
