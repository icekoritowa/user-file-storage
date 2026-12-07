from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from library.forms import StyledForm
from library.models import User


class LoginForm(StyledForm, AuthenticationForm):
    pass


class RegistrationForm(StyledForm, UserCreationForm):
    email = forms.EmailField(label="Электронная почта")

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ["username", "email", "first_name", "last_name"]

    def clean_username(self):
        value = super().clean_username()
        if User.objects.filter(name__iexact=value).exists():
            raise forms.ValidationError("Это имя уже занято в каталоге.")
        return value

    def clean_email(self):
        value = self.cleaned_data["email"].lower()
        if get_user_model().objects.filter(email__iexact=value).exists():
            raise forms.ValidationError("Этот адрес уже используется.")
        return value


class ProfileForm(StyledForm, forms.ModelForm):
    email = forms.EmailField(label="Электронная почта")

    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name", "email"]

    def clean_email(self):
        value = self.cleaned_data["email"].lower()
        if get_user_model().objects.filter(email__iexact=value).exclude(
                pk=self.instance.pk).exists():
            raise forms.ValidationError("Этот адрес уже используется.")
        return value
