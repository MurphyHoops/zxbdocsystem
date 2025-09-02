from django.contrib import admin
from .models import DynamicChoice

@admin.register(DynamicChoice)
class DynamicChoiceAdmin(admin.ModelAdmin):
    list_display = ('location', 'display_value', 'stored_value', 'order', 'is_active')
    list_filter = ('location', 'is_active')
    search_fields = ('location', 'display_value', 'stored_value')
    list_editable = ('order', 'is_active')
    ordering = ('location', 'order', 'display_value') 