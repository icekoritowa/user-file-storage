from datetime import date
from uuid import uuid4

from django import forms
from django.db.models import Sum

from .models import File, Folder, User


class StyledForm:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = "form-control"
            if isinstance(field.widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                css = "form-select"
            field.widget.attrs["class"] = css


class FileFilterForm(StyledForm, forms.Form):
    q = forms.CharField(label="Поиск", required=False, max_length=255)
    folder = forms.IntegerField(label="ID папки", required=False,
                                min_value=1, max_value=9223372036854775807)
    owner = forms.IntegerField(label="ID владельца", required=False,
                               min_value=1, max_value=9223372036854775807)
    size = forms.IntegerField(label="Размер до, байт", required=False,
                              min_value=0, max_value=9223372036854775807)
    date = forms.DateField(label="Дата до", required=False,
                           widget=forms.DateInput(attrs={"type": "date"}))
    nonempty = forms.BooleanField(label="Только непустые", required=False)
    sort = forms.ChoiceField(label="Сортировка", required=False, choices=[
        ("name", "По имени"), ("size", "По размеру"),
        ("date", "По дате"), ("owner", "По владельцу"),
    ])


class FileForm(StyledForm, forms.ModelForm):
    class Meta:
        model = File
        fields = ["name", "folder", "size", "uploaded_at", "description",
                  "preview"]
        labels = {"name": "Имя", "folder": "Папка", "size": "Размер, байт",
                  "uploaded_at": "Дата загрузки", "description": "Описание",
                  "preview": "Изображение (PNG, JPEG, WebP до 5 МиБ)"}
        widgets = {
            "uploaded_at": forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date"},
            ),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_preview(self):
        value = self.cleaned_data.get("preview")
        if value and hasattr(value, "image"):
            if value.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Изображение больше 5 МиБ.")
            if value.image.format not in {"PNG", "JPEG", "WEBP"}:
                raise forms.ValidationError("Нужен PNG, JPEG или WebP.")
            if value.image.width * value.image.height > 20000000:
                raise forms.ValidationError("Слишком большое разрешение.")
            suffix = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
            value.name = f"{uuid4().hex}.{suffix[value.image.format]}"
        return value

    def clean_uploaded_at(self):
        value = self.cleaned_data["uploaded_at"]
        if value > date.today():
            raise forms.ValidationError("Дата загрузки не может быть будущей.")
        return value

    def clean(self):
        data = super().clean()
        folder, size = data.get("folder"), data.get("size")
        if folder and size is not None:
            used = File.objects.filter(
                folder__owner=folder.owner, archived=False,
            ).exclude(pk=self.instance.pk).aggregate(
                total=Sum("size", default=0),
            )["total"]
            if used + size > folder.owner.quota:
                raise forms.ValidationError("Недостаточно места у владельца.")
        return data


class UserForm(StyledForm, forms.ModelForm):
    class Meta:
        model = User
        fields = ["name", "quota", "email"]
        labels = {"name": "Имя", "quota": "Квота, байт", "email": "Email"}


class FolderForm(StyledForm, forms.ModelForm):
    class Meta:
        model = Folder
        fields = ["name", "owner"]
        labels = {"name": "Имя папки", "owner": "Владелец"}
