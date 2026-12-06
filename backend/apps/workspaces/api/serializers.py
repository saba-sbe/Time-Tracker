from rest_framework import serializers

from apps.users.api.serializers import UserSerializer
from apps.users.models import User
from apps.workspaces.models import Workspace, WorkspaceMembership
from apps.workspaces.permissions import get_workspace_role
from core.serializers import AbsoluteImageField


class WorkspaceSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    thumbnail = AbsoluteImageField(required=False, allow_null=True)

    class Meta:
        model = Workspace
        fields = ("id", "name", "description", "thumbnail", "owner", "my_role", "created_at", "updated_at")
        read_only_fields = ("id", "owner", "my_role", "created_at", "updated_at")

    def get_my_role(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        if obj.owner_id == request.user.id:
            return "owner"
        prefetched = getattr(obj, "my_memberships", None)
        if prefetched is not None:
            return prefetched[0].role if prefetched else None
        return get_workspace_role(request.user, obj)

    def validate_name(self, value):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return value

        owner = self.instance.owner if self.instance else user
        queryset = Workspace.objects.filter(owner=owner, name__iexact=value.strip())
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("You already have a workspace with this name.")
        return value.strip()


class WorkspaceMembershipSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.filter(is_active=True), write_only=True)

    class Meta:
        model = WorkspaceMembership
        fields = ("id", "workspace", "user", "user_id", "role", "is_active", "joined_at")
        read_only_fields = ("id", "joined_at", "user")
        validators = []

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        if "user" in data and "user_id" not in data:
            data["user_id"] = data.get("user")
        return super().to_internal_value(data)

    def validate(self, attrs):
        workspace = attrs.get("workspace") or (self.instance.workspace if self.instance else None)
        user = attrs.get("user") or (self.instance.user if self.instance else None)
        if self.instance and (workspace != self.instance.workspace or user != self.instance.user):
            raise serializers.ValidationError("A membership cannot be moved to another workspace or user.")
        if workspace and user:
            queryset = WorkspaceMembership.objects.filter(workspace=workspace, user=user)
            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError({
                    "user_id": "This user is already a member of the selected workspace."
                })
        return attrs
