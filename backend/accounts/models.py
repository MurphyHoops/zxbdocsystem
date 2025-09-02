from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

class User(AbstractUser):
    """Custom user model that extends Django's AbstractUser."""
    ROLE_CHOICES = (
        ('admin', '管理员'),
        ('enterprise', '企业用户'),
        ('agency', '代理用户'),
    )

    role = models.CharField('用户角色', max_length=20, choices=ROLE_CHOICES, default='enterprise')
    enterprise = models.ForeignKey(
        'enterprises.Enterprise',
        verbose_name='所属企业',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='users'
    )
    managed_enterprises = models.ManyToManyField(
        'enterprises.Enterprise',
        verbose_name='管理的企业',
        blank=True,
        related_name='managing_agencies'
    )
    phone = models.CharField('手机号', max_length=11, unique=True, null=True, blank=True)
    membership_start = models.DateTimeField('会员开始时间', null=True, blank=True)
    membership_end = models.DateTimeField('会员结束时间', null=True, blank=True)
    is_membership_active = models.BooleanField('会员是否激活', default=False)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '用户'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return self.username

    @property
    def is_membership_valid(self):
        """检查会员是否有效"""
        if not self.is_membership_active:
            return False
        if not self.membership_end:
            return False
        return self.membership_end > timezone.now()

    def extend_membership(self, days):
        """延长会员有效期"""
        if not self.membership_end or self.membership_end < timezone.now():
            self.membership_end = timezone.now()
        self.membership_end += timezone.timedelta(days=days)
        self.is_membership_active = True
        if not self.membership_start:
            self.membership_start = timezone.now()
        self.save()

    @property
    def is_admin(self):
        """检查是否为管理员"""
        return self.role == 'admin'

    @property
    def is_enterprise_user(self):
        """检查是否为企业用户"""
        return self.role == 'enterprise'

    @property
    def is_agency(self):
        """检查是否为代理用户"""
        return self.role == 'agency'

    def can_manage_enterprise(self, enterprise):
        """检查是否可以管理指定企业"""
        if self.is_superuser:
            return True
        if self.is_agency:
            return self.managed_enterprises.filter(id=enterprise.id).exists()
        return False
