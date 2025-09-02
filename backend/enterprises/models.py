from django.db import models
from django.utils import timezone
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from functools import partial # 导入 partial

User = get_user_model()

def enterprise_file_path(instance, filename, filetype):
    """生成企业文件的上传路径，格式为：enterprise/{企业ID}/{文件类型}/{文件名}"""
    # 获取文件扩展名
    ext = filename.split('.')[-1]
    # 生成新的文件名，使用时间戳确保唯一性
    new_filename = f"{timezone.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
    # 返回完整的路径
    return f'enterprise/{instance.id}/{filetype}/{new_filename}'

class Department(models.Model):
    """部门模型"""
    name = models.CharField('部门名称', max_length=100)
    description = models.TextField('部门描述', blank=True)
    parent = models.ForeignKey(
        'self',
        verbose_name='上级部门',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建者',
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_departments'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '部门'
        verbose_name_plural = '部门'
        ordering = ['name']

    def __str__(self):
        return self.name

class Enterprise(models.Model):
    """企业模型"""
    name = models.CharField('企业名称', max_length=200)
    code = models.CharField('企业代码', max_length=50, unique=True, null=True, blank=True)
    address = models.CharField('企业地址', max_length=200, blank=True)
    contact = models.CharField('联系人', max_length=50, blank=True)
    phone = models.CharField('联系电话', max_length=20, blank=True)
    email = models.EmailField('电子邮箱', blank=True)

    accessible_categories = models.ManyToManyField(
        'documents.DocumentCategory', # Use string reference to avoid circular import
        verbose_name='可访问的文档分类',
        related_name='accessible_by_enterprises',
        blank=True, # Allow enterprises to have no categories assigned initially
        help_text='选择该企业用户可以访问的文档分类'
    )
    
    # 企业基本信息
    legal_representative = models.CharField('法人代表', max_length=50, blank=True)
    legal_representative_phone = models.CharField('法人代表电话', max_length=20, blank=True)
    business_license = models.ImageField(
        '营业执照', 
        # 使用 partial 来预设 filetype 参数
        upload_to=partial(enterprise_file_path, filetype='business_licenses'), 
        null=True, 
        blank=True
    )
    # 管理层信息
    general_manager = models.CharField('总经理', max_length=50, blank=True)
    general_manager_phone = models.CharField('总经理电话', max_length=20, blank=True)
    deputy_manager = models.CharField('副总经理', max_length=50, blank=True)
    deputy_manager_phone = models.CharField('副总经理电话', max_length=20, blank=True)
    
    # 部门主管信息
    safety_director = models.CharField('安全科长', max_length=50, blank=True)
    safety_director_phone = models.CharField('安全科长电话', max_length=20, blank=True)
    vehicle_director = models.CharField('车管科长', max_length=50, blank=True)
    vehicle_director_phone = models.CharField('车管科长电话', max_length=20, blank=True)
    health_director = models.CharField('职业健康环保科长', max_length=50, blank=True)
    health_director_phone = models.CharField('职业健康环保科长电话', max_length=20, blank=True)
    admin_director = models.CharField('行政办主任', max_length=50, blank=True)
    admin_director_phone = models.CharField('行政办主任电话', max_length=20, blank=True)
    finance_director = models.CharField('财务科长', max_length=50, blank=True)
    finance_director_phone = models.CharField('财务科长电话', max_length=20, blank=True)
    
    # 安全员信息
    safety_officer = models.CharField('安全员', max_length=50, blank=True)
    safety_officer_phone = models.CharField('安全员电话', max_length=20, blank=True)
    safety_officer_cert = models.ImageField(
        '安全员证书', 
        # 使用 partial 来预设 filetype 参数
        upload_to=partial(enterprise_file_path, filetype='safety_certs'), 
        null=True, 
        blank=True
    )
    # 系统相关字段
    is_active = models.BooleanField('是否启用', default=True)
    is_member = models.BooleanField('是否为会员', default=False)
    member_since = models.DateTimeField('成为会员时间', null=True, blank=True)
    member_until = models.DateTimeField('会员有效期至', null=True, blank=True)
    departments = models.ManyToManyField(
        Department,
        verbose_name='部门',
        related_name='enterprises'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建者',
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_enterprises'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '企业'
        verbose_name_plural = '企业'
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def is_member_valid(self):
        """检查会员是否有效"""
        if not self.is_member:
            return False
        if not self.member_until:
            return False
        return self.member_until > timezone.now()

    def extend_membership(self, days):
        """延长会员有效期"""
        if not self.member_until or self.member_until < timezone.now():
            self.member_until = timezone.now()
        self.member_until += timezone.timedelta(days=days)
        self.is_member = True
        if not self.member_since:
            self.member_since = timezone.now()
        self.save()

class Position(models.Model):
    """职位模型"""
    name = models.CharField('职位名称', max_length=100)
    description = models.TextField('职位描述', blank=True)
    is_active = models.BooleanField('是否启用', default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建者',
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_positions'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '职位'
        verbose_name_plural = verbose_name
        ordering = ['name']

    def __str__(self):
        return self.name

class EnterprisePlaceholderValue(models.Model):
    """企业占位符值模型，用于存储企业特定的占位符值"""
    TYPE_CHOICES = (
        ('text', '文本'),
        ('date', '时间'),
        ('number', '数字'),
        ('image', '图片'),
    )
    
    enterprise = models.ForeignKey('Enterprise', on_delete=models.CASCADE, verbose_name='企业')
    placeholder = models.CharField(max_length=100, verbose_name='占位符')
    value = models.TextField(verbose_name='值')
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='text', verbose_name='数据类型')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        verbose_name = '企业占位符值'
        verbose_name_plural = '企业占位符值'
        unique_together = ('enterprise', 'placeholder')
        ordering = ['enterprise', 'placeholder']

    def __str__(self):
        return f"{self.enterprise.name} - {self.placeholder}: {self.value[:50]}"

    def clean(self):
        """验证占位符值的格式"""
        if not self.value:
            raise ValidationError(_('占位符值不能为空'))
        
        # 根据占位符类型验证值的格式
        try:
            if self.type == 'number':
                float(self.value)  # 尝试转换为数字
            elif self.type == 'date':
                from datetime import datetime
                datetime.strptime(self.value, '%Y-%m-%d')  # 验证日期格式
            elif self.type == 'image':
                # 图片类型的值应该是一个有效的URL或文件路径
                if not self.value.startswith(('/media/', 'http://', 'https://')):
                    raise ValidationError(_('无效的图片路径'))
        except (ValueError, ValidationError):
            raise ValidationError(_(f'无效的{self.type}格式'))
