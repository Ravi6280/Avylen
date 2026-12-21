import json
import re
from datetime import date
from xml.etree import ElementTree

from django.test import TestCase, override_settings
from movies.models import Title


@override_settings(IS_PRODUCTION=True, RENDER_HOST="catalogue.example")
class DiscoveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.film = Title.objects.create(title='Arrival & "Time" </script>', slug="arrival",
                                        release_date=date(2016, 11, 11), content_type="movie",
                                        is_published=True)
        Title.objects.create(title="Dune", slug="dune", content_type="movie", is_published=False)
        Title.objects.create(title="Series", slug="sample-series", content_type="series",
                             is_published=True)

    def test_sitemap(self):
        self.assertContains(self.client.get("/robots.txt"), "Sitemap: https://catalogue.example/sitemap.xml")
        xml = self.client.get("/sitemap.xml")
        paths = [node.text for node in ElementTree.fromstring(xml.content).findall(".//{*}loc")]
        self.assertCountEqual(paths, ["https://catalogue.example" + path for path in (
            "/", "/title/arrival/", "/title/sample-series/", "/guides/science-fiction/")])

    def test_json_and_canonical(self):
        for slug, kind in (("arrival", "Movie"), ("sample-series", "TVSeries")):
            response = self.client.get(f"/title/{slug}/?utm_source=demo")
            self.assertContains(response, f'rel="canonical" href="https://catalogue.example/title/{slug}/"')
            data = re.search(r'application/ld\+json">(.*?)</script>', response.content.decode(), re.S)
            obj = json.loads(data[1])
            self.assertEqual(obj["@type"], kind)
            if slug == "arrival":
                self.assertEqual(obj["name"], self.film.title)
                self.assertEqual(obj["datePublished"], "2016-11-11")

    def test_guides(self):
        self.assertContains(self.client.get("/"), "/guides/science-fiction/")
        page = self.client.get("/guides/science-fiction/")
        self.assertContains(page, "/title/arrival/")
        self.assertNotContains(page, "/title/dune/")
        self.assertEqual(self.client.get("/guides/mysteries/").status_code, 404)
        self.assertEqual(self.client.get("/guides/invalid/").status_code, 404)

    def test_indexing(self):
        for url in ("/search/?q=abc", "/analytics/", "/watch/arrival/?trial=vidcore",
                    "/accounts/login/", "/search/titles/", "/health/"):
            self.assertEqual(self.client.get(url).headers.get("X-Robots-Tag"), "noindex")
        self.assertNotIn("X-Robots-Tag", self.client.get("/").headers)
