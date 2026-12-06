from apps.notifications.models import Notification
from apps.workspaces.models import WorkspaceMembership


def create_notification(user, title, body="", event_type="system", meta=None):
    return Notification.objects.create(
        user=user,
        title=title,
        body=body,
        event_type=event_type,
        meta=meta or {},
    )


def notify_workspace_members(workspace, title, body, event_type):
    """Notify every active member of a workspace using a single bulk insert."""
    user_ids = (
        WorkspaceMembership.objects.enabled()
        .filter(workspace=workspace)
        .values_list("user_id", flat=True)
    )
    meta = {"workspace_name": workspace.name}
    Notification.objects.bulk_create(
        [
            Notification(user_id=user_id, title=title, body=body, event_type=event_type, meta=meta)
            for user_id in user_ids
        ]
    )
