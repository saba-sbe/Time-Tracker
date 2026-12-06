import json
import time

from django.core.cache import cache
from django.http import HttpResponse, StreamingHttpResponse
from django.utils.crypto import get_random_string
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notifications.api.serializers import NotificationSerializer
from apps.notifications.models import Notification
from core.pagination import DefaultPagination


STREAM_SECONDS = 25
POLL_SECONDS = 2
RECENT_ON_CONNECT = 20


def unread_count_for(user_id):
    return Notification.objects.filter(user_id=user_id, is_read=False).count()


def sse_event(name, data):
    return f"event: {name}\ndata: {json.dumps(data, default=str)}\n\n"


class NotificationViewSet(mixins.DestroyModelMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return Response({"deleted": 1, "unread_count": unread_count_for(request.user.id)})

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.is_read = True
        notification.save(update_fields=["is_read", "updated_at"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"])
    def mark_all_read(self, request):
        count = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"updated": count})

    @action(detail=False, methods=["get"])
    def unread_count(self, request):
        return Response({"unread_count": self.get_queryset().filter(is_read=False).count()})


class NotificationListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Notification.objects.filter(user=request.user)
        unread_count = queryset.filter(is_read=False).count()
        event_type = request.query_params.get("type")
        if event_type:
            queryset = queryset.filter(event_type=event_type)

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request)
        return Response({
            "count": paginator.count,
            "unread_count": unread_count,
            "notifications": NotificationSerializer(page, many=True).data,
        })


class NotificationSeenAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            notification_id = int(request.data.get("id"))
        except (TypeError, ValueError):
            raise ValidationError({"id": "A valid notification id is required."})
        updated = Notification.objects.filter(user=request.user, id=notification_id).update(is_read=True)
        return Response({"updated": updated, "unread_count": unread_count_for(request.user.id)})


class NotificationSeenAllAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        queryset = Notification.objects.filter(user=request.user, is_read=False)
        event_type = request.data.get("type") or request.query_params.get("type")
        if event_type:
            queryset = queryset.filter(event_type=event_type)
        updated = queryset.update(is_read=True)
        return Response({"updated": updated, "unread_count": unread_count_for(request.user.id)})


class NotificationStreamTokenAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = get_random_string(32)
        expires_in = 300
        cache.set(f"notifications:sse:{token}", str(request.user.id), timeout=expires_in)
        return Response({"token": token, "expires_in": expires_in})


def notification_stream(request):
    token = (request.GET.get("token") or "").strip()
    if not token:
        return HttpResponse("Missing token.", status=401)

    cached_user_id = cache.get(f"notifications:sse:{token}")
    if not cached_user_id:
        return HttpResponse("Invalid or expired token.", status=401)

    user_id = int(cached_user_id)
    polls = STREAM_SECONDS // POLL_SECONDS

    def events():
        notifications = Notification.objects.filter(user_id=user_id)

        recent = list(notifications.order_by("-id")[:RECENT_ON_CONNECT])
        last_id = recent[0].id if recent else 0
        yield sse_event("connected", {
            "notifications": NotificationSerializer(recent, many=True).data,
            "unread_count": unread_count_for(user_id),
        })

        for _ in range(polls):
            time.sleep(POLL_SECONDS)
            new_notifications = list(notifications.filter(id__gt=last_id).order_by("id"))
            if not new_notifications:
                yield ": keep-alive\n\n"
                continue
            last_id = new_notifications[-1].id
            unread_count = unread_count_for(user_id)
            for notification in new_notifications:
                yield sse_event("notification", {
                    "notification": NotificationSerializer(notification).data,
                    "unread_count": unread_count,
                })

    response = StreamingHttpResponse(events(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
