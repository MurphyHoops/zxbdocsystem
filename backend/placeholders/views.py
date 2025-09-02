from django.shortcuts import render
from rest_framework import viewsets, permissions
from .models import Placeholder
from .serializers import PlaceholderSerializer

# Create your views here.

class PlaceholderViewSet(viewsets.ModelViewSet):
    """占位符视图集"""
    queryset = Placeholder.objects.all()
    serializer_class = PlaceholderSerializer
    permission_classes = [permissions.IsAuthenticated]
    search_fields = ['name', 'key', 'description', 'category']
    ordering_fields = ['name', 'category', 'created_at']

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
