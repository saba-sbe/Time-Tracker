from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.workspaces.models import Workspace
from apps.workspaces.permissions import ROLE_RANK, get_workspace_role, has_workspace_role


class CanManageWorkspace(BasePermission):
    """Workspace admins and owners may edit the workspace."""

    def has_object_permission(self, request, view, obj):
        return has_workspace_role(request.user, obj, "admin")


class IsWorkspaceOwner(BasePermission):
    """Only the workspace owner may delete the workspace."""

    def has_object_permission(self, request, view, obj):
        return has_workspace_role(request.user, obj, "owner")


class CanManageMembership(BasePermission):
    """Admins manage memberships, with two protections:

    * the workspace's canonical owner can never be changed or removed;
    * memberships with the owner role can only be managed by an owner.
    """

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        actor_role = get_workspace_role(request.user, obj.workspace)
        if ROLE_RANK.get(actor_role, 0) < ROLE_RANK["admin"]:
            return False
        if obj.user_id == obj.workspace.owner_id:
            return False
        return obj.role != "owner" or actor_role == "owner"


class WorkspaceResourcePermission(BasePermission):
    """Permissions for resources that belong to a workspace (clients, projects, tags).

    Every member can read. Creating, editing and deleting requires an admin or
    owner; a view can set ``member_can_create = True`` to also let plain members
    create (used for tags). This mirrors the capabilities the frontend shows.
    """

    message = "You do not have permission to manage this resource."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS or view.action != "create":
            return True
        raw_id = request.data.get("workspace") or request.data.get("workspace_id")
        try:
            workspace = Workspace.objects.filter(pk=int(raw_id)).first()
        except (TypeError, ValueError):
            workspace = None
        role = get_workspace_role(request.user, workspace) if workspace else None
        if role is None:
            return True
        minimum = "member" if getattr(view, "member_can_create", False) else "admin"
        return ROLE_RANK[role] >= ROLE_RANK[minimum]

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return has_workspace_role(request.user, obj.workspace, "admin")
