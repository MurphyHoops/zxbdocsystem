from django.contrib import admin
from django.utils.html import format_html
from django.db.models import Q
from .models import Enterprise, Department, Position, EnterprisePlaceholderValue

@admin.register(Enterprise)
class EnterpriseAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'contact', 'phone', 'email', 'is_active', 'is_member', 'membership_status', 'created_at')
    list_filter = ('is_active', 'is_member', 'created_at')
    search_fields = ('name', 'code', 'contact', 'phone', 'email')
    readonly_fields = ('created_at', 'updated_at', 'created_by')
    filter_horizontal = ('departments',)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        # 超级用户可以看到所有企业
        if request.user.is_superuser:
            return qs
        # 管理员（role='admin'）可以看到所有企业
        if request.user.is_admin:
            return qs.filter(
                Q(id__in=request.user.managed_enterprises.values_list('id', flat=True)) |
                Q(managing_agencies=request.user)
            ).distinct()
        # 企业用户只能看到自己的企业
        return qs.filter(id=request.user.enterprise_id)

    def has_change_permission(self, request, obj=None):
        if not obj:
            return True
        # 超级用户和管理员有所有权限
        if request.user.is_superuser or request.user.is_admin:
            return True
        # 代理用户只能修改其管理的企业
        if request.user.is_agency:
            return obj.id in request.user.managed_enterprises.values_list('id', flat=True)
        # 企业用户只能修改自己的企业
        return obj.id == request.user.enterprise_id

    def has_delete_permission(self, request, obj=None):
        if not obj:
            return True
        # 只有超级用户和管理员可以删除企业
        if request.user.is_superuser or request.user.is_admin:
            return True
        # 代理用户只能删除其管理的企业
        if request.user.is_agency:
            return obj.id in request.user.managed_enterprises.values_list('id', flat=True)
        # 企业用户不能删除企业
        return False

    def has_add_permission(self, request):
        # 只有超级用户、管理员和代理用户可以添加企业
        return request.user.is_superuser or request.user.is_admin or request.user.is_agency

    def membership_status(self, obj):
        if obj.is_member_valid:
            return format_html('<span style="color: green;">有效期至 {}</span>', obj.member_until.strftime('%Y-%m-%d'))
        return format_html('<span style="color: red;">已过期</span>')
    membership_status.short_description = '会员状态'

    def save_model(self, request, obj, form, change):
        if not change:  # 如果是新建对象
            obj.created_by = request.user
        
        # 检查权限
        if not request.user.is_superuser and not request.user.is_admin:
            if request.user.is_agency:
                # 确保代理用户只能创建/修改其管理范围内的企业
                if not request.user.managed_enterprises.filter(id=obj.id).exists():
                    raise PermissionError("您没有权限操作此企业")
            else:
                # 企业用户不能创建/修改企业
                raise PermissionError("您没有权限操作企业")
        
        obj.save()

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if not request.user.is_superuser and not request.user.is_admin:
            if 'managing_agencies' in form.base_fields:
                if request.user.is_agency:
                    # 代理用户只能选择自己管理的企业
                    form.base_fields['managing_agencies'].queryset = request.user.managed_enterprises.all()
                else:
                    # 企业用户不能选择管理企业
                    form.base_fields['managing_agencies'].widget.attrs['disabled'] = True
        return form

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'created_by', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('name', 'description')
    readonly_fields = ('created_at', 'updated_at', 'created_by')

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        elif request.user.is_agency:
            return qs.filter(enterprise__in=request.user.managed_enterprises.all())
        else:
            return qs.filter(enterprise=request.user.enterprise)

    def has_change_permission(self, request, obj=None):
        if not obj:
            return True
        if request.user.is_superuser:
            return True
        elif request.user.is_agency:
            return request.user.managed_enterprises.filter(id=obj.enterprise.id).exists()
        else:
            return obj.enterprise == request.user.enterprise

    def has_delete_permission(self, request, obj=None):
        if not obj:
            return True
        if request.user.is_superuser:
            return True
        elif request.user.is_agency:
            return request.user.managed_enterprises.filter(id=obj.enterprise.id).exists()
        else:
            return False

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
            if not request.user.is_superuser and request.user.is_agency:
                if not request.user.managed_enterprises.filter(id=obj.enterprise.id).exists():
                    raise PermissionError("您没有权限在此企业创建部门")
        obj.save()

@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'created_by', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'description')
    readonly_fields = ('created_at', 'updated_at', 'created_by')

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        elif request.user.is_agency:
            return qs.filter(enterprise__in=request.user.managed_enterprises.all())
        else:
            return qs.filter(enterprise=request.user.enterprise)

    def has_change_permission(self, request, obj=None):
        if not obj:
            return True
        if request.user.is_superuser:
            return True
        elif request.user.is_agency:
            return request.user.managed_enterprises.filter(id=obj.enterprise.id).exists()
        else:
            return obj.enterprise == request.user.enterprise

    def has_delete_permission(self, request, obj=None):
        if not obj:
            return True
        if request.user.is_superuser:
            return True
        elif request.user.is_agency:
            return request.user.managed_enterprises.filter(id=obj.enterprise.id).exists()
        else:
            return False

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
            if not request.user.is_superuser and request.user.is_agency:
                if not request.user.managed_enterprises.filter(id=obj.enterprise.id).exists():
                    raise PermissionError("您没有权限在此企业创建职位")
        obj.save()

@admin.register(EnterprisePlaceholderValue)
class EnterprisePlaceholderValueAdmin(admin.ModelAdmin):
    list_display = ('enterprise', 'placeholder', 'value', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('enterprise__name', 'placeholder__name', 'value')
    readonly_fields = ('created_at', 'updated_at')
