from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.static import serve
from django.contrib.auth.decorators import login_required

urlpatterns = [
    path('admin/', admin.site.urls),
    path('documents/', include('documents.urls')),
    path('enterprises/', include('enterprises.urls')),
    path('enterprise_documents/', include('enterprise_documents.urls')),
    path('placeholders/', include('placeholders.urls')),
]

# 添加媒体文件服务
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # 生产环境下使用受保护的媒体文件服务
    urlpatterns += [
        path('media/preview/<path:path>', login_required(serve), {
            'document_root': settings.MEDIA_ROOT + '/preview'
        }),
        path('media/<path:path>', serve, {
            'document_root': settings.MEDIA_ROOT
        }),
    ] 