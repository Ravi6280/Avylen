from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.core import signing
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .delivery import SALT, active, fingerprint, live, measurable
from .models import Campaign, Interaction, Payment


@require_POST
def track(request):
    if not live() or not measurable(request):
        return HttpResponse(status=204)
    kind = request.POST.get("kind")
    if kind not in ("impression", "click"):
        return HttpResponseBadRequest()
    try:
        pk, display, signature = signing.loads(request.POST.get("token", ""), salt=SALT, max_age=3600)
    except signing.BadSignature:
        return HttpResponseBadRequest()
    item = active().filter(pk=pk).first()
    if item and signature == fingerprint(item):
        Interaction.objects.get_or_create(display=display, kind=kind, campaign=item)
    return HttpResponse(status=204)


@never_cache
@staff_member_required
@permission_required(("ads.view_campaign", "ads.view_payment"), raise_exception=True)
@require_GET
def dashboard(request):
    rows = list(Campaign.objects.annotate(
        impressions=Count("events", filter=Q(events__kind="impression")),
        clicks=Count("events", filter=Q(events__kind="click")),
    ).order_by("placement", "partner"))
    receipts = dict(Payment.objects.values_list("campaign_id").annotate(total=Sum("amount_inr")))
    running = set(active().values_list("pk", flat=True)) if live() else set()
    for row in rows:
        row.revenue = receipts.get(row.pk, 0)
        row.running = row.pk in running
    return render(request, "ads/dashboard.html", {
        "rows": rows, "live": live(), "total": sum(receipts.values()),
        "impressions": sum(row.impressions for row in rows),
        "clicks": sum(row.clicks for row in rows),
    })
