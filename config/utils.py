from django.utils.http import url_has_allowed_host_and_scheme


def safe_next(request, default):
    """คืนค่า URL ปลายทางจากพารามิเตอร์ next เฉพาะกรณีเป็นเว็บเดียวกัน ไม่งั้นใช้ค่า default (ชื่อ URL)"""
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(
        nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return nxt
    return default
