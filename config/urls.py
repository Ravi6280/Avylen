from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.urls import path, include
from django.views.generic import TemplateView

from insights.views import dashboard, preferences


def health(request):
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [
    path("analytics/", dashboard, name="analytics"),
    path("analytics/preferences/", preferences, name="analytics_preferences"),
    path("health/", health, name="health"),
    path("admin/", admin.site.urls),
    path("", include("movies.urls")),
    path("accounts/", include("accounts.urls")),
    path("watchlist/", include("watchlist.urls")),
]

for page, heading in (
    ("privacy", "Privacy policy"),
    ("terms", "Terms of use"),
    ("copyright", "Copyright notices"),
    ("contact", "Contact AVYLEN"),
):
    urlpatterns.append(path(
        f"{page}/",
        TemplateView.as_view(
            template_name=f"{page}.html",
            extra_context={"heading": heading, "email": lambda: settings.PUBLIC_CONTACT_EMAIL},
        ),
        name=page,
    ))


if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
