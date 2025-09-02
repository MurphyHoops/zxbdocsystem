from django.urls import path
from django.contrib.auth import views as auth_views
from django.contrib.auth.views import LogoutView
from . import views

app_name = 'enterprises'

urlpatterns = [
    # 企业管理相关URL
    path('', views.enterprise_list, name='list'),
    path('<int:pk>/', views.enterprise_detail, name='detail'),
    path('<int:enterprise_id>/users/create/', views.create_enterprise_user, name='create_user'),
    path('<int:enterprise_id>/membership/', views.manage_membership, name='manage_membership'),
    
    # 认证相关URL
    path('login/', views.EnterpriseLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(next_page='enterprises:login'), name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('check-user/', views.check_enterprise_user, name='check_user'),
    path('detail/', views.enterprise_detail, name='enterprise_detail'),
    
    # 占位符相关URL
    path('save_placeholder/', views.save_placeholder, name='save_placeholder'),
    path('upload_placeholder_image/', views.upload_placeholder_image, name='upload_placeholder_image'),
    
    # 密码重置相关URL
    path('password_reset/', auth_views.PasswordResetView.as_view(
        template_name='registration/enterprise_password_reset_form.html',
        email_template_name='registration/enterprise_password_reset_email.html',
        success_url='/enterprises/password_reset/done/'
    ), name='password_reset'),
    
    path('password_reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='registration/enterprise_password_reset_done.html'
    ), name='password_reset_done'),
    
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='registration/enterprise_password_reset_confirm.html',
        success_url='/enterprises/reset/done/'
    ), name='password_reset_confirm'),
    
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='registration/enterprise_password_reset_complete.html'
    ), name='password_reset_complete'),
] 