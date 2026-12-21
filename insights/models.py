from django.db import models
from django.utils import timezone


class Event(models.Model):
    occurred = models.DateTimeField(default=timezone.now, db_index=True)
    visitor = models.UUIDField()
    device = models.CharField(max_length=12)
    page = models.CharField(max_length=24)
    title_id = models.PositiveBigIntegerField(null=True)
    season = models.PositiveIntegerField(null=True)
    episode = models.PositiveIntegerField(null=True)
    provider = models.CharField(max_length=12, blank=True)
    searched = models.BooleanField(default=False)
    empty = models.BooleanField(default=False)
    genre = models.CharField(max_length=50, blank=True)

    class Meta:
        default_permissions = ("view",)
