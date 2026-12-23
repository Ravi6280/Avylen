from django.conf import settings
from django.db import models
from django.urls import reverse


class HistoryEntry(models.Model):
    """A user-requested bookmark for a player launch, not playback telemetry."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.ForeignKey("movies.Title", on_delete=models.CASCADE)
    episode = models.ForeignKey("movies.Episode", null=True, blank=True, on_delete=models.CASCADE)
    opened_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-opened_at", "-pk"]
        indexes = [models.Index(fields=["user", "-opened_at"])]
        constraints = [
            models.UniqueConstraint(fields=["user", "title"], condition=models.Q(episode=None),
                                    name="history_one_movie"),
            models.UniqueConstraint(fields=["user", "episode"], condition=models.Q(episode__isnull=False),
                                    name="history_one_episode"),
        ]

    @property
    def watch_url(self):
        url = reverse("watch_title", args=[self.title.slug])
        if self.episode_id:
            url += f"?season={self.episode.season.season_number}&episode={self.episode.episode_number}"
        return url
