from django.contrib import admin

from .models import User


@admin.register(User)
class OwnerAdmin(admin.ModelAdmin):
    list_display = ["name", "account", "quota", "email"]
    search_fields = ["name", "account__username", "email"]
    list_select_related = ["account"]
    autocomplete_fields = ["account"]
