from django.contrib import admin
from .models import PaymentRecord

@admin.register(PaymentRecord)
class PaymentRecordAdmin(admin.ModelAdmin):
    list_display = ('enterprise', 'amount', 'payment_method', 'payment_status', 'payment_time', 'created_at')
    list_filter = ('payment_method', 'payment_status', 'created_at')
    search_fields = ('enterprise__name', 'transaction_id')
    ordering = ('-created_at',)

    fieldsets = (
        ('支付信息', {'fields': ('enterprise', 'amount', 'payment_method', 'payment_status', 'transaction_id', 'payment_time')}),
        ('其他信息', {'fields': ('created_by', 'created_at', 'updated_at')}),
    )

    readonly_fields = ('created_at', 'updated_at')
