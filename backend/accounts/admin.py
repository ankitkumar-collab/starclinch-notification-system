from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from accounts.models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (("Contact", {"fields": ("phone_number",)}),)
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (("Contact", {"fields": ("phone_number",)}),)
