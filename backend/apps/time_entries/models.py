from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.projects.models import Project
from apps.tags.models import Tag
from apps.workspaces.models import Workspace
from core.models import TimestampedModel
from core.models.base import SoftDeleteQuerySet, SoftDeleteManager


class TimeEntryQuerySet(SoftDeleteQuerySet):
    def running(self):
        return self.filter(end_time__isnull=True)

    def visible_to(self, user):
        """Entries the user owns, in workspaces they still belong to."""
        return self.filter(
            user=user,
            workspace__in=Workspace.objects.visible_to(user).values("pk"),
        )

class TimeEntry(TimestampedModel):
    workspace = models.ForeignKey(Workspace,on_delete=models.CASCADE,related_name="time_entries")
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="time_entries")
    project = models.ForeignKey(Project,on_delete=models.SET_NULL,related_name="time_entries",null=True,blank=True)
    tags = models.ManyToManyField(Tag,related_name="time_entries",blank=True)
    description = models.TextField(blank=True)
    start_time = models.DateTimeField(default=timezone.now)
    end_time = models.DateTimeField(null=True,blank=True)
    duration = models.DurationField(null=True,blank=True)
    is_billable = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "time entries"
        ordering = ['-start_time',"-created_at"]
        indexes = [
            models.Index(fields=("user", "workspace", "-start_time"), name="entry_user_ws_start_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace","user"],
                name="unique_running_entry_per_user_workspace",
                condition=Q(end_time__isnull=True) & Q(is_deleted=False),
            ),
        ]

    objects = SoftDeleteManager.from_queryset(TimeEntryQuerySet)()


    @property
    def duration_seconds(self):
        if not self.duration:
            return None
        return int(self.duration.total_seconds())

    def clean(self):
        if self.project and self.project.workspace != self.workspace:
            raise ValidationError(
                {"project": "Project must belong to the same workspace."}
            )
        if self.end_time and self.end_time < self.start_time:
            raise ValidationError(
                {"end_time": "End time must be after start time."}
            )

    def save(self, *args, **kwargs):
        if self.start_time and self.end_time:
            self.duration = max(
                self.end_time - self.start_time,
                timedelta(0),
            )
        else:
            self.duration = None

        super().save(*args, **kwargs)

    def stop(self,ended_at=None):
        self.end_time = ended_at or timezone.now()
        self.full_clean()
        self.save(update_fields=["end_time", "duration", "updated_at"])
        return self

    def __str__(self):
        return f"{self.user} - {self.start_time:%Y-%m-%d %H:%M}"




