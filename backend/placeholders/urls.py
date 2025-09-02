from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'placeholders', views.PlaceholderViewSet)

app_name = 'placeholders'

urlpatterns = [
    path('', include(router.urls)),
] 