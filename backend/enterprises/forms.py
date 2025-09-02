from django import forms
from .models import Enterprise

class EnterpriseForm(forms.ModelForm):
    """企业信息表单"""
    class Meta:
        model = Enterprise
        fields = [
            # 基本信息
            'name', 'address', 'contact', 'phone',
            # 法人信息
            'legal_representative', 'legal_representative_phone', 'business_license',
            # 管理层信息
            'general_manager', 'general_manager_phone',
            'deputy_manager', 'deputy_manager_phone',
            # 部门主管信息
            'safety_director', 'safety_director_phone',
            'vehicle_director', 'vehicle_director_phone',
            'health_director', 'health_director_phone',
            'admin_director', 'admin_director_phone',
            'finance_director', 'finance_director_phone',
            # 安全员信息
            'safety_officer', 'safety_officer_phone', 'safety_officer_cert'
        ]
        widgets = {
            # 基本信息
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
            'contact': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            # 法人信息
            'legal_representative': forms.TextInput(attrs={'class': 'form-control'}),
            'legal_representative_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'business_license': forms.FileInput(attrs={'class': 'form-control'}),
            # 管理层信息
            'general_manager': forms.TextInput(attrs={'class': 'form-control'}),
            'general_manager_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'deputy_manager': forms.TextInput(attrs={'class': 'form-control'}),
            'deputy_manager_phone': forms.TextInput(attrs={'class': 'form-control'}),
            # 部门主管信息
            'safety_director': forms.TextInput(attrs={'class': 'form-control'}),
            'safety_director_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'vehicle_director': forms.TextInput(attrs={'class': 'form-control'}),
            'vehicle_director_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'health_director': forms.TextInput(attrs={'class': 'form-control'}),
            'health_director_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'admin_director': forms.TextInput(attrs={'class': 'form-control'}),
            'admin_director_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'finance_director': forms.TextInput(attrs={'class': 'form-control'}),
            'finance_director_phone': forms.TextInput(attrs={'class': 'form-control'}),
            # 安全员信息
            'safety_officer': forms.TextInput(attrs={'class': 'form-control'}),
            'safety_officer_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'safety_officer_cert': forms.FileInput(attrs={'class': 'form-control'})
        } 