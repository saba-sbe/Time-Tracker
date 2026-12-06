from django.test import TestCase
from rest_framework.test import APITestCase

from apps.notifications.models import Notification
from apps.notifications.services import notify_workspace_members
from apps.users.models import User
from apps.workspaces.models import Workspace, WorkspaceMembership


class NotifyWorkspaceMembersChecks(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(mobile="09160000001", password="pass12345")
        self.member = User.objects.create_user(mobile="09160000002", password="pass12345")
        self.inactive = User.objects.create_user(mobile="09160000003", password="pass12345")
        self.outsider = User.objects.create_user(mobile="09160000004", password="pass12345")
        self.workspace = Workspace.objects.create(name="Team", owner=self.owner)
        WorkspaceMembership.objects.create(workspace=self.workspace, user=self.member)
        WorkspaceMembership.objects.create(workspace=self.workspace, user=self.inactive, is_active=False)

    def test_only_active_members_are_notified(self):
        notify_workspace_members(self.workspace, "Title", "Body", "test_event")
        notified = set(Notification.objects.filter(event_type="test_event").values_list("user_id", flat=True))
        self.assertEqual(notified, {self.owner.id, self.member.id})

    def test_notification_payload_is_stored(self):
        notify_workspace_members(self.workspace, "Title", "Body", "test_event")
        notification = Notification.objects.get(user=self.member, event_type="test_event")
        self.assertEqual(notification.title, "Title")
        self.assertEqual(notification.meta, {"workspace_name": "Team"})

    def test_uses_a_constant_number_of_queries(self):
        for index in range(5):
            user = User.objects.create_user(mobile=f"0916100000{index}", password="pass12345")
            WorkspaceMembership.objects.create(workspace=self.workspace, user=user)
        with self.assertNumQueries(2):
            notify_workspace_members(self.workspace, "Title", "Body", "test_event")


class NotificationApiValidationChecks(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(mobile="09160000010", password="pass12345")
        self.other = User.objects.create_user(mobile="09160000011", password="pass12345")
        self.client.force_authenticate(self.user)

    def test_seen_rejects_invalid_id(self):
        response = self.client.post("/api/notifications/seen/", {"id": "abc"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_seen_cannot_mark_another_users_notification(self):
        notification = Notification.objects.create(user=self.other, title="Private")
        response = self.client.post("/api/notifications/seen/", {"id": notification.id}, format="json")
        self.assertEqual(response.json()["updated"], 0)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_user_cannot_read_another_users_notification(self):
        notification = Notification.objects.create(user=self.other, title="Private")
        self.assertEqual(self.client.get(f"/api/notifications/{notification.id}/").status_code, 404)
