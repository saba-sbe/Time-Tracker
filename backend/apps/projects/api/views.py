from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.notifications.services import notify_workspace_members
from apps.projects.api.serializers import ProjectSerializer
from apps.projects.models import Project
from apps.workspaces.api.permissions import WorkspaceResourcePermission
from core.query_params import int_list_param, int_param


class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated, WorkspaceResourcePermission]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        params = self.request.query_params
        queryset = Project.objects.visible_to(self.request.user).select_related("client")
        workspace = int_param(params, "workspace")
        search = params.get("search")
        client = int_param(params, "client")
        clients = int_list_param(params, "clients")
        is_archived = params.get("is_archived")
        ordering = params.get("ordering", "-created_at")
        if workspace:
            queryset = queryset.filter(workspace_id=workspace)
        if search:
            queryset = queryset.filter(name__icontains=search)
        if client:
            queryset = queryset.filter(client_id=client)
        if clients:
            queryset = queryset.filter(client_id__in=clients)
        if is_archived in {"true", "false"}:
            queryset = queryset.filter(is_archived=(is_archived == "true"))
        if ordering in {"name", "-name", "created_at", "-created_at"}:
            queryset = queryset.order_by(ordering)
        return queryset

    def perform_create(self, serializer):
        project = serializer.save()
        notify_workspace_members(
            project.workspace,
            title="New project added",
            body=f"{project.name} was added in workspace {project.workspace.name}.",
            event_type="project_created",
        )

    def perform_destroy(self, instance):
        workspace = instance.workspace
        project_name = instance.name
        instance.delete()
        notify_workspace_members(
            workspace,
            title="Project deleted",
            body=f"{project_name} was deleted from workspace {workspace.name}.",
            event_type="project_deleted",
        )

    def _set_archived(self, archived):
        project = self.get_object()
        project.is_archived = archived
        project.save(update_fields=["is_archived", "updated_at"])
        return Response(self.get_serializer(project).data)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        return self._set_archived(True)

    @action(detail=True, methods=["post"])
    def unarchive(self, request, pk=None):
        return self._set_archived(False)

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        return self._set_archived(False)
