from xml.etree import ElementTree as ET

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.views.decorators.http import require_safe

from .guides import GUIDES
from .models import Title


def absolute(request, path):
    if settings.IS_PRODUCTION and settings.RENDER_HOST:
        return f"https://{settings.RENDER_HOST}{path}"
    return request.build_absolute_uri(path)


def metadata(request, title, description, path, image=None):
    return {
        "title": title,
        "description": description,
        "url": absolute(request, path),
        "image": request.build_absolute_uri(image) if image else None,
    }


def index_policy(get_response):
    def middleware(request):
        response = get_response(request)
        name = getattr(request.resolver_match, "url_name", None)
        if name not in {"home", "movie_detail", "guide", "sitemap", "robots"}:
            response.headers["X-Robots-Tag"] = "noindex"
        return response
    return middleware


@require_safe
def robots(request):
    url = absolute(request, reverse("sitemap"))
    return HttpResponse(f"User-agent: *\nAllow: /\nSitemap: {url}\n", content_type="text/plain")


@require_safe
def sitemap(request):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    def add(path):
        ET.SubElement(ET.SubElement(root, "url"), "loc").text = absolute(request, path)

    add(reverse("home"))
    slugs = set(Title.objects.filter(is_published=True).values_list("slug", flat=True))
    for slug in sorted(slugs):
        add(reverse("movie_detail", args=[slug]))
    for key, guide in GUIDES.items():
        if slugs.intersection(guide["picks"]):
            add(reverse("guide", args=[key]))
    return HttpResponse(ET.tostring(root, encoding="utf-8", xml_declaration=True),
                        content_type="application/xml")
