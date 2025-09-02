from django.contrib import admin
from .models import Placeholder

@admin.register(Placeholder)
class PlaceholderAdmin(admin.ModelAdmin):
    """占位符管理"""
    list_display = ('name', 'key', 'category', 'type', 'created_by', 'created_at')
    list_filter = ('category', 'type', 'created_at')
    search_fields = ('name', 'key', 'description')
    readonly_fields = ('created_by', 'created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        if not change:  # 只在创建新对象时设置创建者
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
