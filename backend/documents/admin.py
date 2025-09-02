from django.contrib import admin
from django.contrib.admin.widgets import FilteredSelectMultiple
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from django.urls import reverse
from django.shortcuts import redirect
from django.db.models import Q

from .models import DocumentTemplate, DocumentCategory, DocumentCategoryRelation

User = get_user_model()

class DocumentTemplateAdminForm(forms.ModelForm):
    class Meta:
        model = DocumentTemplate
        fields = '__all__'
        widgets = {
            'departments': FilteredSelectMultiple('部门', False),
            'positions': FilteredSelectMultiple('职位', False),
            'placeholders': FilteredSelectMultiple('占位符', False),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['positions'].queryset = User.objects.filter(is_staff=True)

@admin.register(DocumentCategory)
class DocumentCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'order', 'is_active', 'created_at', 'created_by')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'description')
    ordering = ('order', 'created_at')
    raw_id_fields = ('created_by',)
    autocomplete_fields = ('parent',)
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "parent":
            # 排除当前分类，防止自己选择自己作为父分类
            if request.resolver_match.kwargs.get('object_id'):
                kwargs["queryset"] = DocumentCategory.objects.exclude(
                    id=request.resolver_match.kwargs['object_id']
                )
            # 只显示激活的分类
            kwargs["queryset"] = DocumentCategory.objects.filter(is_active=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        if not change:  # 如果是新建
            obj.created_by = request.user
        obj.save()

@admin.register(DocumentTemplate)
class DocumentTemplateAdmin(admin.ModelAdmin):
    form = DocumentTemplateAdminForm
    list_display = ('name', 'industry', 'is_active', 'created_at', 'created_by')
    list_filter = ('is_active', 'industry', 'created_at')
    search_fields = ('name', 'description')
    raw_id_fields = ('created_by',)
    readonly_fields = ['created_by', 'created_at', 'updated_at']
    date_hierarchy = 'created_at'

    def save_model(self, request, obj, form, change):
        if not change:  # 只在创建新对象时设置创建者
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser:
            return qs.filter(positions=request.user)
        return qs

    def add_view(self, request, form_url='', extra_context=None):
        """重定向添加视图到自定义的创建页面"""
        return redirect('documents:template_create')

    def changelist_view(self, request, extra_context=None):
        """重定向列表视图到自定义的模板列表页面"""
        return redirect('documents:template_list')

    class Media:
        css = {
            'all': ('admin/css/widgets.css',)
        }
        js = ('admin/js/jquery.init.js', 'admin/js/core.js')

@admin.register(DocumentCategoryRelation)
class DocumentCategoryRelationAdmin(admin.ModelAdmin):
    list_display = ('document', 'category', 'created_at', 'created_by')
    list_filter = ('created_at',)
    raw_id_fields = ('created_by',)
    autocomplete_fields = ('document', 'category')
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "document":
            kwargs["queryset"] = DocumentTemplate.objects.filter(is_active=True)
        elif db_field.name == "category":
            kwargs["queryset"] = DocumentCategory.objects.filter(is_active=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        if not change:  # 如果是新建
            obj.created_by = request.user
        obj.save()
