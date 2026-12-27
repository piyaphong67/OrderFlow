from django import forms

from config.forms import StyledFormMixin

from .models import Category, MenuItem


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "is_active"]


class MenuItemForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = MenuItem
        fields = ["category", "name", "description", "price", "image", "is_available"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # เลือกได้เฉพาะหมวดที่เปิดใช้งาน (หมวดเดิมของเมนูที่แก้ไขยังคงอยู่ในตัวเลือก)
        qs = Category.objects.filter(is_active=True)
        if self.instance.pk:
            qs = Category.objects.filter(is_active=True) | Category.objects.filter(pk=self.instance.category_id)
        self.fields["category"].queryset = qs.distinct()
