from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, URLValidator
from django.db import models


class Campaign(models.Model):
    class Placement(models.TextChoices):
        HOME = "home_top_banner", "Home / top"
        DISCOVERY = "home_discovery_banner", "Home / discovery"
        DETAIL = "detail_overview_banner", "Title / overview"
        RELATED = "detail_recommendations_banner", "Title / recommendations"
        SEARCH = "search_top_banner", "Search / top"
        RESULTS = "search_results_footer", "Search / footer"

    class Kind(models.TextChoices):
        SPONSOR = "sponsor", "Sponsored"
        AFFILIATE = "affiliate", "Affiliate link"

    partner = models.CharField(max_length=80)
    headline = models.CharField(max_length=120)
    destination = models.URLField(max_length=1000, validators=[URLValidator(schemes=["https"])])
    placement = models.CharField(max_length=40, choices=Placement.choices)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    starts = models.DateField(help_text="Inclusive, India time")
    ends = models.DateField(help_text="Inclusive, India time")
    enabled = models.BooleanField(default=False, help_text="Only after manual licensing review.")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(ends__gte=models.F("starts")),
                                   name="ads_valid_window"),
            models.UniqueConstraint(fields=["placement"], condition=models.Q(enabled=True),
                                    name="ads_one_enabled_per_slot"),
        ]

    def clean(self):
        if self.starts and self.ends and self.ends < self.starts:
            raise ValidationError({"ends": "Choose a date on or after the start."})

    def __str__(self):
        return f"{self.partner} / {self.headline}"


class Payment(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="payments")
    received = models.DateField()
    amount_inr = models.DecimalField(max_digits=12, decimal_places=2,
                                     validators=[MinValueValidator(Decimal("0.01"))])
    reference = models.CharField(max_length=100, unique=True, help_text="Internal receipt ID only.")

    def __str__(self):
        return self.reference


class Interaction(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="events")
    display = models.UUIDField()
    kind = models.CharField(max_length=10, choices=[("impression", "Impression"), ("click", "Click")])
    occurred = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["display", "kind"], name="ads_once_per_display"),
        ]
