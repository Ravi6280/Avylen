from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountTests(TestCase):
    def test_registration_page_loads(self):
        response = self.client.get(reverse("register"))
        self.assertEqual(response.status_code, 200)

    def test_user_can_register(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "email": "new@example.com",
                "password1": "StrongTestPassword123!",
                "password2": "StrongTestPassword123!",
            }
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newuser").exists())

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user(
            username="existing",
            email="same@example.com",
            password="TestPassword123!"
        )

        response = self.client.post(
            reverse("register"),
            {
                "username": "another",
                "email": "SAME@example.com",
                "password1": "StrongTestPassword123!",
                "password2": "StrongTestPassword123!",
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="another").exists())

    def test_login_page_loads(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_user_can_login(self):
        User.objects.create_user(
            username="loginuser",
            password="TestPassword123!"
        )

        response = self.client.post(
            reverse("login"),
            {
                "username": "loginuser",
                "password": "TestPassword123!",
            }
        )

        self.assertEqual(response.status_code, 302)

    def test_profile_requires_login(self):
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 302)

    def test_authenticated_user_can_open_profile(self):
        User.objects.create_user(
            username="profileuser",
            password="TestPassword123!"
        )
        self.client.login(
            username="profileuser",
            password="TestPassword123!"
        )

        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 200)

    def test_authenticated_user_cannot_open_registration(self):
        User.objects.create_user(
            username="alreadyregistered",
            password="TestPassword123!"
        )
        self.client.login(
            username="alreadyregistered",
            password="TestPassword123!"
        )

        response = self.client.get(reverse("register"))
        self.assertRedirects(response, reverse("home"))
