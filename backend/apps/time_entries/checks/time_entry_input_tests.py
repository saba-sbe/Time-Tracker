from datetime import datetime, timedelta, timezone as dt_timezone

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.projects.models import Project
from apps.time_entries.models import TimeEntry
from apps.users.models import User
from apps.workspaces.models import Workspace
from core.cache import get_cached_response, request_cache_key


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TimeEntryInputChecks(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(mobile="09125551001", password="pass12345")
        self.workspace = Workspace.objects.create(name="Team", owner=self.user)
        self.start = timezone.now() - timedelta(hours=2)
        self.client.force_authenticate(self.user)

    def make_entry(self, **kwargs):
        return TimeEntry.objects.create(workspace=self.workspace, user=self.user, start_time=self.start, **kwargs)

    # --- stop
    def test_stop_with_invalid_end_time_is_a_400(self):
        entry = self.make_entry()
        response = self.client.post(f"/api/time-entries/{entry.id}/stop/", {"end_time": "yesterday-ish"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("end_time", response.json())

    def test_stop_accepts_a_time_without_timezone(self):
        entry = self.make_entry()
        end = timezone.localtime(self.start + timedelta(hours=1)).replace(tzinfo=None).isoformat()
        response = self.client.post(f"/api/time-entries/{entry.id}/stop/", {"end_time": end}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_stopping_twice_does_not_move_the_end_time(self):
        entry = self.make_entry(end_time=self.start + timedelta(hours=1))
        response = self.client.post(f"/api/time-entries/{entry.id}/stop/")
        self.assertEqual(response.status_code, 400)
        entry.refresh_from_db()
        self.assertEqual(entry.end_time, self.start + timedelta(hours=1))

    # --- query parameters
    def test_bad_query_parameters_are_400_not_500(self):
        for params in ({"workspace": "abc"}, {"tags": "1,x"}, {"project": "abc"}, {"started_after": "garbage"}):
            self.assertEqual(self.client.get("/api/time-entries/", params).status_code, 400, params)

    def test_list_is_paginated_with_real_metadata(self):
        for index in range(5):
            start = self.start - timedelta(days=index)
            TimeEntry.objects.create(workspace=self.workspace, user=self.user, start_time=start, end_time=start + timedelta(hours=1))

        first = self.client.get("/api/time-entries/", {"limit": 2, "offset": 0}).json()
        self.assertEqual(first["total_items"], 5)
        self.assertEqual(first["current_page_items_count"], 2)
        self.assertTrue(first["has_more"])
        self.assertEqual(first["next_offset"], 2)

        last = self.client.get("/api/time-entries/", {"limit": 2, "offset": 4}).json()
        self.assertEqual(last["current_page_items_count"], 1)
        self.assertFalse(last["has_more"])
        self.assertIsNone(last["next_offset"])

    def test_entries_are_grouped_by_the_local_day(self):
        start = datetime(2026, 6, 10, 22, 0, tzinfo=dt_timezone.utc)
        TimeEntry.objects.create(workspace=self.workspace, user=self.user, start_time=start, end_time=start + timedelta(hours=1))
        groups = self.client.get("/api/time-entries/").json()["groups"]
        self.assertEqual(groups[0]["key"], "2026-06-11")

    def test_project_details_show_when_the_project_was_deleted(self):
        project = Project.objects.create(workspace=self.workspace, name="Old")
        self.make_entry(project=project)
        project.delete()
        entry = self.client.get("/api/time-entries/").json()["groups"][0]["days"][0]["entries"][0]
        self.assertTrue(entry["project_details"]["is_deleted"])

    def test_running_timer_response_is_never_cached(self):
        self.make_entry()
        params = {"status": "running", "limit": 1}
        self.client.get("/api/time-entries/", params)
        request = self.client.get("/api/time-entries/", params).wsgi_request
        key = request_cache_key(self.user.id, "timesheet", request.GET)
        self.assertIsNone(get_cached_response(key))
