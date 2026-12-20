from django import template
from django.conf import settings
from django.template.loader import render_to_string

register = template.Library()


@register.simple_tag(takes_context=True)
def ad_slot(context, slot_name):
    """Render a development placeholder for a named advertising placement."""

    if not getattr(settings, "ADS_TEST_MODE", False):
        if not getattr(settings, "ADS_ENABLED", False):
            return ""

    request = context.get("request")

    return render_to_string(
        "ads/slot.html",
        {
            "slot_name": slot_name,
            "show_placeholder": getattr(settings, "ADS_TEST_MODE", False),
            "request": request,
        },
        request=request,
    )
