from collections import defaultdict

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.time_entries.api.serializers import TimeEntrySerializer
from apps.time_entries.models import TimeEntry
from core.cache import (
    TIMESHEET_CACHE_NAMESPACE,
    bump_user_cache_version,
    get_cached_response,
    request_cache_key,
    set_cached_response,
)
from core.query_params import int_list_param, int_param

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def parse_datetime_param(value, field):
    """Parse an ISO datetime, raising a 400 (not a 500) for malformed input."""
    parsed = parse_datetime(value)
    if parsed is None:
        raise ValidationError({field: "Enter a valid ISO 8601 datetime."})
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


class TimeEntryViewSet(viewsets.ModelViewSet):
    serializer_class = TimeEntrySerializer
    permission_classes = [IsAuthenticated]
    cache_namespace = TIMESHEET_CACHE_NAMESPACE

    def get_queryset(self):
        params = self.request.query_params
        queryset = TimeEntry.objects.visible_to(self.request.user).select_related(
            "workspace",
            "project",
            "project__client",
            "user",
        ).prefetch_related("tags")
        workspace = int_param(params, "workspace")
        project = int_param(params, "project") or int_param(params, "project_id")
        client = int_param(params, "client") or int_param(params, "client_id")
        search = params.get("search")
        status_filter = params.get("status")
        started_after = params.get("started_after")
        started_before = params.get("started_before")
        tag_ids = int_list_param(params, "tags", "tag", "tag_id")
        ordering = params.get("ordering", "-start_time")
        if workspace:
            queryset = queryset.filter(workspace_id=workspace)
        if project:
            queryset = queryset.filter(project_id=project)
        if client:
            queryset = queryset.filter(project__client_id=client)
        if search:
            queryset = queryset.filter(
                Q(description__icontains=search)
                | Q(project__name__icontains=search)
                | Q(tags__name__icontains=search)
            )
        if status_filter == "running":
            queryset = queryset.filter(end_time__isnull=True)
        elif status_filter == "ended":
            queryset = queryset.filter(end_time__isnull=False)
        if started_after:
            queryset = queryset.filter(start_time__gte=parse_datetime_param(started_after, "started_after"))
        if started_before:
            queryset = queryset.filter(start_time__lte=parse_datetime_param(started_before, "started_before"))
        if tag_ids:
            queryset = queryset.filter(tags__id__in=tag_ids)
        if ordering in {"start_time", "-start_time", "created_at", "-created_at"}:
            queryset = queryset.order_by(ordering)
        return queryset.distinct()

    def perform_create(self, serializer):
        entry = serializer.save()
        bump_user_cache_version(entry.user_id, self.cache_namespace)

    def perform_update(self, serializer):
        entry = serializer.save()
        bump_user_cache_version(entry.user_id, self.cache_namespace)

    def perform_destroy(self, instance):
        user_id = instance.user_id
        instance.delete()
        bump_user_cache_version(user_id, self.cache_namespace)

    @action(detail=False, methods=["post"])
    def start(self, request):
        data = request.data.copy()
        if not data.get("start_time"):
            data["start_time"] = timezone.now().isoformat()
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"])
    def running(self, request):
        entry = self.get_queryset().running().first()
        if not entry:
            return Response(None, status=status.HTTP_204_NO_CONTENT)
        return Response(self.get_serializer(entry).data)

    @action(detail=True, methods=["post"])
    def stop(self, request, pk=None):
        entry = self.get_object()
        if entry.end_time is not None:
            raise ValidationError({"end_time": "This time entry is already stopped."})
        raw_end = request.data.get("end_time")
        end_time = parse_datetime_param(raw_end, "end_time") if raw_end else timezone.now()
        if end_time <= entry.start_time:
            raise ValidationError({"end_time": "End time must be greater than start time."})
        entry.stop(end_time)
        bump_user_cache_version(entry.user_id, self.cache_namespace)
        return Response(self.get_serializer(entry).data)

    def list(self, request, *args, **kwargs):
        return self.grouped(request)

    @action(detail=False, methods=["get"])
    def grouped(self, request):
        """Entries grouped by day, paged with ``limit`` and ``offset``."""
        # The running timer is not cached: the frontend starts its live clock from server_now_ms.
        use_cache = request.query_params.get("status") != "running"
        cache_key = request_cache_key(request.user.id, self.cache_namespace, request.query_params)
        if use_cache:
            cached_payload = get_cached_response(cache_key)
            if cached_payload is not None:
                return Response(cached_payload)

        limit = min(max(int_param(request.query_params, "limit") or DEFAULT_PAGE_SIZE, 1), MAX_PAGE_SIZE)
        offset = int_param(request.query_params, "offset") or 0
        queryset = self.get_queryset()
        total = queryset.count()
        page = list(queryset[offset:offset + limit])
        next_offset = offset + limit if offset + limit < total else None

        groups = defaultdict(lambda: {"total_ms": 0, "entries": []})
        for entry in page:
            key = timezone.localtime(entry.start_time).date().isoformat()
            groups[key]["entries"].append(self.get_serializer(entry).data)
            groups[key]["total_ms"] += (entry.duration_seconds or 0) * 1000

        now = timezone.now()
        payload = {
            "items_per_page": limit,
            "current_page_items_count": len(page),
            "total_items": total,
            "offset": offset,
            "next_offset": next_offset,
            "has_more": next_offset is not None,
            "server_now_ms": int(now.timestamp() * 1000),
            "server_now": now.isoformat(),
            "groups": [
                {
                    "key": key,
                    "week_start": key,
                    "week_end": key,
                    "total_ms": value["total_ms"],
                    "days": [{
                        "key": key,
                        "date": key,
                        "total_ms": value["total_ms"],
                        "entries": value["entries"],
                    }],
                }
                for key, value in groups.items()
            ],
        }
        if use_cache:
            set_cached_response(cache_key, payload)
        return Response(payload)
