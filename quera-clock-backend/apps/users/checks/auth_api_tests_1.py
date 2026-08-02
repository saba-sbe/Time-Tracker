from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.users.models import User


class AuthApiChecks(APITestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_creates_user_and_returns_tokens(self):
        response = self.client.post("/api/users/register/", {
            "mobile": "09121110000",
            "password": "StrongPass123",
            "email": "student@example.com",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(mobile="09121110000").exists())
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_duplicate_mobile_is_rejected(self):
        User.objects.create_user(mobile="09121110001", password="StrongPass123")
        response = self.client.post("/api/users/register/", {
            "mobile": "09121110001",
            "password": "StrongPass123",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_returns_jwt_tokens(self):
        User.objects.create_user(mobile="09121110002", password="StrongPass123")
        response = self.client.post("/api/users/login/", {
            "mobile": "09121110002",
            "password": "StrongPass123",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_me_requires_authentication(self):
        response = self.client.get("/api/users/me/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_authenticated_user_can_update_profile(self):
        user = User.objects.create_user(mobile="09121110003", password="StrongPass123")
        self.client.force_authenticate(user)
        response = self.client.patch("/api/users/me/", {
            "first_name": "Student",
            "description": "Learning APIs",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Student")
        self.assertEqual(user.description, "Learning APIs")

    def test_password_change_validates_old_password(self):
        user = User.objects.create_user(mobile="09121110004", password="StrongPass123")
        self.client.force_authenticate(user)
        response = self.client.patch("/api/users/password/change/", {
            "old_password": "WrongPass123",
            "new_password": "NewPass123",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_user_search_returns_matching_user(self):
        requester = User.objects.create_user(mobile="09121110005", password="StrongPass123")
        target = User.objects.create_user(mobile="09121110006", password="StrongPass123")
        self.client.force_authenticate(requester)
        response = self.client.get("/api/users/search/", {"mobile": target.mobile})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["mobile"], target.mobile)
