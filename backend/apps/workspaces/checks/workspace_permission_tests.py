from rest_framework.test import APITestCase

from apps.clients.models import Client
from apps.projects.models import Project
from apps.tags.models import Tag
from apps.users.models import User
from apps.workspaces.models import Workspace, WorkspaceMembership

Role = WorkspaceMembership.Role


class WorkspacePermissionChecks(APITestCase):
    """Backend authorization must not rely on the frontend hiding buttons."""

    def setUp(self):
        self.owner = User.objects.create_user(mobile="09130000001", password="pass12345")
        self.admin = User.objects.create_user(mobile="09130000002", password="pass12345")
        self.member = User.objects.create_user(mobile="09130000003", password="pass12345")
        self.outsider = User.objects.create_user(mobile="09130000004", password="pass12345")
        self.workspace = Workspace.objects.create(name="Team", owner=self.owner)
        self.admin_membership = WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.admin, role=Role.ADMIN
        )
        self.member_membership = WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.member, role=Role.MEMBER
        )
        self.client_obj = Client.objects.create(workspace=self.workspace, name="Acme")
        self.project = Project.objects.create(workspace=self.workspace, name="Website")
        self.tag = Tag.objects.create(workspace=self.workspace, name="Backend")


    def test_member_cannot_edit_or_delete_workspace(self):
        self.client.force_authenticate(self.member)
        url = f"/api/workspaces/{self.workspace.id}/"
        self.assertEqual(self.client.patch(url, {"name": "Hacked"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.workspace.refresh_from_db()
        self.assertEqual(self.workspace.name, "Team")

    def test_admin_can_edit_but_not_delete_workspace(self):
        self.client.force_authenticate(self.admin)
        url = f"/api/workspaces/{self.workspace.id}/"
        self.assertEqual(self.client.patch(url, {"name": "Renamed"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 403)

    def test_owner_can_delete_workspace_and_its_data_disappears(self):
        self.client.force_authenticate(self.owner)
        response = self.client.delete(f"/api/workspaces/{self.workspace.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/api/clients/").json()["count"], 0)
        self.assertEqual(self.client.get("/api/projects/").json()["count"], 0)

    def test_workspace_list_reports_my_role(self):
        self.client.force_authenticate(self.member)
        results = self.client.get("/api/workspaces/").json()["results"]
        self.assertEqual(results[0]["my_role"], "member")
        self.client.force_authenticate(self.owner)
        results = self.client.get("/api/workspaces/").json()["results"]
        self.assertEqual(results[0]["my_role"], "owner")


    def test_member_cannot_manage_clients_and_projects(self):
        self.client.force_authenticate(self.member)
        self.assertEqual(
            self.client.post("/api/clients/", {"workspace": self.workspace.id, "name": "New"}, format="json").status_code,
            403,
        )
        self.assertEqual(self.client.patch(f"/api/clients/{self.client_obj.id}/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/clients/{self.client_obj.id}/").status_code, 403)
        self.assertEqual(
            self.client.post("/api/projects/", {"workspace": self.workspace.id, "name": "New"}, format="json").status_code,
            403,
        )
        self.assertEqual(self.client.post(f"/api/projects/{self.project.id}/archive/").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/projects/{self.project.id}/").status_code, 403)
        self.assertTrue(Client.objects.filter(pk=self.client_obj.pk).exists())

    def test_member_can_create_tag_but_not_delete_it(self):
        self.client.force_authenticate(self.member)
        response = self.client.post("/api/tags/", {"workspace": self.workspace.id, "name": "Design"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.delete(f"/api/tags/{self.tag.id}/").status_code, 403)

    def test_admin_can_manage_clients_projects_and_tags(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(
            self.client.post("/api/clients/", {"workspace": self.workspace.id, "name": "New"}, format="json").status_code,
            201,
        )
        self.assertEqual(self.client.post(f"/api/projects/{self.project.id}/archive/").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/tags/{self.tag.id}/").status_code, 204)

    def test_non_numeric_filter_returns_400_not_500(self):
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get("/api/clients/", {"workspace": "abc"}).status_code, 400)
        self.assertEqual(self.client.get("/api/projects/", {"clients": "1,x"}).status_code, 400)


    def _patch_membership(self, actor, membership, data):
        self.client.force_authenticate(actor)
        return self.client.patch(f"/api/workspace-memberships/{membership.id}/", data, format="json")

    def test_admin_cannot_assign_owner_role(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/workspace-memberships/",
            {"workspace": self.workspace.id, "user_id": self.outsider.id, "role": "owner"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        response = self._patch_membership(self.admin, self.member_membership, {"role": "owner"})
        self.assertEqual(response.status_code, 403)

    def test_owner_can_change_member_role(self):
        response = self._patch_membership(self.owner, self.member_membership, {"role": "admin"})
        self.assertEqual(response.status_code, 200)
        self.member_membership.refresh_from_db()
        self.assertEqual(self.member_membership.role, "admin")

    def test_canonical_owner_membership_cannot_be_changed_or_removed(self):
        owner_membership = WorkspaceMembership.objects.get(workspace=self.workspace, user=self.owner)
        self.assertEqual(self._patch_membership(self.admin, owner_membership, {"role": "member"}).status_code, 403)
        self.assertEqual(self._patch_membership(self.owner, owner_membership, {"role": "member"}).status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f"/api/workspace-memberships/{owner_membership.id}/").status_code, 403)

    def test_member_cannot_modify_memberships(self):
        response = self._patch_membership(self.member, self.member_membership, {"role": "admin"})
        self.assertEqual(response.status_code, 403)

    def test_membership_cannot_be_moved_to_another_workspace(self):
        other = Workspace.objects.create(name="Other", owner=self.admin)
        response = self._patch_membership(self.admin, self.member_membership, {"workspace": other.id})
        self.assertEqual(response.status_code, 400)
        self.member_membership.refresh_from_db()
        self.assertEqual(self.member_membership.workspace_id, self.workspace.id)

    def test_removed_member_loses_access(self):
        self.client.force_authenticate(self.owner)
        self.client.delete(f"/api/workspace-memberships/{self.member_membership.id}/")
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get("/api/workspaces/").json()["count"], 0)
        self.assertEqual(self.client.get("/api/clients/").json()["count"], 0)
