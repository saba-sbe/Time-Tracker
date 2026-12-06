import json
from unittest.mock import patch

from django.core.cache import cache
from django.http import StreamingHttpResponse
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.notifications.models import Notification
from apps.users.models import User


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SSEAPIChecks(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(mobile="09128880000", password="StrongPass123")

    def test_stream_token_requires_authentication(self):
        response = self.client.post("/api/notifications/stream-token/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_stream_token_is_created_for_current_user(self):
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/notifications/stream-token/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(cache.get(f"notifications:sse:{response.data['token']}"), str(self.user.id))

    def test_stream_rejects_invalid_token(self):
        response = self.client.get("/api/notifications/stream/?token=bad", HTTP_ACCEPT="text/event-stream")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_stream_returns_streaming_response_for_valid_token(self):
        self.client.force_authenticate(self.user)
        token = self.client.post("/api/notifications/stream-token/").data["token"]
        response = self.client.get(f"/api/notifications/stream/?token={token}", HTTP_ACCEPT="text/event-stream")
        self.assertIsInstance(response, StreamingHttpResponse)
        self.assertIn("text/event-stream", response["Content-Type"])

    def open_stream(self):
        self.client.force_authenticate(self.user)
        token = self.client.post("/api/notifications/stream-token/").data["token"]
        response = self.client.get(f"/api/notifications/stream/?token={token}", HTTP_ACCEPT="text/event-stream")
        return response.streaming_content

    def read_event(self, stream):
        """Read one SSE chunk and return (event name, parsed data)."""
        chunk = next(stream).decode("utf-8")
        name = chunk.split("\n")[0].removeprefix("event: ")
        data = json.loads(chunk.split("data: ", 1)[1])
        return name, data

    def test_stream_starts_with_connected_event_and_recent_notifications(self):
        Notification.objects.create(user=self.user, title="Old one")
        stream = self.open_stream()

        name, data = self.read_event(stream)

        self.assertEqual(name, "connected")
        self.assertEqual(data["unread_count"], 1)
        self.assertEqual(data["notifications"][0]["title"], "Old one")

    def test_stream_sends_notifications_created_after_connecting(self):
        stream = self.open_stream()
        self.read_event(stream) 

        Notification.objects.create(user=self.user, title="Live")
        with patch("apps.notifications.api.views.POLL_SECONDS", 0):
            name, data = self.read_event(stream)

        self.assertEqual(name, "notification")
        self.assertEqual(data["notification"]["title"], "Live")
        self.assertEqual(data["unread_count"], 1)

    def test_stream_does_not_send_other_users_notifications(self):
        other = User.objects.create_user(mobile="09128880001", password="StrongPass123")
        stream = self.open_stream()
        self.read_event(stream)

        Notification.objects.create(user=other, title="Not yours")
        with patch("apps.notifications.api.views.POLL_SECONDS", 0):
            chunk = next(stream).decode("utf-8")

        self.assertTrue(chunk.startswith(":"))
        self.assertNotIn("Not yours", chunk)
