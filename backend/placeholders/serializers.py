from rest_framework import serializers
from .models import Placeholder

class PlaceholderSerializer(serializers.ModelSerializer):
    """占位符序列化器"""
    class Meta:
        model = Placeholder
        fields = ['id', 'name', 'key', 'description', 'default_value', 'category', 
                 'created_by', 'created_at', 'updated_at']
        read_only_fields = ['created_by', 'created_at', 'updated_at'] 