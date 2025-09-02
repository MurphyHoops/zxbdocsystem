# backend/enterprise_documents/models.py
from django.db import models
from django.utils import timezone
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from dateutil.relativedelta import relativedelta # pip install python-dateutil

# Import related models using strings if necessary to avoid circular imports
# from enterprises.models import Enterprise
# from documents.models import DocumentTemplate

class EnterpriseDocumentStatus(models.TextChoices):
    PENDING = 'pending', _('待处理')      # Not yet printed or initial state
    UPCOMING = 'upcoming', _('即将到期')  # Within reminder period before due date
    COMPLETED = 'completed', _('已完成')    # Printed within the required frequency period
    OVERDUE = 'overdue', _('已超期')      # Past the due date

class EnterpriseDocument(models.Model):
    """
    Tracks the relationship and status of a specific document template
    for a specific enterprise.
    """
    enterprise = models.ForeignKey(
        'enterprises.Enterprise',
        verbose_name=_('企业'),
        on_delete=models.CASCADE,
        related_name='enterprise_documents'
    )

    document_template = models.ForeignKey(
        'documents.DocumentTemplate',
        verbose_name=_('文档模板'),
        on_delete=models.CASCADE,
        related_name='enterprise_documents'
    )

    last_print_date = models.DateTimeField(
        _('上次打印时间'),
        null=True,
        blank=True
    )
    print_count = models.PositiveIntegerField(
        _('打印次数'),
        default=0
    )
    next_due_date = models.DateField(
        _('下次截止日期'),
        null=True,
        blank=True,
        db_index=True # Index for faster querying
    )
    status = models.CharField(
        _('状态'),
        max_length=20,
        choices=EnterpriseDocumentStatus.choices,
        default=EnterpriseDocumentStatus.PENDING,
        db_index=True # Index for faster querying
    )
    # Store temporary placeholder values for a specific print instance
    placeholder_override_values = models.JSONField(
        _('占位符临时值'),
        default=dict,
        blank=True,
        help_text=_('存储本次打印时用户输入的临时占位符值')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('企业文档记录')
        verbose_name_plural = verbose_name
        unique_together = ('enterprise', 'document_template')
        ordering = ['enterprise__name', 'document_template__name']

    def __str__(self):
        return f"{self.enterprise.name} - {self.document_template.name}"

    def calculate_next_due_date(self):
        """Calculates the next due date based on frequency and last print date."""
        if not self.last_print_date:
            # 如果是新创建的记录（created_at 还是 None）
            if not self.created_at:
                return timezone.now().date()
            
            # 如果从未打印过，使用创建时间作为基准
            if self.document_template.frequency_type == 'once':
                return None  # 一次性文档打印后没有下次截止日期
            else:
                # 使用创建时间作为基准
                base_date = self.created_at.date()
        else:
            base_date = self.last_print_date.date()

        freq_type = self.document_template.frequency_type
        freq_count = self.document_template.frequency_count  # 每个周期打印次数

        if freq_type == 'once':
            return None  # 一次性文档打印后没有下次截止日期
        elif freq_type == 'yearly':
            return base_date + relativedelta(years=1)
        elif freq_type == 'quarterly':
            return base_date + relativedelta(months=3)
        elif freq_type == 'monthly':
            return base_date + relativedelta(months=1)
        elif freq_type == 'daily':
            return base_date + relativedelta(days=1)
        
        return None

    def update_status(self, reminder_days=7):
        """Updates the status based on the next due date."""
        # Recalculate next due date first
        self.next_due_date = self.calculate_next_due_date()

        if not self.next_due_date:
             # If no due date (e.g., 'once' and printed), mark as completed if printed > 0
             if self.document_template.frequency_type == 'once' and self.print_count > 0:
                 self.status = EnterpriseDocumentStatus.COMPLETED
             else: # Otherwise, it's pending
                 self.status = EnterpriseDocumentStatus.PENDING
        else:
            today = timezone.now().date()
            reminder_threshold = today + timezone.timedelta(days=reminder_days)

            if self.next_due_date < today:
                self.status = EnterpriseDocumentStatus.OVERDUE
            elif today <= self.next_due_date < reminder_threshold:
                self.status = EnterpriseDocumentStatus.UPCOMING
            else:
                # If due date is in the future but not upcoming,
                # check if last print was within the required period.
                # This part is tricky without knowing the *start* of the period.
                # Simplified: Assume if due date is far future, it's currently 'completed'
                # A better approach might be needed based on exact requirements.
                if self.last_print_date: # Check if it was ever printed
                    # Example: If yearly, check if last print was within the last year
                    # This still needs the period concept.
                    # Let's default to PENDING if not overdue/upcoming for now.
                    # Revisit this logic if more precise "completed" state is needed.
                     self.status = EnterpriseDocumentStatus.PENDING # Needs refinement
                else:
                     self.status = EnterpriseDocumentStatus.PENDING


    def save(self, *args, **kwargs):
        self.update_status() # Update status before saving
        super().save(*args, **kwargs)