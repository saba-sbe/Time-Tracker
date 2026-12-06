from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.notifications.models import Notification
from apps.notifications.services import create_notification
from apps.users.models import User


@shared_task
def create_notification_task(user_id, title, body=""):
    user = User.objects.get(pk=user_id)
    notification = create_notification(user, title, body)
    return str(notification.pk)


@shared_task
def cleanup_read_notifications(days=30):
    """Soft delete read notifications older than ``days``.

    Safe to run repeatedly: already deleted rows are skipped by the default manager.
    """
    cutoff = timezone.now() - timedelta(days=days)
    return Notification.objects.filter(is_read=True, updated_at__lt=cutoff).delete()
