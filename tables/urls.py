from django.urls import path

from . import views

app_name = "tables"

urlpatterns = [
    path("", views.table_select, name="select"),
    path("manage/", views.table_manage, name="manage"),
    path("manage/new/", views.table_create, name="create"),
    path("manage/<int:pk>/edit/", views.table_edit, name="edit"),
    path("manage/<int:pk>/toggle/", views.table_toggle, name="toggle"),
]
