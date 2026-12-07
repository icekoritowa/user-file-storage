from django.contrib.auth.mixins import LoginRequiredMixin


def permitted(user, permission):
    return user.is_authenticated and (
        user.is_staff or user.has_perm("library." + permission)
    )


def visible_files(user, queryset, action="view_file"):
    if permitted(user, action):
        return queryset
    return queryset.filter(folder__owner__account=user)


def visible_folders(user, queryset):
    if permitted(user, "view_file"):
        return queryset
    return queryset.filter(owner__account=user)


class PrivateMixin(LoginRequiredMixin):
    pass


def navigation_context(request):
    return {"is_manager": permitted(request.user, "change_file")}
