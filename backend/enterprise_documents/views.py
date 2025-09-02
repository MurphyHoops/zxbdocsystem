# backend/enterprise_documents/views.py
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse, Http404, FileResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.core.files.storage import default_storage
from django.db import transaction
import json
import io
import os
import re
import tempfile
import pythoncom
from docx import Document
from docx2pdf import convert # Make sure python-docx and docx2pdf are installed
from django.core.cache import cache
import hashlib
import logging
import shutil
import docx
from docx.shared import Pt, Inches
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from django.conf import settings # Import settings
from datetime import datetime
from pathlib import Path

from .models import EnterpriseDocument, EnterpriseDocumentStatus
from documents.models import DocumentTemplate, DocumentCategory
from enterprises.models import Enterprise, EnterprisePlaceholderValue
from placeholders.models import Placeholder

logger = logging.getLogger(__name__)

def replace_placeholders_in_docx(doc_or_path, placeholder_values):
    """
    在Word文档中替换占位符
    
    Args:
        doc_or_path: docx.Document对象或文档路径
        placeholder_values: 占位符值字典，格式为 {'placeholder': 'value'}
    
    Returns:
        如果输入是路径，返回处理后的文件路径；如果输入是Document对象，返回None
    """
    # 如果输入是路径，创建Document对象
    if isinstance(doc_or_path, str):
        temp_dir = tempfile.mkdtemp()
        temp_docx = os.path.join(temp_dir, 'filled_template.docx')
        doc = Document(doc_or_path)
    else:
        doc = doc_or_path
        temp_docx = None

    try:
        # 替换段落中的占位符
        for paragraph in doc.paragraphs:
            for run in paragraph.runs:
                for key, value in placeholder_values.items():
                    placeholder = f'{{{{{key}}}}}' if '{{' not in key else key
                    if placeholder in run.text:
                        if isinstance(value, str) and value.startswith('/media/') and any(ext in value.lower() for ext in ['.jpg', '.jpeg', '.png', '.gif']):
                            # 处理图片占位符
                            run.text = run.text.replace(placeholder, '')
                            try:
                                image_path = os.path.join(settings.MEDIA_ROOT, value.lstrip('/media/'))
                                if os.path.exists(image_path):
                                    run.add_picture(image_path, width=docx.shared.Inches(2))
                            except Exception as e:
                                logger.error(f"Error adding image {value}: {str(e)}")
                                run.text = f"[图片加载失败: {value}]"
                        else:
                            # 处理文本占位符
                            run.text = run.text.replace(placeholder, str(value) if value is not None else '')

        # 替换表格中的占位符
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            for key, value in placeholder_values.items():
                                placeholder = f'{{{{{key}}}}}' if '{{' not in key else key
                                if placeholder in run.text:
                                    if isinstance(value, str) and value.startswith('/media/') and any(ext in value.lower() for ext in ['.jpg', '.jpeg', '.png', '.gif']):
                                        # 处理图片占位符
                                        run.text = run.text.replace(placeholder, '')
                                        try:
                                            image_path = os.path.join(settings.MEDIA_ROOT, value.lstrip('/media/'))
                                            if os.path.exists(image_path):
                                                run.add_picture(image_path, width=docx.shared.Inches(2))
                                        except Exception as e:
                                            logger.error(f"Error adding image {value}: {str(e)}")
                                            run.text = f"[图片加载失败: {value}]"
                                    else:
                                        # 处理文本占位符
                                        run.text = run.text.replace(placeholder, str(value) if value is not None else '')

        # 替换页眉中的占位符
        for section in doc.sections:
            for header in section.header.paragraphs:
                for run in header.runs:
                    for key, value in placeholder_values.items():
                        placeholder = f'{{{{{key}}}}}' if '{{' not in key else key
                        if placeholder in run.text:
                            run.text = run.text.replace(placeholder, str(value) if value is not None else '')

        # 替换页脚中的占位符
        for section in doc.sections:
            for footer in section.footer.paragraphs:
                for run in footer.runs:
                    for key, value in placeholder_values.items():
                        placeholder = f'{{{{{key}}}}}' if '{{' not in key else key
                        if placeholder in run.text:
                            run.text = run.text.replace(placeholder, str(value) if value is not None else '')

        # 如果是文件路径输入，保存处理后的文件
        if temp_docx:
            doc.save(temp_docx)
            return temp_docx
        return None

    except Exception as e:
        logger.error(f"替换占位符时出错: {str(e)}")
        if temp_docx and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        raise

def get_accessible_category_ids(enterprise):
    """递归获取企业可访问的所有分类ID（包括子分类）"""
    # 获取企业直接可访问的分类ID
    direct_accessible_category_ids = set(enterprise.accessible_categories.values_list('id', flat=True))
    
    # 获取所有分类
    all_categories = DocumentCategory.objects.all()
    
    # 创建分类的父子关系字典
    category_children = {}
    for category in all_categories:
        if category.parent_id not in category_children:
            category_children[category.parent_id] = set()
        category_children[category.parent_id].add(category.id)
    
    # 递归获取所有子分类ID
    def get_all_child_ids(parent_id):
        child_ids = set()
        if parent_id in category_children:
            for child_id in category_children[parent_id]:
                child_ids.add(child_id)
                child_ids.update(get_all_child_ids(child_id))
        return child_ids
    
    # 获取所有可访问的分类ID（包括子分类）
    accessible_category_ids = set()
    for category_id in direct_accessible_category_ids:
        accessible_category_ids.add(category_id)
        accessible_category_ids.update(get_all_child_ids(category_id))
    
    return accessible_category_ids

