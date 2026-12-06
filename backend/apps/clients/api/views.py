from rest_framework import viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated

from apps.clients.api.serializers import ClientSerializer
from apps.clients.models import Client
from apps.notifications.services import notify_workspace_members
from apps.workspaces.api.permissions import WorkspaceResourcePermission
from core.query_params import int_param


class ClientViewSet(viewsets.ModelViewSet):
    serializer_class = ClientSerializer
    permission_classes = [IsAuthenticated, WorkspaceResourcePermission]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        params = self.request.query_params
        queryset = Client.objects.visible_to(self.request.user)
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
        client = serializer.save()
        notify_workspace_members(
            client.workspace,
            title="New client added",
            body=f"{client.name} was added in workspace {client.workspace.name}.",
            event_type="client_created",
        )

    def perform_destroy(self, instance):
        workspace = instance.workspace
        client_name = instance.name
        instance.delete()
        notify_workspace_members(
            workspace,
            title="Client deleted",
            body=f"{client_name} was deleted from workspace {workspace.name}.",
            event_type="client_deleted",
        )
