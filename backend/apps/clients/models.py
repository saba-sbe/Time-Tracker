from django.db import models
from django.db.models import Q

from apps.workspaces.models import Workspace
from core.models import TimestampedModel
from core.models.base import SoftDeleteQuerySet, SoftDeleteManager


class ClientQuerySet(SoftDeleteQuerySet):
    def visible_to(self ,user):
        return self.filter(workspace__memberships__user=user,
                           workspace__memberships__is_deleted=False,
                           workspace__memberships__is_active=True,
                           ).distinct()

class Client(TimestampedModel):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name='clients')
    name = models.CharField(max_length=255)
    email = models.EmailField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    thumbnail = models.ImageField(upload_to='clients/', null=True, blank=True)

    objects = SoftDeleteManager.from_queryset(ClientQuerySet)()

    class Meta:
        ordering = ('name',)
        constraints = [
            models.UniqueConstraint(
                fields=['workspace', 'name'],
                name='unique_client_name_per_workspace',
                condition=Q(is_deleted=False),
            ),
        ]


    def __str__(self):
        return self.name