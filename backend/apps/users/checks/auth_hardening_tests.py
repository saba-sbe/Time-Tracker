from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users.models import User


class AuthHardeningChecks(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            mobile="09150000001",
            password="StrongPass123",
            email="private@example.com",
            description="Private bio",
        )

    def test_register_rejects_numeric_only_password(self):
        response = self.client.post(
            "/api/users/register/", {"mobile": "09150000002", "password": "12345678"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())

    def test_password_change_enforces_password_rules(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/users/password/change/",
            {"old_password": "StrongPass123", "new_password": "short"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.json())
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("StrongPass123"))

    def test_password_change_with_valid_password(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/users/password/change/",
            {"old_password": "StrongPass123", "new_password": "BrandNewPass456"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("BrandNewPass456"))

    def test_search_only_exposes_public_fields(self):
        other = User.objects.create_user(mobile="09150000003", password="StrongPass123")
        self.client.force_authenticate(other)
        response = self.client.get("/api/users/search/", {"mobile": self.user.mobile})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.json()), {"id", "mobile", "first_name", "last_name", "profile_picture"}
        )

    def test_search_ignores_inactive_users(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        other = User.objects.create_user(mobile="09150000004", password="StrongPass123")
        self.client.force_authenticate(other)
        response = self.client.get("/api/users/search/", {"mobile": self.user.mobile})
        self.assertEqual(response.status_code, 404)

    def test_logout_blacklists_refresh_token(self):
        refresh = str(RefreshToken.for_user(self.user))
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post("/api/users/logout/", {"refresh": refresh}, format="json").status_code, 204)
        self.client.force_authenticate(None)
        response = self.client.post("/api/users/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 401)

    def test_logout_with_invalid_refresh_token_does_not_crash(self):
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/users/logout/", {"refresh": "garbage"}, format="json")
        self.assertEqual(response.status_code, 204)

    def test_profile_picture_rejects_non_image_extension(self):
        self.client.force_authenticate(self.user)
        upload = SimpleUploadedFile("evil.html", b"<script>alert(1)</script>", content_type="text/html")
        response = self.client.post("/api/users/profile/picture/", {"profile_picture": upload}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.profile_picture)

    def test_profile_picture_rejects_oversized_file(self):
        self.client.force_authenticate(self.user)
        upload = SimpleUploadedFile("big.png", b"0" * (5 * 1024 * 1024 + 1), content_type="image/png")
        response = self.client.post("/api/users/profile/picture/", {"profile_picture": upload}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_password_change_works_with_post(self):
        # The frontend sends POST.
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/users/password/change/",
            {"old_password": "StrongPass123", "new_password": "BrandNewPass456"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("BrandNewPass456"))

    def test_profile_picture_rejects_fake_image(self):
        # Right extension, but the content is not an image.
        self.client.force_authenticate(self.user)
        upload = SimpleUploadedFile("fake.png", b"this is not an image", content_type="image/png")
        response = self.client.post("/api/users/profile/picture/", {"profile_picture": upload}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.profile_picture)

    def test_register_rejects_common_password(self):
        response = self.client.post(
            "/api/users/register/",
            {"mobile": "09150000002", "password": "password123"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())
