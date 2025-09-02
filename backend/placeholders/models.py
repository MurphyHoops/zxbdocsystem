from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
import re

class PlaceholderType(models.TextChoices):
    """占位符类型"""
    TEXT = 'text', '文本'
    IMAGE = 'image', '图片'
    DATE = 'date', '日期'
    NUMBER = 'number', '数字'

class Placeholder(models.Model):
    """占位符模型"""
    name = models.CharField('占位符名称', max_length=100)
    key = models.CharField('占位符键名', max_length=100, unique=True, help_text='在文档中使用的实际键名，如 {{company_name}}')
    description = models.TextField('占位符描述', blank=True)
    type = models.CharField('占位符类型', max_length=20, choices=PlaceholderType.choices, default=PlaceholderType.TEXT)
    category = models.CharField('分类', max_length=100, help_text='用于对占位符进行分类展示')
    default_value = models.CharField('默认值', max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建者',
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_placeholders'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '占位符'
        verbose_name_plural = verbose_name
        ordering = ['category', 'name']

    def __str__(self):
        return f'{self.category} - {self.name}'

    @staticmethod
    def validate_document_placeholders(content, selected_keys=None):
        """验证文档中的占位符
        
        Args:
            content: 文档内容
            selected_keys: 选择的占位符键名列表，如果提供则验证文档中的占位符是否都在选择列表中
            
        Returns:
            tuple: (is_valid, message, found_placeholders)
        """
        pattern = r'\{\{([^}]+)\}\}'
        found_placeholders = set(re.findall(pattern, content))
        
        if selected_keys:
            selected_placeholders = set(filter(None, selected_keys))
            # 验证选择的占位符是否都在文档中
            missing_in_doc = selected_placeholders - found_placeholders
            if missing_in_doc:
                return False, f'以下选择的占位符在文档中未找到: {", ".join(missing_in_doc)}', found_placeholders
        
        # 验证所有占位符是否在系统中已定义
        undefined_placeholders = [
            key for key in found_placeholders 
            if not Placeholder.objects.filter(key=key).exists()
        ]
        if undefined_placeholders:
            return False, f'以下占位符未在系统中定义: {", ".join(undefined_placeholders)}', found_placeholders
            
        return True, '占位符验证通过', found_placeholders

    def clean(self):
        """验证占位符值的格式"""
        if self.default_value:
            if self.type == PlaceholderType.NUMBER:
                try:
                    float(self.default_value)
                except ValueError:
                    raise ValidationError(f'默认值必须是数字')
            elif self.type == PlaceholderType.DATE:
                # TODO: 添加日期格式验证
                pass
