from django.contrib import admin

from apps.clients.models import Client
from core.admins.base import SoftDeleteAdmin


@admin.register(Client)
class ClientAdmin(SoftDeleteAdmin):
    list_display = ("workspace" , "name",)
    search_fields = ("name",) if hasattr(Client, "name") else ("description",)
    list_filter = ("workspace",)
    ordering = ("-created_at",)

