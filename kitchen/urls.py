from django.urls import path

from . import views

app_name = "kitchen"

urlpatterns = [
    path("", views.board, name="board"),
    path("detail/", views.detail, name="detail"),
    path("detail/categories/", views.set_categories, name="set_categories"),
    path("items/<int:pk>/advance/", views.item_advance, name="item_advance"),
]
