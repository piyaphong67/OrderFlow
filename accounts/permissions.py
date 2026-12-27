from functools import wraps

from django.contrib.auth.mixins import AccessMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import User

STAFF = User.Role.STAFF
KITCHEN = User.Role.KITCHEN
MANAGER = User.Role.MANAGER


def has_role(user, *roles):
    """ผู้จัดการ/ผู้ดูแลระบบ (MANAGER รวม superuser) เข้าถึงได้ทุกหน้าและทำได้ทุกขั้นตอน
    บทบาทอื่นเข้าได้เฉพาะหน้าที่ระบุไว้"""
    if not (user.is_authenticated and user.is_active):
        return False
    return user.role == MANAGER or user.role in roles


def role_required(*roles):
    """ตรวจสิทธิ์ฝั่ง Server: ยังไม่ล็อกอิน -> หน้า login, บทบาทไม่ตรง -> 403"""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not has_role(request.user, *roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


class RoleRequiredMixin(AccessMixin):
    allowed_roles = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not has_role(request.user, *self.allowed_roles):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
