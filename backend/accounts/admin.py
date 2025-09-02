from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db.models import Q
from enterprises.models import Enterprise
from .models import User

class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'enterprise', 'get_managed_enterprises', 'is_staff', 'is_active')
    list_filter = ('role', 'enterprise', 'is_staff', 'is_active')
    
    def get_managed_enterprises(self, obj):
        return ", ".join([e.name for e in obj.managed_enterprises.all()])
    get_managed_enterprises.short_description = '管理的企业'

    def get_fieldsets(self, request, obj=None):
        if not obj:
            return self.add_fieldsets
        
        # 根据用户角色显示不同的字段
        if request.user.is_superuser:
            return (
                (None, {'fields': ('username', 'password')}),
                ('个人信息', {'fields': ('email', 'first_name', 'last_name', 'phone')}),
                ('权限', {'fields': ('role', 'enterprise', 'managed_enterprises', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
                ('重要日期', {'fields': ('last_login', 'date_joined')}),
                ('会员信息', {'fields': ('is_membership_active', 'membership_start', 'membership_end')}),
            )
        elif request.user.is_agency:
            return (
                (None, {'fields': ('username', 'password')}),
                ('个人信息', {'fields': ('email', 'first_name', 'last_name', 'phone')}),
                ('权限', {'fields': ('role', 'enterprise', 'managed_enterprises', 'is_active')}),
                ('重要日期', {'fields': ('last_login', 'date_joined')}),
                ('会员信息', {'fields': ('is_membership_active', 'membership_start', 'membership_end')}),
            )
        return super().get_fieldsets(request, obj)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs.prefetch_related('managed_enterprises')
        if request.user.is_admin:
            # 代理用户只能看到自己管理的企业的用户
            managed_enterprise_ids = request.user.managed_enterprises.values_list('id', flat=True)
            return qs.filter(
                Q(enterprise_id__in=managed_enterprise_ids) |  # 企业用户
                Q(id=request.user.id)  # 自己
            ).prefetch_related('managed_enterprises')
        return qs.filter(id=request.user.id).prefetch_related('managed_enterprises')  # 其他用户只能看到自己

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "enterprise":
            if request.user.is_superuser:
                kwargs["queryset"] = Enterprise.objects.all()
            elif request.user.is_agency:
                kwargs["queryset"] = request.user.managed_enterprises.all()
            else:
                kwargs["queryset"] = Enterprise.objects.filter(id=request.user.enterprise_id)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "managed_enterprises":
            if request.user.is_superuser:
                kwargs["queryset"] = Enterprise.objects.all()
            elif request.user.is_agency:
                kwargs["queryset"] = request.user.managed_enterprises.all()
            else:
                kwargs["queryset"] = Enterprise.objects.none()
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not change:  # 创建新用户时
            if request.user.is_agency:
                # 如果是代理用户创建的新用户，确保该用户关联到代理管理的企业
                if obj.enterprise and obj.enterprise not in request.user.managed_enterprises.all():
                    raise admin.ValidationError("您只能为您管理的企业创建用户")
                
                # 如果创建的是代理用户，设置其可管理的企业
                if obj.role == 'agency':
                    managed_enterprises = form.cleaned_data.get('managed_enterprises', [])
                    for enterprise in managed_enterprises:
                        if enterprise not in request.user.managed_enterprises.all():
                            raise admin.ValidationError("您只能分配您自己管理的企业给其他代理")
        
        super().save_model(request, obj, form, change)
        
        # 如果是编辑现有用户
        if change and request.user.is_agency:
            # 确保managed_enterprises中的企业都是当前代理可以管理的
            if 'managed_enterprises' in form.cleaned_data:
                managed_enterprises = form.cleaned_data['managed_enterprises']
                for enterprise in managed_enterprises:
                    if enterprise not in request.user.managed_enterprises.all():
                        raise admin.ValidationError("您只能分配您自己管理的企业给其他代理")

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'password1', 'password2', 'role', 'enterprise', 'managed_enterprises'),
        }),
    )
    search_fields = ('username', 'email', 'enterprise__name')
    ordering = ('username',)

admin.site.register(User, CustomUserAdmin)
