from django import forms

INPUT_CLASS = "input"
CHECKBOX_CLASS = "h-4 w-4 rounded border-slate-300 text-primary"


class StyledFormMixin:
    """ใส่ class ของ Tailwind ให้ทุกฟิลด์ เพื่อให้หน้าฟอร์มหน้าตาเหมือนกันทั้งระบบ"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = CHECKBOX_CLASS
            elif isinstance(widget, forms.ClearableFileInput):
                widget.attrs["class"] = "text-sm"
            else:
                widget.attrs["class"] = INPUT_CLASS
