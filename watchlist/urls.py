
from django.urls import path
from . import views

urlpatterns = [
    path("history/", views.history, name="history"),
    path("history/<int:pk>/forget/", views.forget, name="forget_history"),
    path("remove/<int:pk>/", views.remove, name="remove_saved"),
    path("", views.my_watchlist, name="my_watchlist"),
    path(
        "toggle/<int:title_id>/",
        views.toggle_watchlist,
        name="toggle_watchlist"
    ),
]
