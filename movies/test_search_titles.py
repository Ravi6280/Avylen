from datetime import date

from django.test import TestCase
from django.urls import reverse

from movies.models import Genre, Title


class SearchTitleTests(TestCase):
    def test_published_index_and_genre(self):
        movie = Title.objects.create(title="Dune", slug="dune", content_type="movie",
                                     release_date=date(2021, 1, 1), is_published=True)
        movie.genres.add(Genre.objects.create(name="Adventure", slug="adventure"))
        Title.objects.create(title="Dune Series", slug="series", content_type="series",
                             is_published=True)
        Title.objects.create(title="Draft", slug="draft", content_type="movie", is_published=False)
        url = reverse("search_titles")
        with self.assertNumQueries(1):
            rows = self.client.get(url).json()["titles"]
        self.assertEqual({row["name"] for row in rows}, {"Dune", "Dune Series"})
        self.assertEqual(self.client.get(url, {"genre": "adventure"}).json()["titles"], [
            {"name": "Dune", "type": "movie", "year": 2021, "url": "/title/dune/"}
        ])
        self.assertEqual(self.client.get(url, {"genre": "unknown"}).json()["titles"], [])

    def test_full_search_still_available(self):
        response = self.client.get(reverse("search_movies"), {"q": "Dune"})
        self.assertContains(response, "suggestions.js")
        self.assertContains(response, 'name="q"')
