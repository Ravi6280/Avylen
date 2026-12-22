from django import forms
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.core import signing
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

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
@login_required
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
        "payments": Payment.objects.select_related("campaign").order_by("-received", "-pk")[:25],
        "peak_revenue": max(receipts.values(), default=1),
        "peak_views": max([1] + [row.impressions for row in rows]),
        "peak_clicks": max([1] + [row.clicks for row in rows]),
        "rows": rows, "live": live(), "total": sum(receipts.values()),
        "impressions": sum(row.impressions for row in rows),
        "clicks": sum(row.clicks for row in rows),
    })


class CampaignForm(forms.ModelForm):
    class Meta:
        model = Campaign
        fields = ("partner", "kind", "placement", "headline", "destination", "starts", "ends", "enabled")
        widgets = {name: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
                   for name in ("starts", "ends")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        item = self.instance
        if item.pk and (item.events.exists() or item.payments.exists()):
            for name in ("partner", "kind", "placement", "headline", "destination"):
                self.fields[name].disabled = True


@never_cache
@login_required
@permission_required(("ads.view_campaign", "ads.view_payment"), raise_exception=True)
@require_http_methods(["GET", "POST"])
def editor(request, pk=None):
    permission = "ads.change_campaign" if pk is not None else "ads.add_campaign"
    if not request.user.has_perm(permission):
        raise PermissionDenied
    item = get_object_or_404(Campaign, pk=pk) if pk is not None else None
    form = CampaignForm(request.POST if request.method == "POST" else None, instance=item)
    preview = None
    if form.is_valid():
        if request.POST.get("action") == "save":
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError:
                form.add_error(None, "This placement changed. Refresh and check enabled campaigns.")
            else:
                return redirect("campaign_dashboard")
        else:
            preview = form.instance
    elif not form.is_bound:
        preview = item
    return render(request, "ads/editor.html", {"form": form, "preview": preview, "editing": pk is not None})
