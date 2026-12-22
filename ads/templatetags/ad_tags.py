from uuid import uuid4

from django import template
from django.conf import settings
from django.core import signing
from django.template.loader import render_to_string

from ads.delivery import SALT, active, fingerprint, live, measurable
from ads.models import Campaign

register = template.Library()


@register.simple_tag(takes_context=True)
def ad_slot(context, slot_name):
    request = context.get("request")
    if settings.ADS_TEST_MODE and not settings.IS_PRODUCTION:
        return render_to_string("ads/slot.html", {"slot_name": slot_name, "show_placeholder": True})
    if not live() or not request or slot_name not in Campaign.Placement.values:
        return ""
    if not hasattr(request, "_campaigns"):
        request._campaigns = {item.placement: item for item in active()}
    item = request._campaigns.get(slot_name)
    if not item:
        return ""
    token = ""
    if measurable(request):
        token = signing.dumps([item.pk, uuid4().hex, fingerprint(item)], salt=SALT)
    return render_to_string("ads/banner.html", {"item": item, "token": token}, request=request)
