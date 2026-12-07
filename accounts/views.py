from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView, UpdateView

from library.models import Folder, User
from storage_web.mixins import DataMixin
from .forms import ProfileForm, RegistrationForm


class RegisterView(DataMixin, CreateView):
    form_class = RegistrationForm
    template_name = "library/edit.html"
    title_page = "Регистрация"
    success_url = reverse_lazy("accounts:registered")

    def form_valid(self, form):
        try:
            with transaction.atomic():
                self.object = form.save()
                owner = User.objects.create(
                    name=self.object.username, email=self.object.email,
                    account=self.object,
                )
                Folder.objects.create(name="Мои файлы", owner=owner)
        except IntegrityError:
            form.add_error(None, "Имя уже занято. Выберите другое.")
            return self.form_invalid(form)
        return redirect(self.success_url)


class ProfileView(LoginRequiredMixin, DataMixin, TemplateView):
    template_name = "accounts/profile.html"
    title_page = "Мой профиль"


class ProfileEditView(LoginRequiredMixin, DataMixin, UpdateView):
    form_class = ProfileForm
    template_name = "library/edit.html"
    title_page = "Изменить профиль"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            User.objects.filter(account=self.object).update(
                email=self.object.email,
            )
        return response
