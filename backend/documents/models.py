from django.db import models
from django.conf import settings
import re
from placeholders.models import Placeholder
from django.utils.translation import gettext_lazy as _
from django.urls import reverse
import docx
from django.core.exceptions import ValidationError
from enterprises.models import Department, Position

class DocumentTemplate(models.Model):
    """文档模板"""
    INDUSTRY_CHOICES = [
        ('finance', '金融'),
        ('technology', '科技'),
        ('education', '教育'),
        ('healthcare', '医疗'),
        ('retail', '零售'),
        ('manufacturing', '制造'),
        ('other', '其他'),
    ]

    FREQUENCY_CHOICES = [
        ('once', '一次性'),
        ('yearly', '每年'),
        ('quarterly', '每季'),
        ('monthly', '每月'),
        ('daily', '每日'),
    ]

    name = models.CharField('模板名称', max_length=100)
    description = models.TextField('描述', blank=True)
    file = models.FileField('模板文件', upload_to='templates/')
    content = models.TextField('文档内容', blank=True)
    industry = models.CharField('适用行业', max_length=50, choices=INDUSTRY_CHOICES, blank=True)
    department_ids = models.CharField('适用部门ID', max_length=200, blank=True,
                                   help_text='逗号分隔的部门ID')
    position_ids = models.CharField('适用职位ID', max_length=200, blank=True,
                                  help_text='逗号分隔的职位ID')
    placeholder_keys = models.TextField('占位符列表', blank=True,
                                     help_text='逗号分隔的占位符key列表')
    is_active = models.BooleanField('是否启用', default=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建者',
        on_delete=models.CASCADE
    )
    categories = models.ManyToManyField(
        'DocumentCategory',
        through='DocumentCategoryRelation',
        verbose_name='所属分类',
        related_name='documents',
        blank=True
    )

    # 新增使用频次相关字段
    frequency_type = models.CharField('频次类型', max_length=20, choices=FREQUENCY_CHOICES, default='once')
    frequency_count = models.IntegerField('频次次数', default=1)

    class Meta:
        verbose_name = '文档模板'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('documents:template_edit', args=[self.pk])

    def get_edit_url(self):
        return reverse('documents:template_edit', args=[self.pk])

    @property
    def departments(self):
        """获取部门列表"""
        if not self.department_ids:
            return Department.objects.none()
        ids = [int(id) for id in self.department_ids.split(',') if id]
        return Department.objects.filter(id__in=ids)

    @property
    def positions(self):
        """获取职位列表"""
        if not self.position_ids:
            return Position.objects.none()
        ids = [int(id) for id in self.position_ids.split(',') if id]
        return Position.objects.filter(id__in=ids)

    @property
    def placeholders(self):
        """获取占位符列表"""
        if not self.placeholder_keys:
            return Placeholder.objects.none()
        keys = [key for key in self.placeholder_keys.split(',') if key]
        return Placeholder.objects.filter(key__in=keys)

    def clean(self):
        """验证文档模板"""
        if self.file:
            try:
                # 解析文档中的占位符
                doc = docx.Document(self.file)
                content = '\n'.join([paragraph.text for paragraph in doc.paragraphs])
                pattern = r'\{\{([^}]+)\}\}'
                doc_placeholders = set(re.findall(pattern, content))
                
                # 获取选择的占位符
                selected_placeholders = set(
                    filter(None, self.placeholder_keys.split(','))
                ) if self.placeholder_keys else set()
                
                # 验证选择的占位符是否都在文档中
                missing_in_doc = selected_placeholders - doc_placeholders
                if missing_in_doc:
                    raise ValidationError(
                        f'以下选择的占位符在文档中未找到: {", ".join(missing_in_doc)}'
                    )
                
                # 验证文档中的占位符是否都已定义
                undefined_placeholders = doc_placeholders - set(
                    Placeholder.objects.values_list('key', flat=True)
                )
                if undefined_placeholders:
                    raise ValidationError(
                        f'以下占位符未在系统中定义: {", ".join(undefined_placeholders)}'
                    )
                    
            except Exception as e:
                raise ValidationError(f'文档验证失败: {str(e)}')

    def save(self, *args, **kwargs):
        """保存前进行验证"""
        self.clean()
        super().save(*args, **kwargs)

    def get_categories(self):
        """获取所有分类，包括父分类"""
        categories = set()
        for relation in self.category_relations.select_related('category').all():
            category = relation.category
            categories.add(category)
            categories.update(category.get_ancestors())
        return sorted(categories, key=lambda x: (x.order, x.created_at))

class DocumentCategory(models.Model):
    """文档分类"""
    name = models.CharField('分类名称', max_length=100)
    description = models.TextField('分类描述', blank=True)
    parent = models.ForeignKey('self', verbose_name='父分类', 
                             on_delete=models.CASCADE, 
                             null=True, blank=True,
                             related_name='children')
    order = models.IntegerField('排序', default=0)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建人',
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_categories'
    )
    is_active = models.BooleanField('是否启用', default=True)

    class Meta:
        verbose_name = '文档分类'
        verbose_name_plural = verbose_name
        ordering = ['order', 'created_at']

    def __str__(self):
        if self.parent:
            return f'{self.parent.name} - {self.name}'
        return self.name

    def get_ancestors(self):
        """获取所有上级分类"""
        ancestors = []
        current = self.parent
        while current:
            ancestors.append(current)
            current = current.parent
        return ancestors

    def get_descendants(self):
        """获取所有下级分类"""
        descendants = []
        for child in self.children.all():
            descendants.append(child)
            descendants.extend(child.get_descendants())
        return descendants

class DocumentCategoryRelation(models.Model):
    """文档与分类的关联"""
    document = models.ForeignKey('DocumentTemplate', verbose_name='文档模板',
                               on_delete=models.CASCADE,
                               related_name='category_relations')
    category = models.ForeignKey(DocumentCategory, verbose_name='分类',
                               on_delete=models.CASCADE,
                               related_name='document_relations')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建人',
        on_delete=models.SET_NULL,
        null=True
    )

    class Meta:
        verbose_name = '文档分类关联'
        verbose_name_plural = verbose_name
        unique_together = ('document', 'category')  # 确保一个文档在同一分类下只能出现一次

    def __str__(self):
        return f'{self.document.name} - {self.category.name}'
