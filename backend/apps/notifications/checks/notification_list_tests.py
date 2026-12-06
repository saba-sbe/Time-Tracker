from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.notifications.models import Notification
from apps.users.models import User


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class NotificationListChecks(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(mobile="09128881001", password="pass12345")
        self.other = User.objects.create_user(mobile="09128881002", password="pass12345")
        for index in range(5):
            Notification.objects.create(user=self.user, title=f"N{index}", event_type="client_created" if index < 2 else "system")
        self.client.force_authenticate(self.user)

    def test_list_is_paginated(self):
        data = self.client.get("/api/notifications/list/", {"limit": 2, "offset": 2}).json()
        self.assertEqual(data["count"], 5)
        self.assertEqual(data["unread_count"], 5)
        self.assertEqual(len(data["notifications"]), 2)

    def test_list_can_be_filtered_by_type(self):
        data = self.client.get("/api/notifications/list/", {"type": "client_created"}).json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["unread_count"], 5)

    def test_mark_all_read_can_be_limited_to_one_type(self):
        data = self.client.post("/api/notifications/seen/all/", {"type": "client_created"}, format="json").json()
        self.assertEqual(data["updated"], 2)
        self.assertEqual(data["unread_count"], 3)

    def test_mark_one_read_returns_the_new_unread_count(self):
        notification = Notification.objects.filter(user=self.user).first()
        data = self.client.post("/api/notifications/seen/", {"id": notification.id}, format="json").json()
        self.assertEqual(data["unread_count"], 4)

    def test_notification_can_be_deleted_by_its_owner(self):
        notification = Notification.objects.filter(user=self.user).first()
        response = self.client.delete(f"/api/notifications/{notification.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["unread_count"], 4)
        self.assertEqual(self.client.get("/api/notifications/list/").json()["count"], 4)

    def test_notification_of_another_user_cannot_be_deleted(self):
        foreign = Notification.objects.create(user=self.other, title="Private")
        self.assertEqual(self.client.delete(f"/api/notifications/{foreign.id}/").status_code, 404)
        self.assertTrue(Notification.objects.filter(pk=foreign.pk).exists())
