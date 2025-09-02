"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('documents/', include('documents.urls')),  # 添加documents/前缀
    path('enterprises/', include('enterprises.urls')),  # 添加enterprises/前缀
    path('payments/', include('payments.urls')),  # 添加payments/前缀
    path('placeholders/', include('placeholders.urls')),  # 添加placeholders/前缀
    path('ckeditor/', include('ckeditor_uploader.urls')),
    path('enterprise_documents/', include('enterprise_documents.urls')),  # 添加enterprise_documents/前缀
]

# 添加媒体文件和静态文件的URL配置
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
