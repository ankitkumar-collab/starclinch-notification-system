"""Initial URL configuration; application routes will be added in later phases."""

from django.contrib import admin
from django.urls import path


urlpatterns = [path("admin/", admin.site.urls)]
