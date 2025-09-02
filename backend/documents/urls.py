from django.urls import path
from . import views

app_name = 'documents'

urlpatterns = [
    # 文档模板相关
    path('templates/', views.template_list, name='template_list'),
    path('templates/create/', views.template_create, name='template_create'),
    path('templates/<int:pk>/edit/', views.template_edit, name='template_edit'),
    path('templates/<int:pk>/preview/', views.template_preview, name='template_preview'),
    path('templates/<int:pk>/save/', views.template_save, name='template_save'),
    path('templates/<int:pk>/delete/', views.template_delete, name='template_delete'),
    path('validate-placeholders/', views.validate_placeholders, name='validate_placeholders'),
    
    # Category management URLs
    path('categories/', views.category_list, name='category_list'),
    path('categories/create/', views.category_create, name='category_create'),
    path('categories/<int:pk>/edit/', views.category_edit, name='category_edit'),
    path('categories/<int:pk>/delete/', views.category_delete, name='category_delete'),
] 