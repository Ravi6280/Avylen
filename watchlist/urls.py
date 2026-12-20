
from django.urls import path
from . import views

urlpatterns = [
    path("", views.my_watchlist, name="my_watchlist"),
    path(
        "toggle/<int:title_id>/",
        views.toggle_watchlist,
        name="toggle_watchlist"
    ),
]
