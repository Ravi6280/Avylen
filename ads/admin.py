from django.contrib import admin

from .models import Campaign, Payment


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("partner", "headline", "kind", "placement", "starts", "ends", "enabled")
    list_filter = ("enabled", "placement", "kind")
    search_fields = ("partner", "headline")
    change_list_template = "ads/campaign_list.html"

    def get_readonly_fields(self, request, obj=None):
        if obj and (obj.events.exists() or obj.payments.exists()):
            return ("partner", "headline", "destination", "placement", "kind")
        return ()


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("reference", "campaign", "received", "amount_inr")
    search_fields = ("reference", "campaign__partner")
    date_hierarchy = "received"
