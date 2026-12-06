from django.test import override_settings
from rest_framework.test import APITestCase

from apps.clients.models import Client
from apps.projects.models import Project
from apps.tags.models import Tag
from apps.users.models import User
from apps.workspaces.models import Workspace, WorkspaceMembership


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class WorkspaceDataRoleChecks(APITestCase):
    """Members can read clients/projects/tags, admins and the owner can change them."""

    def setUp(self):
        self.owner = User.objects.create_user(mobile="09127773001", password="pass12345")
        self.admin = User.objects.create_user(mobile="09127773002", password="pass12345")
        self.member = User.objects.create_user(mobile="09127773003", password="pass12345")
        self.workspace = Workspace.objects.create(name="Team", owner=self.owner)
        WorkspaceMembership.objects.create(workspace=self.workspace, user=self.admin, role="admin")
        WorkspaceMembership.objects.create(workspace=self.workspace, user=self.member, role="member")
        self.other_workspace = Workspace.objects.create(name="Other", owner=self.admin)
        self.client_obj = Client.objects.create(workspace=self.workspace, name="Acme")
        self.project = Project.objects.create(workspace=self.workspace, name="Website")
        self.tag = Tag.objects.create(workspace=self.workspace, name="Backend")

    def test_member_cannot_create_client_or_project(self):
        self.client.force_authenticate(self.member)
        data = {"workspace": self.workspace.id, "name": "New"}
        self.assertEqual(self.client.post("/api/clients/", data, format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/projects/", data, format="json").status_code, 403)

    def test_member_can_create_tag(self):
        self.client.force_authenticate(self.member)
        response = self.client.post("/api/tags/", {"workspace": self.workspace.id, "name": "New"}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_member_cannot_change_or_delete_existing_items(self):
        self.client.force_authenticate(self.member)
        for url in (f"/api/clients/{self.client_obj.id}/", f"/api/projects/{self.project.id}/", f"/api/tags/{self.tag.id}/"):
            self.assertEqual(self.client.patch(url, {"name": "Changed"}, format="json").status_code, 403, url)
            self.assertEqual(self.client.delete(url).status_code, 403, url)

    def test_member_cannot_archive_project(self):
        self.client.force_authenticate(self.member)
        response = self.client.post(f"/api/projects/{self.project.id}/archive/")
        self.assertEqual(response.status_code, 403)

    def test_admin_can_manage_clients_projects_and_tags(self):
        self.client.force_authenticate(self.admin)
        data = {"workspace": self.workspace.id, "name": "Created"}
        self.assertEqual(self.client.post("/api/clients/", data, format="json").status_code, 201)
        self.assertEqual(self.client.post("/api/projects/", data, format="json").status_code, 201)
        self.assertEqual(self.client.patch(f"/api/tags/{self.tag.id}/", {"name": "Renamed"}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{self.project.id}/archive/").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/clients/{self.client_obj.id}/").status_code, 204)

    def test_item_cannot_be_moved_to_another_workspace(self):
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f"/api/clients/{self.client_obj.id}/", {"workspace": self.other_workspace.id}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_response_does_not_expose_soft_delete_fields(self):
        self.client.force_authenticate(self.member)
        response = self.client.get(f"/api/clients/{self.client_obj.id}/")
        self.assertNotIn("is_deleted", response.json())
        self.assertNotIn("deleted_at", response.json())

    def test_bad_workspace_filter_is_a_400_not_a_server_error(self):
        self.client.force_authenticate(self.member)
        for url in ("/api/clients/", "/api/projects/", "/api/tags/", "/api/workspace-memberships/"):
            self.assertEqual(self.client.get(url, {"workspace": "abc"}).status_code, 400, url)
