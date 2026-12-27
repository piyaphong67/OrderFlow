from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse

from .models import User

ROLE_HOME = {
    User.Role.STAFF: "tables:select",
    User.Role.KITCHEN: "kitchen:board",
    # Dashboard ของผู้จัดการจะมาใน Phase 4 ตอนนี้ไปหน้าจัดการโต๊ะ
    User.Role.MANAGER: "tables:manage",
}


def role_home_url(user):
    return reverse(ROLE_HOME.get(user.role, "accounts:login"))


@login_required
def home(request):
    return redirect(role_home_url(request.user))


class RoleLoginView(LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        return role_home_url(self.request.user)
