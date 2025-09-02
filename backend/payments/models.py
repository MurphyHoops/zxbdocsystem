from django.db import models
from django.conf import settings

class PaymentRecord(models.Model):
    """支付记录模型"""
    PAYMENT_METHOD_CHOICES = (
        ('wechat', '微信支付'),
        ('alipay', '支付宝'),
    )
    
    PAYMENT_STATUS_CHOICES = (
        ('pending', '待支付'),
        ('success', '支付成功'),
        ('failed', '支付失败'),
        ('refunded', '已退款'),
    )

    enterprise = models.ForeignKey(
        'enterprises.Enterprise',
        verbose_name='企业',
        on_delete=models.CASCADE,
        related_name='payments'
    )
    amount = models.DecimalField('支付金额', max_digits=10, decimal_places=2)
    payment_method = models.CharField('支付方式', max_length=20, choices=PAYMENT_METHOD_CHOICES)
    payment_status = models.CharField('支付状态', max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    transaction_id = models.CharField('交易号', max_length=100, unique=True, null=True, blank=True)
    payment_time = models.DateTimeField('支付时间', null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='创建者',
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_payments'
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '支付记录'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.enterprise.name} - {self.amount}"

    def mark_as_success(self, transaction_id):
        """标记支付成功"""
        from django.utils import timezone
        self.payment_status = 'success'
        self.transaction_id = transaction_id
        self.payment_time = timezone.now()
        self.save()
        
        # 延长企业会员有效期
        days = int(self.amount / 100)  # 假设100元对应1天会员
        self.enterprise.extend_membership(days)
