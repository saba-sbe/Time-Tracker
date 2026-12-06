from datetime import timedelta
from unittest import mock

from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.time_entries.models import TimeEntry
from apps.users.models import User
from apps.workspaces.models import Workspace, WorkspaceMembership


class TimeEntryRuleChecks(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(mobile="09140000001", password="pass12345")
        self.member = User.objects.create_user(mobile="09140000002", password="pass12345")
        self.workspace = Workspace.objects.create(name="Team", owner=self.owner)
        self.membership = WorkspaceMembership.objects.create(workspace=self.workspace, user=self.member)
        self.client.force_authenticate(self.member)
        self.now = timezone.now()

    def _create_entries(self, count):
        for index in range(count):
            start = self.now - timedelta(hours=2 * (index + 1))
            TimeEntry.objects.create(
                workspace=self.workspace,
                user=self.member,
                description=f"Entry {index}",
                start_time=start,
                end_time=start + timedelta(hours=1),
            )

    def test_second_running_timer_in_same_workspace_is_rejected(self):
        first = self.client.post("/api/time-entries/start/", {"workspace": self.workspace.id}, format="json")
        second = self.client.post("/api/time-entries/start/", {"workspace": self.workspace.id}, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(TimeEntry.objects.filter(user=self.member, end_time__isnull=True).count(), 1)

    def test_database_constraint_race_returns_400_instead_of_500(self):
        
        with mock.patch.object(TimeEntry.objects, "create", side_effect=IntegrityError):
            response = self.client.post(
                "/api/time-entries/start/", {"workspace": self.workspace.id}, format="json"
            )
        self.assertEqual(response.status_code, 400)

    def test_stop_rejects_already_stopped_entry(self):
        entry = TimeEntry.objects.create(
            workspace=self.workspace,
            user=self.member,
            start_time=self.now - timedelta(hours=2),
            end_time=self.now - timedelta(hours=1),
        )
        response = self.client.post(f"/api/time-entries/{entry.id}/stop/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        entry.refresh_from_db()
        self.assertEqual(entry.end_time, self.now - timedelta(hours=1))

    def test_stop_rejects_malformed_end_time(self):
        entry = TimeEntry.objects.create(workspace=self.workspace, user=self.member, start_time=self.now)
        response = self.client.post(
            f"/api/time-entries/{entry.id}/stop/", {"end_time": "not-a-date"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_stop_without_end_time_uses_server_time(self):
        entry = TimeEntry.objects.create(
            workspace=self.workspace, user=self.member, start_time=self.now - timedelta(minutes=5)
        )
        response = self.client.post(f"/api/time-entries/{entry.id}/stop/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        entry.refresh_from_db()
        self.assertIsNotNone(entry.end_time)

    def test_user_cannot_touch_another_users_entry(self):
        entry = TimeEntry.objects.create(workspace=self.workspace, user=self.owner, start_time=self.now)
        self.assertEqual(self.client.get(f"/api/time-entries/{entry.id}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/time-entries/{entry.id}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/time-entries/{entry.id}/stop/").status_code, 404)

    def test_removed_member_no_longer_sees_their_entries(self):
        self._create_entries(1)
        self.assertEqual(self.client.get("/api/time-entries/").json()["total_items"], 1)
        self.client.force_authenticate(self.owner)
        response = self.client.delete(f"/api/workspace-memberships/{self.membership.id}/")
        self.assertEqual(response.status_code, 204)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get("/api/time-entries/").json()["total_items"], 0)

    def test_timesheet_is_paged_with_limit_and_offset(self):
        self._create_entries(5)
        first = self.client.get("/api/time-entries/", {"limit": 2, "offset": 0}).json()
        self.assertEqual(first["total_items"], 5)
        self.assertEqual(first["current_page_items_count"], 2)
        self.assertTrue(first["has_more"])
        self.assertEqual(first["next_offset"], 2)

        last = self.client.get("/api/time-entries/", {"limit": 2, "offset": 4}).json()
        self.assertEqual(last["current_page_items_count"], 1)
        self.assertFalse(last["has_more"])
        self.assertIsNone(last["next_offset"])

    def test_pages_do_not_share_cache_entries(self):
        self._create_entries(3)
        page_one = self.client.get("/api/time-entries/", {"limit": 2, "offset": 0}).json()
        page_two = self.client.get("/api/time-entries/", {"limit": 2, "offset": 2}).json()
        self.assertEqual(page_one["current_page_items_count"], 2)
        self.assertEqual(page_two["current_page_items_count"], 1)

    def test_malformed_filters_return_400(self):
        self.assertEqual(self.client.get("/api/time-entries/", {"started_after": "yesterday"}).status_code, 400)
        self.assertEqual(self.client.get("/api/time-entries/", {"tags": "a,b"}).status_code, 400)
        self.assertEqual(self.client.get("/api/time-entries/", {"limit": "many"}).status_code, 400)

    def test_entry_cannot_use_project_from_another_workspace(self):
        from apps.projects.models import Project

        other = Workspace.objects.create(name="Other", owner=self.member)
        project = Project.objects.create(workspace=other, name="Elsewhere")
        response = self.client.post(
            "/api/time-entries/",
            {
                "workspace": self.workspace.id,
                "project": project.id,
                "start_time": (self.now - timedelta(hours=2)).isoformat(),
                "end_time": (self.now - timedelta(hours=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
