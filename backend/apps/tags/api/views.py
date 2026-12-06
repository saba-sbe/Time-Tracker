from rest_framework import viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated

from apps.notifications.services import notify_workspace_members
from apps.tags.api.serializers import TagSerializer
from apps.tags.models import Tag
from apps.workspaces.api.permissions import WorkspaceResourcePermission
from core.query_params import int_param


class TagViewSet(viewsets.ModelViewSet):
    serializer_class = TagSerializer
    permission_classes = [IsAuthenticated, WorkspaceResourcePermission]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    member_can_create = True

    def get_queryset(self):
        params = self.request.query_params
        queryset = Tag.objects.visible_to(self.request.user)
        workspace = int_param(params, "workspace")
        search = params.get("search")
        ordering = params.get("ordering", "name")
        if workspace:
            queryset = queryset.filter(workspace_id=workspace)
        if search:
            queryset = queryset.filter(name__icontains=search)
        if ordering in {"name", "-name", "created_at", "-created_at"}:
            queryset = queryset.order_by(ordering)
        return queryset

    def perform_create(self, serializer):
        tag = serializer.save()
        notify_workspace_members(
            tag.workspace,
            title="New tag added",
            body=f"{tag.name} was added in workspace {tag.workspace.name}.",
            event_type="tag_created",
        )

    def perform_destroy(self, instance):
        workspace = instance.workspace
        tag_name = instance.name
        instance.delete()
        notify_workspace_members(
            workspace,
            title="Tag deleted",
            body=f"{tag_name} was deleted from workspace {workspace.name}.",
            event_type="tag_deleted",
        )
