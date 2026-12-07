from django.db import DatabaseError
from django.shortcuts import render


class DataMixin:
    title_page = ""
    paginate_by = 10
    extra_context = None

    def get_mixin_context(self, context, **kwargs):
        context.update(kwargs)
        context["title"] = self.title_page
        return context

    def get_context_data(self, **kwargs):
        return self.get_mixin_context(super().get_context_data(**kwargs))

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        except DatabaseError:
            return render(request, "503.html", status=503)

    def paginate_queryset(self, queryset, page_size):
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()
