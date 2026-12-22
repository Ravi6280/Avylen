from django.template.loader import get_template
from django.test import SimpleTestCase, override_settings
from django.urls import reverse


@override_settings(PUBLIC_CONTACT_EMAIL="support@example.org")
class InformationTests(SimpleTestCase):
    def test_public_navigation(self):
        pages = ["privacy", "terms", "copyright", "contact"]
        for page in pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(page))
                self.assertContains(response, "<h1>")
                for target in pages:
                    self.assertContains(response, f'href="{reverse(target)}"')
                self.assertNotIn("avylen_visit", response.cookies)

    def test_contact_and_notice(self):
        for page in ["contact", "copyright"]:
            self.assertContains(self.client.get(reverse(page)), "mailto:support@example.org")

    def test_preferences(self):
        page = self.client.get(reverse("privacy"))
        self.assertContains(page, reverse("analytics_preferences"))
        self.assertContains(page, "csrfmiddlewaretoken")
        self.assertContains(page, 'value="off"')
        endpoint = reverse("analytics_preferences")
        off = self.client.post(endpoint, {"tracking": "off"})
        self.assertRedirects(off, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(off.cookies["avylen_optout"].value, "1")
        self.assertEqual(off.cookies["avylen_visit"]["max-age"], 0)
        self.assertContains(self.client.get(reverse("privacy")), 'value="on"')

    def test_navigation_in_existing_templates(self):
        for name in ("home", "accounts/profile", "accounts/login", "accounts/register",
                     "movies/detail", "movies/search", "movies/watch", "movies/guide",
                     "watchlist/index"):
            template = get_template(name + ".html")
            self.assertIn('include "info_links.html"', template.template.source)

    def test_allow_analytics(self):
        self.client.cookies["avylen_optout"] = "1"
        response = self.client.post(reverse("analytics_preferences"), {"tracking": "on"})
        self.assertEqual(response.cookies["avylen_optout"]["max-age"], 0)