@login_required
@require_http_methods(["GET", "POST"])
def fill_document_placeholders(request, template_id):
    """
    GET: Renders a form for filling placeholder values.
    POST: Saves the temporary placeholder values.
    """
    template = get_object_or_404(DocumentTemplate, pk=template_id, is_active=True)
    enterprise = request.user.enterprise
    if not enterprise:
        return JsonResponse({'status': 'error', 'message': '用户未关联企业'}, status=403)

    # 获取企业可访问的所有分类ID（包括子分类）
    accessible_category_ids = get_accessible_category_ids(enterprise)
    
    # 检查企业是否有权限访问此模板
    if not template.categories.filter(id__in=accessible_category_ids).exists():
         return JsonResponse({'status': 'error', 'message': '无权访问此模板'}, status=403)

    enterprise_doc, created = EnterpriseDocument.objects.get_or_create(
        enterprise=enterprise,
        document_template=template
    )

    # Get required placeholders
    placeholder_keys = template.placeholder_keys.split(',') if template.placeholder_keys else []
    placeholders = Placeholder.objects.filter(key__in=placeholder_keys)

    if request.method == 'POST':
        try:
            override_values = {}
            for placeholder in placeholders:
                # Use placeholder.key as the name in the form
                value = request.POST.get(placeholder.key)
                if value is not None: # Store even if empty string, but not if missing
                    override_values[placeholder.key] = value

            enterprise_doc.placeholder_override_values = override_values
            enterprise_doc.save() # Save will also update status

            preview_url = reverse('enterprise_documents:print_document', args=[template_id]) # Use the correct URL name
            return JsonResponse({
                'status': 'success',
                'message': '信息已保存',
                'preview_url': preview_url
            })
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': f'保存失败: {str(e)}'}, status=500)

    # --- GET Request Logic ---
    # Prepare context for the form
    form_fields = []
    enterprise_data = enterprise.__dict__ # Get enterprise fields as dict
    persistent_values = {
        pv.placeholder.key: pv.value
        for pv in EnterprisePlaceholderValue.objects.filter(enterprise=enterprise, placeholder__in=placeholders)
    }
    current_override_values = enterprise_doc.placeholder_override_values or {}

    for placeholder in placeholders:
        # Determine the value hierarchy: override -> persistent -> enterprise field -> default
        value = current_override_values.get(placeholder.key,
                persistent_values.get(placeholder.key,
                enterprise_data.get(placeholder.key, # Assumes key matches field name
                placeholder.default_value)))

        form_fields.append({
            'key': placeholder.key,
            'name': placeholder.name,
            'description': placeholder.description,
            'type': placeholder.type, # To render appropriate input type
            'value': value or '', # Ensure value is not None
        })

    context = {
        'template': template,
        'form_fields': form_fields,
    }
    # Render only the form part for AJAX loading
    return render(request, 'enterprise_documents/fill_form_inner.html', context)

@login_required
@require_http_methods(["GET", "POST"])
def print_document(request, template_id):
    """重定向到统一的预览页面"""
    # 获取占位符数据

    #TODO 增加企业验证


    placeholder_data = request.GET.get('data', '{}')
    
    # 构建预览URL
    preview_url = reverse('documents:template_preview', args=[template_id])
    if placeholder_data != '{}':
        preview_url += f'?data={placeholder_data}'
    
    return redirect(preview_url)

@login_required
@require_http_methods(["POST"])
def confirm_print(request, template_id):
    """确认打印并创建打印记录"""
    template = get_object_or_404(DocumentTemplate, pk=template_id, is_active=True)
    enterprise = request.user.enterprise
    
    if not enterprise:
        return JsonResponse({'status': 'error', 'message': '用户未关联企业'}, status=403)

    # 获取企业可访问的所有分类ID（包括子分类）
    accessible_category_ids = get_accessible_category_ids(enterprise)
    
    # 检查企业是否有权限访问此模板
    if not template.categories.filter(id__in=accessible_category_ids).exists():
        return JsonResponse({'status': 'error', 'message': '无权访问此模板'}, status=403)
    
    try:
        # 创建或更新打印记录
        enterprise_doc, created = EnterpriseDocument.objects.get_or_create(
            enterprise=enterprise,
            document_template=template,
            defaults={
                'last_print_date': timezone.now(),
                'print_count': 1,
                'status': EnterpriseDocumentStatus.COMPLETED
            }
        )
        
        if not created:
            # 更新现有记录
            enterprise_doc.last_print_date = timezone.now()
            enterprise_doc.print_count += 1
            enterprise_doc.save()

        return JsonResponse({
            'status': 'success',
            'message': '打印记录已创建',
            'print_count': enterprise_doc.print_count,
            'last_print_date': enterprise_doc.last_print_date.isoformat() if enterprise_doc.last_print_date else None,
            'next_due_date': enterprise_doc.next_due_date.isoformat() if enterprise_doc.next_due_date else None
        })

    except Exception as e:
        logger.error(f"Error creating print record: {str(e)}")
        return JsonResponse({
            'status': 'error',
            'message': f'创建打印记录失败: {str(e)}'
        }, status=500)