import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Campaign, Interaction, Payment


@override_settings(ADS_ENABLED=True, ADS_TEST_MODE=False, COMMERCIAL_MODE=True,
                   INSIGHTS_ENABLED=True, IS_PRODUCTION=False,
                   STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class CampaignTests(TestCase):
    def setUp(self):
        self.today = timezone.now().date()
        self.item = Campaign.objects.create(
            partner="Example", headline="Explore <offers>", kind="affiliate",
            placement=Campaign.Placement.HOME, destination="https://example.org/offer",
            starts=self.today - timedelta(days=1), ends=self.today + timedelta(days=1),
            enabled=True)
        self.client = Client(HTTP_USER_AGENT="Mozilla/5.0")

    def token(self):
        page = self.client.get("/")
        self.assertContains(page, "AVYLEN may earn a commission")
        self.assertContains(page, "Explore &lt;offers&gt;")
        return re.search(r'name="token" value="([^"]+)"', page.content.decode())[1]

    def event(self, token, kind="click", **kwargs):
        return self.client.post("/campaigns/event/", {"token": token, "kind": kind}, **kwargs)

    def test_switches(self):
        token = self.token()
        for flags in ({"COMMERCIAL_MODE": False}, {"ADS_ENABLED": False}, {"ADS_TEST_MODE": True}):
            with self.settings(**flags):
                self.assertNotContains(self.client.get("/"), self.item.destination)
                self.event(token)
        self.assertFalse(Interaction.objects.exists())

    def test_disabled_and_outside_dates(self):
        token = self.token()
        for changes in (dict(enabled=False), dict(enabled=True, ends=self.today - timedelta(days=1)),
                        dict(starts=self.today + timedelta(days=2), ends=self.today + timedelta(days=3))):
            Campaign.objects.update(**changes)
            self.assertNotContains(self.client.get("/"), self.item.destination)
            self.event(token)
        self.assertFalse(Interaction.objects.exists())

    def test_one_event_per_display_and_kind(self):
        token = self.token()
        for kind in ("click", "click", "impression", "impression"):
            self.assertEqual(self.event(token, kind).status_code, 204)
        self.assertEqual(Interaction.objects.count(), 2)

    def test_reject_modified_or_expired_token(self):
        token = self.token()
        self.assertEqual(self.event(token + "x").status_code, 400)
        self.assertEqual(self.event(token, "unknown").status_code, 400)
        with patch("django.core.signing.time.time", return_value=4102444800):
            self.assertEqual(self.event(token).status_code, 400)
        self.assertEqual(self.client.get("/campaigns/event/").status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/campaigns/event/").status_code, 403)
        self.assertFalse(Interaction.objects.exists())

    def test_opt_out(self):
        token = self.token()
        for headers in ({"HTTP_DNT": "1"}, {"HTTP_SEC_GPC": "1"}, {"HTTP_USER_AGENT": "Googlebot"}):
            self.event(token, **headers)
        with self.settings(INSIGHTS_ENABLED=False):
            self.event(token)
        self.client.cookies["avylen_optout"] = "1"
        self.assertNotContains(self.client.get("/"), "ads/measure.js")
        self.event(token)
        self.assertFalse(Interaction.objects.exists())

    def test_sponsor(self):
        Campaign.objects.update(kind="sponsor")
        self.assertContains(self.client.get("/"), 'aria-label="Sponsored"')

    def test_validation(self):
        self.item.destination = "http://example.org"
        self.item.ends = self.today - timedelta(days=5)
        with self.assertRaises(ValidationError) as caught:
            self.item.full_clean()
        self.assertIn("destination", caught.exception.message_dict)
        self.assertIn("ends", caught.exception.message_dict)
        self.item.refresh_from_db()
        self.item.pk = None
        with self.assertRaises(ValidationError):
            self.item.full_clean()

    def test_staff_permissions(self):
        self.assertEqual(self.client.get("/campaigns/").status_code, 302)
        user = get_user_model().objects.create(username="staff", is_staff=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get("/campaigns/").status_code, 403)

    def test_report_and_management(self):
        token = self.token()
        self.event(token)
        self.event(token, "impression")
        for i in (10, 20):
            Payment.objects.create(campaign=self.item, received=self.today, amount_inr=i, reference=str(i))
        self.client.force_login(get_user_model().objects.create(
            username="owner", is_staff=True, is_superuser=True))
        response = self.client.get("/campaigns/")
        self.assertContains(response, "30.00")
        self.assertEqual(response.context["total"], 30)
        self.assertEqual(response.context["impressions"], 1)
        self.assertEqual(response.context["clicks"], 1)
        self.assertContains(self.client.get("/admin/ads/campaign/"), "Performance report")
        self.assertEqual(self.client.get("/admin/ads/payment/add/").status_code, 200)
        self.assertNotContains(self.client.get("/"), "ads/measure.js")

    def manager(self, *rights):
        user = get_user_model().objects.create(username="campaign_manager")
        user.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="ads", codename__in=rights))
        self.client.force_login(user)
        return user

    def payload(self, action):
        return dict(partner="Studio", headline="Try it", destination="https://example.org/test",
                    placement=Campaign.Placement.DETAIL, kind="affiliate",
                    starts=self.item.starts, ends=self.item.ends, action=action)

    def test_private_preview_no_side_effects(self):
        self.manager("view_campaign", "view_payment", "add_campaign")
        response = self.client.post("/campaigns/new/", self.payload("preview"))
        self.assertContains(response, "Private preview")
        self.assertNotContains(response, "ads/measure.js")
        self.assertNotContains(response, 'href="https://example.org/test"')
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(Campaign.objects.count(), 1)
        self.assertFalse(Interaction.objects.exists())

    @override_settings(ADS_ENABLED=False, COMMERCIAL_MODE=False)
    def test_nonstaff_manager(self):
        self.manager("view_campaign", "view_payment", "add_campaign", "change_campaign")
        self.assertContains(self.client.get("/accounts/profile/"), 'href="/campaigns/"')
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        report = self.client.get("/campaigns/")
        self.assertContains(report, "Delivery off")
        self.assertContains(report, "<meter")
        self.assertNotContains(report, "/admin/")
        self.assertRedirects(self.client.post("/campaigns/new/", self.payload("save")), "/campaigns/")
        item = Campaign.objects.get(partner="Studio")
        self.assertFalse(item.enabled)
        path = f"/campaigns/{item.pk}/"
        data = self.payload("save")
        data.update(headline="Updated", enabled="on")
        self.assertRedirects(self.client.post(path, data), "/campaigns/")
        item.refresh_from_db()
        self.assertEqual(item.headline, "Updated")
        self.assertNotContains(self.client.get("/"), self.item.destination)

    def test_no_implicit_access(self):
        self.manager()
        self.assertNotContains(self.client.get("/accounts/profile/"), 'href="/campaigns/"')
        for path in ("/campaigns/", "/campaigns/new/", f"/campaigns/{self.item.pk}/"):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post("/campaigns/new/", self.payload("save")).status_code, 403)

    def test_view_only(self):
        self.manager("view_campaign", "view_payment")
        self.assertEqual(self.client.get("/campaigns/").status_code, 200)
        for path in ("/campaigns/new/", f"/campaigns/{self.item.pk}/"):
            self.assertEqual(self.client.post(path, self.payload("save")).status_code, 403)

    def test_historical_details_protected(self):
        self.manager("view_campaign", "view_payment", "change_campaign")
        Payment.objects.create(campaign=self.item, received=self.today, amount_inr=5, reference="sample")
        self.assertContains(self.client.get("/campaigns/"), "sample")
        self.assertRedirects(self.client.post(f"/campaigns/{self.item.pk}/", self.payload("save")),
                             "/campaigns/")
        self.item.refresh_from_db()
        self.assertEqual(self.item.partner, "Example")
        self.assertFalse(self.item.enabled)
