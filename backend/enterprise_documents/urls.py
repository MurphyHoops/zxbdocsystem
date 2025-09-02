# backend/enterprise_documents/urls.py
from django.urls import path
from . import views

app_name = 'enterprise_documents'

urlpatterns = [
    path('templates/<int:template_id>/fill/', views.fill_document_placeholders, name='fill_placeholders'),
    path('templates/<int:template_id>/print/', views.print_document, name='print_document'),
    path('templates/<int:template_id>/confirm_print/', views.confirm_print, name='confirm_print'),
    # Add other URLs if needed, e.g., for fetching status
]