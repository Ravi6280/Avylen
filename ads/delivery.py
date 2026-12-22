from zoneinfo import ZoneInfo

from django.conf import settings
from django.core import signing
from django.utils import timezone

from insights.tracking import BOT
from .models import Campaign

SALT = "ads.display"


def live():
    return settings.COMMERCIAL_MODE and settings.ADS_ENABLED and not settings.ADS_TEST_MODE


def active():
    today = timezone.localdate(timezone=ZoneInfo("Asia/Kolkata"))
    return Campaign.objects.filter(enabled=True, starts__lte=today, ends__gte=today,
                                   destination__startswith="https://")


def measurable(request):
    agent = request.headers.get("User-Agent", "")
    return (settings.INSIGHTS_ENABLED and agent and not BOT.search(agent)
            and not request.user.is_staff and not request.user.has_perm("insights.view_event")
            and request.COOKIES.get("avylen_optout") != "1"
            and request.headers.get("DNT") != "1" and request.headers.get("Sec-GPC") != "1"
            and "prefetch" not in request.headers.get("Sec-Purpose", "")
            and request.headers.get("Purpose") != "prefetch")


def fingerprint(campaign):
    return signing.Signer(salt=SALT).signature(
        str((campaign.pk, campaign.placement, campaign.kind, campaign.destination, campaign.headline))
    )
