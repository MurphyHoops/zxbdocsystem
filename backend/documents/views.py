from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, FileResponse, StreamingHttpResponse
from django.views.decorators.http import require_POST, require_http_methods
from django.contrib.admin.views.decorators import staff_member_required
from .models import DocumentTemplate, DocumentCategory, DocumentCategoryRelation
from placeholders.models import Placeholder
from enterprises.models import Enterprise, Position, Department, EnterprisePlaceholderValue
import json
import docx
import io
import shutil
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.enum.style import WD_STYLE_TYPE
import html
from django.template import Template, Context
from django.db.models import Prefetch, Q, Count
from django.core.exceptions import ValidationError
import re
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.conf import settings
from itertools import groupby
from operator import attrgetter
import pythoncom
from docx2pdf import convert
import os
import tempfile
import hashlib
from wsgiref.util import FileWrapper
import mimetypes
from django.core.cache import cache
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from configuration.models import DynamicChoice
import logging

User = get_user_model()
logger = logging.getLogger(__name__)

# Create your views here.

def convert_docx_to_html(doc):
    """将 Word 文档转换为 HTML 格式"""
    html_parts = []
    
    # 处理段落
    for paragraph in doc.paragraphs:
        if not paragraph.text.strip():
            continue
            
        # 获取段落样式
        style = paragraph.style
        align = paragraph.alignment
        
        # 创建样式字符串
        style_str = 'style="'
        if align == WD_ALIGN_PARAGRAPH.CENTER:
            style_str += 'text-align: center;'
        elif align == WD_ALIGN_PARAGRAPH.RIGHT:
            style_str += 'text-align: right;'
        elif align == WD_ALIGN_PARAGRAPH.JUSTIFY:
            style_str += 'text-align: justify;'
        style_str += '"'
        
        # 处理段落内容
        content = ''
        for run in paragraph.runs:
            text = html.escape(run.text)
            if run.bold:
                text = f'<strong>{text}</strong>'
            if run.italic:
                text = f'<em>{text}</em>'
            if run.underline:
                text = f'<u>{text}</u>'
            content += text
            
        # 根据样式类型选择合适的HTML标签
        if style.name.startswith('Heading 1'):
            html_parts.append(f'<h1 {style_str}>{content}</h1>')
        elif style.name.startswith('Heading 2'):
            html_parts.append(f'<h2 {style_str}>{content}</h2>')
        elif style.name.startswith('Heading 3'):
            html_parts.append(f'<h3 {style_str}>{content}</h3>')
        else:
            html_parts.append(f'<p {style_str}>{content}</p>')
    
    # 处理表格
    for table in doc.tables:
        table_html = ['<table class="table table-bordered">']
        for i, row in enumerate(table.rows):
            row_html = ['<tr>']
            for cell in row.cells:
                tag = 'th' if i == 0 else 'td'
                cell_content = ''
                for paragraph in cell.paragraphs:
                    if paragraph.text.strip():
                        for run in paragraph.runs:
                            text = html.escape(run.text)
                            if run.bold:
                                text = f'<strong>{text}</strong>'
                            if run.italic:
                                text = f'<em>{text}</em>'
                            if run.underline:
                                text = f'<u>{text}</u>'
                            cell_content += text
                row_html.append(f'<{tag}>{cell_content}</{tag}>')
            row_html.append('</tr>')
            table_html.append(''.join(row_html))
        table_html.append('</table>')
        html_parts.append(''.join(table_html))
    
    return '\n'.join(html_parts)

@login_required
def template_list(request):
    """Display a list of document templates, optionally filtered by category and industry."""
    query = request.GET.get('q', '')
    category_id = request.GET.get('category', None)
    industry_value = request.GET.get('industry', None)  # 获取行业过滤参数
    
    # Fetch all active categories for the sidebar
    categories = DocumentCategory.objects.filter(is_active=True).prefetch_related('children')
    
    # 获取所有可用的行业选项
    industry_choices = DynamicChoice.objects.filter(location='适用行业', is_active=True).order_by('order')
    
    # Start with all active templates
    template_list_qs = DocumentTemplate.objects.filter(is_active=True).order_by('-created_at')

    # --- Helper function to get descendant IDs ---
    def get_all_descendant_ids(category):
        ids = {category.id}
        # Recursively fetch active children
        children = DocumentCategory.objects.filter(parent=category, is_active=True)
        for child in children:
            ids.update(get_all_descendant_ids(child))
        return ids
    # --- End Helper function ---

    # Filter by category if category_id is provided
    selected_category = None
    if category_id:
        try:
            selected_category = DocumentCategory.objects.get(pk=category_id, is_active=True)
            
            # Determine which category IDs to use for filtering relations
            if selected_category.parent is None: # It's a top-level category
                category_ids_to_filter = get_all_descendant_ids(selected_category)
                # Fetch templates linked to this category OR any of its descendants
                template_ids = DocumentCategoryRelation.objects.filter(
                    category_id__in=list(category_ids_to_filter)
                ).values_list('document_id', flat=True).distinct()
            else: # It's a child category
                # Fetch templates linked ONLY to this specific category
                template_ids = DocumentCategoryRelation.objects.filter(
                    category=selected_category
                ).values_list('document_id', flat=True)

            # Filter the main queryset
            template_list_qs = template_list_qs.filter(id__in=template_ids)
        except DocumentCategory.DoesNotExist:
            # Handle invalid category ID (optional: show a message or just show all templates)
            messages.warning(request, "无效的分类选择")
            category_id = None # Reset category_id to show all templates

    # 根据行业筛选模板
    selected_industry = None
    if industry_value:
        template_list_qs = template_list_qs.filter(industry=industry_value)
        try:
            selected_industry = DynamicChoice.objects.get(location='适用行业', stored_value=industry_value, is_active=True)
        except DynamicChoice.DoesNotExist:
            pass

    # Apply search query if present
    if query:
        template_list_qs = template_list_qs.filter(
            Q(name__icontains=query) | 
            Q(description__icontains=query) |
            Q(industry__icontains=query) # Assuming industry is a searchable field
        )

    # 分页 - 设置较小的每页项目数以便于测试分页
    paginator = Paginator(template_list_qs, 4)  # 每页显示4个模板以便于测试分页功能
    page = request.GET.get('page', 1)
    try:
        templates = paginator.page(page)
    except PageNotAnInteger:
        # 如果页码不是整数，显示第一页
        templates = paginator.page(1)
    except EmptyPage:
        # 如果页码超出范围，显示最后一页
        templates = paginator.page(paginator.num_pages)

    context = {
        'templates': templates,
        'query': query,
        'categories': categories, # 传递分类到模板
        'selected_category_id': int(category_id) if category_id else None, # 传递选定的分类ID用于链接高亮
        'selected_category': selected_category, # 传递选定的分类对象本身
        'industry_choices': industry_choices,  # 传递行业选项
        'selected_industry_value': industry_value,  # 传递选中的行业值
        'selected_industry': selected_industry,  # 传递选中的行业对象
        'page_obj': templates, # 用于分页控件
        'is_paginated': True if paginator.num_pages > 1 else False, # 添加分页标志
        'paginator': paginator  # 传递分页器对象
    }
    return render(request, 'documents/template_list.html', context)

@staff_member_required
def template_create(request):
    """文档模板创建视图"""
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        industry = request.POST.get('industry')
        file = request.FILES.get('file')
        categories = request.POST.getlist('categories')
        placeholder_keys = request.POST.get('placeholder_keys', '')
        
        # 获取使用频次相关字段
        frequency_type = request.POST.get('frequency_type')
        frequency_count = request.POST.get('frequency_count')

        if name and file:
            try:
                # 调用验证占位符的函数
                validation_response = validate_placeholders(request)
                validation_data = json.loads(validation_response.content)
                
                if validation_response.status_code != 200:
                    messages.error(request, validation_data['message'])
                    return JsonResponse(validation_data, status=validation_response.status_code)
                
                template = DocumentTemplate.objects.create(
                    name=name,
                    description=description,
                    industry=industry,
                    file=file,
                    created_by=request.user,
                    frequency_type=frequency_type,
                    frequency_count=frequency_count,
                    placeholder_keys=placeholder_keys
                )
                
                # 处理分类
                if categories:
                    template.categories.set(categories)
                
                messages.success(request, '模板创建成功！')
                return JsonResponse({
                    'status': 'success',
                    'message': '模板创建成功！',
                    'redirect_url': reverse('documents:template_list')
                })
            except Exception as e:
                            messages.error(request, f'创建失败：{str(e)}')
                            return JsonResponse({
                                'status': 'error',
                                'message': f'创建失败：{str(e)}'
                            }, status=500)
        else:
            messages.error(request, '请填写必要信息！')
            return JsonResponse({
                'status': 'error',
                'message': '请填写必要信息！'
            }, status=400)
    
    # 获取所有占位符并按分类分组
    placeholders = Placeholder.objects.all().order_by('category', 'name')
    placeholder_data = {}
    for category, group in groupby(placeholders, key=attrgetter('category')):
        placeholder_data[category or '未分类'] = {
            'name': category or '未分类',
            'placeholders': [{
                'id': p.id,
                'key': p.key,
                'name': p.name,
                'description': p.description or f'插入{p.name}的值'
            } for p in group]
        }
    
    context = {
        'title': '创建文档模板',
        'industry_choices': DynamicChoice.objects.filter(location='适用行业', is_active=True).order_by('order'),
        'categories': DocumentCategory.objects.all(),
        'placeholder_data': placeholder_data,
        'is_edit': False,
        'selected_placeholders': []
    }
    
    return render(request, 'documents/template_create.html', context)


# --- Helper Function for Placeholder Replacement ---
def replace_placeholders_in_doc(doc, placeholder_values):
    """
    Replaces placeholders in a docx.Document object.

    Args:
        doc (docx.Document): The Document object to modify.
        placeholder_values (dict): A dictionary where keys are placeholder names
                                   (without brackets) and values are the replacement
                                   text or image path.

    Returns:
        docx.Document: The modified Document object (modification is in-place).
    """
    processed_image_keys = set() # Keep track of keys handled as images

    # 辅助函数：从占位符值中提取实际值和类型
    def extract_value_and_type(value):
        """从占位符值中提取实际值和类型"""
        actual_value = value
        value_type = None
        
        if isinstance(value, dict):
            if 'value' in value:
                actual_value = value['value']
            if 'type' in value:
                value_type = value['type']
        
        return actual_value, value_type
    
    # 辅助函数：检查值是否为图片
    def is_image_value(actual_value, value_type):
        """判断值是否为图片类型"""
        return (value_type == 'image' or 
               (isinstance(actual_value, str) and actual_value.startswith('/media/') and
                any(ext in actual_value.lower() for ext in ['.jpg', '.jpeg', '.png', '.gif'])))
    
    # 辅助函数：处理图片占位符
    def handle_image_placeholder(run, key, actual_value, placeholder):
        """处理图片占位符"""
        nonlocal processed_image_keys
        run.text = run.text.replace(placeholder, '') # 先删除占位符文本
        try:
            # 正确处理图片路径
            # 如果是以'/media/'开头，则移除
            if isinstance(actual_value, str) and actual_value.startswith('/media/'):
                image_path = os.path.join(settings.MEDIA_ROOT, actual_value[7:])  # 移除'/media/'前缀
            else:
                # 否则直接连接到MEDIA_ROOT
                image_path = os.path.join(settings.MEDIA_ROOT, actual_value)
                
            if os.path.exists(image_path):
                run.add_picture(image_path, width=Inches(2)) # 根据需要调整宽度
                processed_image_keys.add(key) # 标记为已处理
                return True # 表示已处理图片
            else:
                # 图片未找到时添加错误文本，保留原有运行文本（减去占位符）
                run.text += f"[图片路径无效: {actual_value}]"
                logger.warning(f"Image not found at path: {image_path} for key: {key}")
                processed_image_keys.add(key) # 标记为已处理（尝试过）
                return True
        except Exception as e:
            logger.error(f"Error adding image {actual_value} for key {key}: {str(e)}")
            # 添加错误文本，保留原有运行文本（减去占位符）
            run.text += f"[图片加载失败: {actual_value}]"
            processed_image_keys.add(key) # 标记为已处理（尝试过）
            return True
    
    # 辅助函数：格式化占位符值
    def format_placeholder_value(key, actual_value, value_type):
        """根据类型格式化占位符值"""
        # 跳过None值
        if actual_value is None:
            return ""
            
        # 按类型处理
        if value_type == 'number':
            # 数字类型
            try:
                if isinstance(actual_value, (int, float)):
                    formatted_value = str(actual_value)
                else:
                    num_val = float(actual_value)
                    # 如果是整数，去掉小数部分
                    if num_val.is_integer():
                        formatted_value = str(int(num_val))
                    else:
                        formatted_value = str(num_val)
                return formatted_value
            except (ValueError, TypeError):
                logger.warning(f"Failed to format number placeholder '{key}': {actual_value}")
                return str(actual_value) if actual_value is not None else ""
                
        elif value_type == 'date':
            # 日期类型
            try:
                from datetime import datetime
                if isinstance(actual_value, datetime):
                    return actual_value.strftime('%Y年%m月%d日')
                else:
                    # 尝试多种常见日期格式
                    date_formats = ['%Y-%m-%d', '%Y/%m/%d', '%d/%m/%Y', '%d-%m-%Y', '%Y年%m月%d日']
                    for fmt in date_formats:
                        try:
                            date_obj = datetime.strptime(actual_value, fmt)
                            return date_obj.strftime('%Y年%m月%d日')
                        except ValueError:
                            continue
                    return str(actual_value)  # 所有格式都失败，返回原值
            except Exception as e:
                    logger.warning(f"Failed to format date placeholder '{key}': {actual_value}. Error: {str(e)}")
                    return str(actual_value) if actual_value is not None else ""
                
        elif value_type == 'image':
            # 图片类型在image处理函数中已处理，这里返回空字符串
            return ""
            
        else:
            # 文本类型或未知类型
            return str(actual_value) if actual_value is not None else ""

    # Helper to process a single run for images
    def process_run_for_images(run, key, value, placeholder):
        """处理单个run中的图片占位符"""
        nonlocal processed_image_keys
        
        # 提取值和类型
        actual_value, value_type = extract_value_and_type(value)
        
        # 判断是否为图片，如果是则处理
        if is_image_value(actual_value, value_type):
            return handle_image_placeholder(run, key, actual_value, placeholder)
        
        return False # 不是图片

    # Helper to process text replacements in a paragraph
    def process_paragraph_for_text(paragraph, current_placeholder_values):
        """处理段落中的文本占位符，包括可能被run级别处理遗漏的图片占位符"""
        # 合并段落中所有run的文本
        full_text = "".join(run.text for run in paragraph.runs)
        replaced_text = full_text
        has_text_replacement = False
        has_image_replacement = False
        image_placeholders = {}  # 存储图片占位符的位置信息

        for key, value in current_placeholder_values.items():
            # 提取值和类型
            actual_value, value_type = extract_value_and_type(value)
            
            placeholder = f'{{{{{key}}}}}'
            if placeholder in replaced_text:
                # 检查是否为图片类型
                if is_image_value(actual_value, value_type) and key not in processed_image_keys:
                    # 记录图片占位符的位置，稍后处理
                    start_pos = replaced_text.find(placeholder)
                    end_pos = start_pos + len(placeholder)
                    image_placeholders[key] = {
                        'value': actual_value,
                        'placeholder': placeholder,
                        'position': (start_pos, end_pos)
                    }
                    # 只标记为有图片替换，实际替换在后面进行
                    has_image_replacement = True
                    # 先将占位符替换为空字符串
                    replaced_text = replaced_text.replace(placeholder, "")
                else:
                    # 处理非图片类型或已处理过的图片类型
                    formatted_value = format_placeholder_value(key, actual_value, value_type)
                    replaced_text = replaced_text.replace(placeholder, formatted_value)
                    has_text_replacement = True

        # 如果段落中有文本或图片替换，更新段落内容
        if has_text_replacement or has_image_replacement:
            # 清除从第二个run开始的所有现有run
            for i in range(len(paragraph.runs) - 1, 0, -1):
                p = paragraph.runs[i]._element  # 访问底层XML元素
                p.getparent().remove(p)

            # 如果至少有一个run，更新其文本。否则，添加一个新的run。
            if paragraph.runs:
                paragraph.runs[0].text = replaced_text
            else:
                paragraph.add_run(replaced_text)

            # 如果有图片替换，处理图片
            if has_image_replacement:
                # 处理每个图片占位符
                for key, img_info in image_placeholders.items():
                    try:
                        # 正确处理图片路径
                        actual_value = img_info['value']
                        # 如果是以'/media/'开头，则移除
                        if isinstance(actual_value, str) and actual_value.startswith('/media/'):
                            image_path = os.path.join(settings.MEDIA_ROOT, actual_value[7:])  # 移除'/media/'前缀
                        else:
                            # 否则直接连接到MEDIA_ROOT
                            image_path = os.path.join(settings.MEDIA_ROOT, actual_value)
                            
                        if os.path.exists(image_path):
                            # 在占位符位置添加图片
                            if paragraph.runs:
                                paragraph.runs[0].add_picture(image_path, width=Inches(2))
                                processed_image_keys.add(key)  # 标记为已处理
                            else:
                                # 如果没有run，先添加一个
                                run = paragraph.add_run()
                                run.add_picture(image_path, width=Inches(2))
                                processed_image_keys.add(key)  # 标记为已处理
                        else:
                            # 图片未找到，添加错误文本
                            if paragraph.runs:
                                paragraph.runs[0].text += f"[图片路径无效: {actual_value}]"
                            else:
                                paragraph.add_run(f"[图片路径无效: {actual_value}]")
                            logger.warning(f"Image not found at path: {image_path} for key: {key}")
                            processed_image_keys.add(key)  # 标记为已处理（尝试过）
                    except Exception as e:
                        # 处理异常
                        logger.error(f"Error adding image from paragraph text {img_info['value']} for key {key}: {str(e)}")
                        if paragraph.runs:
                            paragraph.runs[0].text += f"[图片加载失败: {img_info['value']}]"
                        else:
                            paragraph.add_run(f"[图片加载失败: {img_info['value']}]")
                        processed_image_keys.add(key)  # 标记为已处理（尝试过）

    # --- Main Replacement Logic ---

    # Iterate through main body paragraphs
    for paragraph in doc.paragraphs:
        # First pass: Handle images within runs
        inline_runs = list(paragraph.runs) # Create copy for safe iteration
        for run in inline_runs:
            run_text_snapshot = run.text # Check against original text in run
            for key, value in placeholder_values.items():
                placeholder = f'{{{{{key}}}}}'
                if placeholder in run_text_snapshot:
                    process_run_for_images(run, key, value, placeholder)
                    # If an image was processed, the run text might change,
                    # re-evaluate or break if only one placeholder per run is expected

        # Second pass: Handle text replacements for the whole paragraph
        process_paragraph_for_text(paragraph, placeholder_values)


    # Iterate through tables
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    # First pass for images in cell paragraphs
                    inline_runs = list(paragraph.runs)
                    for run in inline_runs:
                        run_text_snapshot = run.text
                        for key, value in placeholder_values.items():
                             placeholder = f'{{{{{key}}}}}'
                             if placeholder in run_text_snapshot:
                                process_run_for_images(run, key, value, placeholder)

                    # Second pass for text in cell paragraphs
                    process_paragraph_for_text(paragraph, placeholder_values)

    # Iterate through headers and footers
    for section in doc.sections:
        for header_part in [section.header, section.footer,
                            section.first_page_header, section.first_page_footer,
                            section.even_page_header, section.even_page_footer]:
            if header_part:
                for paragraph in header_part.paragraphs:
                    # First pass for images in header/footer paragraphs
                    inline_runs = list(paragraph.runs)
                    for run in inline_runs:
                        run_text_snapshot = run.text
                        for key, value in placeholder_values.items():
                             placeholder = f'{{{{{key}}}}}'
                             if placeholder in run_text_snapshot:
                                process_run_for_images(run, key, value, placeholder)

                    # Second pass for text in header/footer paragraphs
                    process_paragraph_for_text(paragraph, placeholder_values)

    return doc # Return the modified document

# --- Django View ---
@login_required
def template_preview(request, pk):
    """文档模板预览视图"""
    template = get_object_or_404(DocumentTemplate, pk=pk)

    # --- Handle raw PDF request ---
    if request.GET.get('raw') == '1':
        try:
            # --- Determine Template Version (mtime) ---
            try:
                template_file_mtime = os.path.getmtime(template.file.path)
                current_mtime_str = str(template_file_mtime).replace('.', '_')
            except OSError as e:
                logger.error(f"Could not get mtime for template file {template.file.path}: {e}")
                return HttpResponse(f"预览生成失败：无法访问模板文件属性 ({str(e)})", status=500)

            # --- Determine Enterprise Identifier for Filesystem and Cache ---
            if request.user.is_staff:
                enterprise_fs_identifier = "_staff_"
            elif hasattr(request.user, 'enterprise') and request.user.enterprise:
                enterprise_fs_identifier = str(request.user.enterprise.id)
            else:
                # This case should ideally be prevented by upstream logic for non-staff
                logger.warning(f"User {request.user.id} is not staff and has no enterprise, using '_anonymous_' for PDF cache path.")
                enterprise_fs_identifier = "_anonymous_"

            # --- Clean Up Old Template Versions from pdf_cache for this enterprise and template ---
            enterprise_template_cache_base_dir = os.path.join(settings.MEDIA_ROOT, 'pdf_cache', enterprise_fs_identifier, str(pk))
            os.makedirs(enterprise_template_cache_base_dir, exist_ok=True)
            for existing_mtime_dir_name in os.listdir(enterprise_template_cache_base_dir):
                dir_path = os.path.join(enterprise_template_cache_base_dir, existing_mtime_dir_name)
                if os.path.isdir(dir_path) and existing_mtime_dir_name != current_mtime_str:
                    try:
                        shutil.rmtree(dir_path)
                        logger.info(f"Removed stale cache directory for enterprise {enterprise_fs_identifier}, template {pk}: {dir_path}")
                    except OSError as e:
                        logger.warning(f"Could not remove stale cache directory {dir_path}: {e}")
            
            # --- Define Cache Key and File Paths ---
            placeholder_data_str = request.GET.get('data', '{}')
            data_hash = hashlib.md5(placeholder_data_str.encode()).hexdigest()

            # Django cache key combines all varying factors
            django_cache_key = f'pdfpreview_{enterprise_fs_identifier}_{pk}_{current_mtime_str}_{data_hash}'
            
            pdf_storage_directory = os.path.join(enterprise_template_cache_base_dir, current_mtime_str)
            # Filename is just based on placeholder data hash, as other variants are in the path
            pdf_filename = f'{data_hash}.pdf'
            permanent_pdf_path = os.path.join(pdf_storage_directory, pdf_filename)

            # Try fetching from Django cache
            pdf_path_from_cache = cache.get(django_cache_key)
            
            if pdf_path_from_cache and os.path.exists(pdf_path_from_cache):
                pdf_path = pdf_path_from_cache
                logger.info(f"Django cache hit for key: {django_cache_key}. Serving PDF: {pdf_path}")
            elif os.path.exists(permanent_pdf_path): # Check filesystem if not in Django cache (e.g. after restart)
                pdf_path = permanent_pdf_path
                cache.set(django_cache_key, pdf_path, timeout=3600) # Add to Django cache
                logger.info(f"Filesystem cache hit for {permanent_pdf_path}. Added to Django cache key: {django_cache_key}")
            else:
                logger.info(f"Cache miss for key: {django_cache_key}. File {permanent_pdf_path} not found. Generating PDF.")
                os.makedirs(pdf_storage_directory, exist_ok=True)

                temp_docx_fd, temp_docx_path = tempfile.mkstemp(suffix='.docx', prefix='preview_')
                os.close(temp_docx_fd)
                temp_pdf_fd, temp_pdf_path = tempfile.mkstemp(suffix='.pdf', prefix='preview_')
                os.close(temp_pdf_fd)

                try:
                    doc = docx.Document(template.file.path)
                    placeholder_values = {}
                    if placeholder_data_str != '{}':
                        try:
                            url_placeholders = json.loads(placeholder_data_str)
                            for key, data_item in url_placeholders.items():
                                if isinstance(data_item, dict) and 'value' in data_item:
                                    placeholder_values[key] = {'value': data_item.get('value'), 'type': data_item.get('type')}
                                else:
                                    placeholder_values[key] = data_item
                        except json.JSONDecodeError:
                            logger.warning(f"Invalid JSON data for placeholders: {placeholder_data_str}")
                    
                    if placeholder_values:
                        doc = replace_placeholders_in_doc(doc, placeholder_values)

                    doc.save(temp_docx_path)

                    pythoncom.CoInitialize()
                    try:
                        logger.info(f"Converting {temp_docx_path} to {temp_pdf_path}")
                        convert(temp_docx_path, temp_pdf_path)
                        logger.info(f"Successfully converted to PDF: {temp_pdf_path}")
                    except Exception as conversion_error:
                        logger.error(f"Error during DOCX to PDF conversion: {conversion_error}", exc_info=True)
                        raise
                    finally:
                        pythoncom.CoUninitialize()

                    shutil.move(temp_pdf_path, permanent_pdf_path)
                    logger.info(f"Moved generated PDF to permanent cache: {permanent_pdf_path}")
                    pdf_path = permanent_pdf_path
                    cache.set(django_cache_key, pdf_path, timeout=3600)
                
                finally:
                    if os.path.exists(temp_docx_path):
                        try:
                            os.remove(temp_docx_path)
                        except OSError as e: logger.warning(f"Could not remove temp docx {temp_docx_path}: {e}")
                    if os.path.exists(temp_pdf_path): # If move failed
                        try:
                            os.remove(temp_pdf_path)
                        except OSError as e: logger.warning(f"Could not remove temp pdf {temp_pdf_path}: {e}")

            if not pdf_path or not os.path.exists(pdf_path):
                logger.error(f"Final check failed: PDF path '{pdf_path}' invalid or DNE for key {django_cache_key}.")
                return HttpResponse("预览生成失败：最终PDF文件未找到", status=404)

            logger.info(f"Serving PDF file: {pdf_path}")
            response = FileResponse(open(pdf_path, 'rb'), content_type='application/pdf')
            
            base_file_name = os.path.basename(template.file.name).replace(".docx", "")
            filename_hash_part = hashlib.md5(django_cache_key.encode()).hexdigest()[:8] # Hash of the full key
            response['Content-Disposition'] = f'inline; filename="{base_file_name}_{filename_hash_part}.pdf"'
            response['Content-Length'] = os.path.getsize(pdf_path)
            response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
            response['X-Content-Type-Options'] = 'nosniff'
            response['X-Frame-Options'] = 'SAMEORIGIN'
            return response
                    
        except FileNotFoundError as e:
             logger.error(f"FileNotFoundError in template_preview raw request: {str(e)}", exc_info=True)
             return HttpResponse(f"预览生成失败：找不到所需文件 ({str(e)})", status=404)
        except Exception as e:
            logger.error(f"Error generating PDF preview for template {pk}: {str(e)}", exc_info=True)
            return HttpResponse(f"预览生成失败: {str(e)}", status=500)
    
    # --- Render HTML preview page if not a raw request ---
    else:
        context = {
            'template': template,
                        'title': f'预览文档模板 - {template.name}',
                        'is_staff': request.user.is_staff,
                        'enterprise': getattr(request.user, 'enterprise', None),
                        # You might want to pass placeholder keys needed by the template to the frontend
                        # 'placeholder_keys': get_placeholders_from_template(template) # Example
        }
    return render(request, 'documents/template_preview.html', context)


@staff_member_required
def template_edit(request, pk):
    """文档模板编辑视图"""
    template = get_object_or_404(DocumentTemplate, pk=pk)
    
    if request.method == 'POST':
        try:
            # 更新基本信息
            template.name = request.POST.get('name')
            template.description = request.POST.get('description')
            template.industry = request.POST.get('industry')
            template.is_active = request.POST.get('is_active') == 'on'
            
            # 更新文件（如果有上传新文件）
            if 'file' in request.FILES:
                template.file = request.FILES['file']
            
            # 更新内容
            template.content = request.POST.get('content', '')
            
            # 更新占位符
            template.placeholder_keys = request.POST.get('placeholder_keys', '')
            
            # 更新使用频次相关字段
            template.frequency_type = request.POST.get('frequency_type')
            template.frequency_count = request.POST.get('frequency_count')
            
            # 保存更改
            try:
                template.save()
                return JsonResponse({
                    'status': 'success',
                                'message': '文档模板更新成功',
                                'redirect_url': reverse('documents:template_list')
                })
            except ValidationError as ve:
                return JsonResponse({
                    'status': 'error',
                                'message': str(ve),
                                'type': 'validation_error'
                }, status=400)
                    
        except Exception as e:
            return JsonResponse({
                'status': 'error',
                'message': f'更新失败：{str(e)}',
                'type': 'system_error'
            }, status=500)

    # 获取所有占位符并按分类分组
    placeholders = Placeholder.objects.all().order_by('category', 'name')
    placeholder_data = {}
    for category, group in groupby(placeholders, key=attrgetter('category')):
            placeholder_data[category] = {
                'name': category,
            'placeholders': [{
                'id': p.id,
                'key': p.key,
                'name': p.name,
                'description': p.description or f'插入{p.name}的值'
            } for p in group]
        }
    
    # 准备模板数据
    context = {
        'title': f'编辑文档模板：{template.name}',
        'template': template,
        'placeholder_data': placeholder_data,
        'industry_choices': DynamicChoice.objects.filter(location='适用行业', is_active=True).order_by('order'),
        'is_edit': True,  # 标记这是编辑页面
        'selected_placeholders': template.placeholder_keys.split(',') if template.placeholder_keys else [],
        'categories': DocumentCategory.objects.all()
    }
    
    return render(request, 'documents/template_create.html', context)

@staff_member_required
def template_save(request, pk):
    """保存文档模板内容的API"""
    try:
        template = get_object_or_404(DocumentTemplate, pk=pk)
        data = json.loads(request.body)
        content = data.get('content', '')
        
        # 保存内容
        template.content = content
        try:
            template.save()
        except ValidationError as ve:
            return JsonResponse({
                'status': 'error',
                'message': str(ve),
                'type': 'validation_error'
            }, status=400)

        return JsonResponse({
            'status': 'success',
                'message': '保存成功'
            })
    except json.JSONDecodeError:
        return JsonResponse({
            'status': 'error',
            'message': '无效的请求数据格式',
            'type': 'json_error'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': f'保存失败：{str(e)}',
            'type': 'system_error'
        }, status=500)

@staff_member_required
def template_delete(request, pk):
    """删除文档模板"""
    if request.method == 'POST':
        try:
            template = DocumentTemplate.objects.get(pk=pk)
            template.delete()
            return JsonResponse({
                'status': 'success',
                                'message': '文档模板已删除'
                            })
        except DocumentTemplate.DoesNotExist:
            return JsonResponse({
                'status': 'error',
                'message': '文档模板不存在'
            })
        except Exception as e:
            return JsonResponse({
                'status': 'error',
                'message': str(e)
            })
    return JsonResponse({
        'status': 'error',
        'message': '不支持的请求方法'
    })

@login_required
@require_POST
def validate_placeholders(request):
    """验证文档中的占位符"""
    try:
        file = request.FILES.get('file')
        placeholder_keys = request.POST.get('placeholder_keys', '').split(',')
        
        if not file:
            return JsonResponse({
                'status': 'error',
                'message': '请上传文档文件'
            }, status=400)
            
        # 解析文档中的占位符
        doc = docx.Document(file)
        
        # 收集所有可能包含占位符的文本
        all_text_parts = []
        
        # 1. 获取所有段落文本
        for paragraph in doc.paragraphs:
            # 获取段落中的所有文本，包括所有runs
            paragraph_text = ''
            for run in paragraph.runs:
                paragraph_text += run.text
            all_text_parts.append(paragraph_text)
        
        # 2. 获取所有表格中的文本
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        cell_text = ''
                        for run in paragraph.runs:
                            cell_text += run.text
                        all_text_parts.append(cell_text)
        
        # 3. 获取页眉和页脚文本
        for section in doc.sections:
            # 获取页眉
            header = section.header
            if header:
                for paragraph in header.paragraphs:
                    header_text = ''
                    for run in paragraph.runs:
                        header_text += run.text
                    all_text_parts.append(header_text)
                # 获取页眉中的表格
                for table in header.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            for paragraph in cell.paragraphs:
                                cell_text = ''
                                for run in paragraph.runs:
                                    cell_text += run.text
                                all_text_parts.append(cell_text)
            
            # 获取页脚
            footer = section.footer
            if footer:
                for paragraph in footer.paragraphs:
                    footer_text = ''
                    for run in paragraph.runs:
                        footer_text += run.text
                    all_text_parts.append(footer_text)
                # 获取页脚中的表格
                for table in footer.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            for paragraph in cell.paragraphs:
                                cell_text = ''
                                for run in paragraph.runs:
                                    cell_text += run.text
                                all_text_parts.append(cell_text)
        
        # 4. 获取形状和文本框中的文本
        try:
            from xml.etree import ElementTree
            # 获取文档的主要部分
            document_part = doc.part
            # 获取文档XML
            document_xml = document_part.blob.decode('utf-8')
            # 解析XML
            root = ElementTree.fromstring(document_xml)
            
            # 定义命名空间
            namespaces = {
                'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
                'mc': 'http://schemas.openxmlformats.org/markup-compatibility/2006',
                'wps': 'http://schemas.microsoft.com/office/word/2010/wordprocessingShape',
                'wpg': 'http://schemas.microsoft.com/office/word/2010/wordprocessingGroup',
                'wpc': 'http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas',
                'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing',
                'w14': 'http://schemas.microsoft.com/office/word/2010/wordml',
                'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'
            }
            
            # 查找所有形状中的文本
            # 1. 查找文本框
            for txbx in root.findall('.//w:txbxContent', namespaces):
                for p in txbx.findall('.//w:p', namespaces):
                    for r in p.findall('.//w:t', namespaces):
                        if r.text:
                            all_text_parts.append(r.text)
            
            # 2. 查找形状中的文本
            for shape in root.findall('.//wps:wsp', namespaces):
                for txbx in shape.findall('.//w:txbxContent', namespaces):
                    for p in txbx.findall('.//w:p', namespaces):
                        for r in p.findall('.//w:t', namespaces):
                            if r.text:
                                all_text_parts.append(r.text)
            
            # 3. 查找绘图对象中的文本
            for drawing in root.findall('.//w:drawing', namespaces):
                for txbx in drawing.findall('.//w:txbxContent', namespaces):
                    for p in txbx.findall('.//w:p', namespaces):
                        for r in p.findall('.//w:t', namespaces):
                            if r.text:
                                all_text_parts.append(r.text)
                                
        except Exception as shape_error:
            print(f"读取形状文本时出错: {str(shape_error)}")
            # 继续处理其他内容，不中断验证过程
            pass
        
        # 合并所有文本并查找占位符
        content = '\n'.join(all_text_parts)
        pattern = r'\{\{([^}]+)\}\}'
        doc_placeholders = set(re.findall(pattern, content))
        selected_placeholders = set(filter(None, placeholder_keys))
        
        # 验证选择的占位符是否都在文档中
        missing_in_doc = selected_placeholders - doc_placeholders
        if missing_in_doc:
            return JsonResponse({
                'status': 'error',
                'message': f'以下选择的占位符在文档中未找到: {", ".join(missing_in_doc)}'
            }, status=400)
        
        # 验证文档中的所有占位符是否在系统中已定义
        undefined_placeholders = [
            key for key in doc_placeholders 
            if not Placeholder.objects.filter(key=key).exists()
        ]
        if undefined_placeholders:
            return JsonResponse({
                'status': 'error',
                'message': f'以下占位符未在系统中定义: {", ".join(undefined_placeholders)}'
            }, status=400)
        
        return JsonResponse({
            'status': 'success',
            'message': '占位符验证通过'
        })
        
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': f'验证过程中发生错误: {str(e)}'
        }, status=500)

@login_required
def category_list(request):
    """Display a tree list of document categories."""
    categories = DocumentCategory.objects.filter(parent__isnull=True, is_active=True).prefetch_related(
        'children', 
        Count('documentcategoryrelation') # Count associated documents
    ).order_by('order', 'name')
    
    context = {
        'categories': categories,
        'page_title': 'Document Categories'
    }
    return render(request, 'documents/category_list.html', context)

@login_required
def category_create(request):
    """创建文档分类"""
    if request.method == 'POST':
        try:
            name = request.POST.get('name')
            description = request.POST.get('description')
            parent_id = request.POST.get('parent')
            order = request.POST.get('order', 0)
            
            category = DocumentCategory(
                name=name,
                description=description,
                order=order,
                created_by=request.user,
                is_active=True
            )
            
            if parent_id:
                category.parent_id = parent_id
                
            category.save()
            messages.success(request, '分类创建成功')
            return redirect('documents:category_list')
            
        except Exception as e:
            messages.error(request, f'创建失败：{str(e)}')
    
    # 获取所有可用作父分类的分类
    available_parents = DocumentCategory.objects.filter(is_active=True)
    
    context = {
        'title': '创建文档分类',
        'available_parents': available_parents,
    }
    return render(request, 'documents/category_form.html', context)

@login_required
def category_edit(request, pk):
    """编辑文档分类"""
    category = get_object_or_404(DocumentCategory, pk=pk)
    
    if request.method == 'POST':
        try:
            category.name = request.POST.get('name')
            category.description = request.POST.get('description')
            category.order = request.POST.get('order', 0)
            parent_id = request.POST.get('parent')
            
            # 检查是否会形成循环引用
            if parent_id:
                new_parent = get_object_or_404(DocumentCategory, pk=parent_id)
                if new_parent == category or new_parent in category.get_descendants():
                    raise ValidationError('不能选择自己或其子分类作为父分类')
                category.parent = new_parent
            else:
                category.parent = None
                
            category.save()
            messages.success(request, '分类更新成功')
            return redirect('documents:category_list')
            
        except Exception as e:
            messages.error(request, f'更新失败：{str(e)}')
    
    # 获取所有可用作父分类的分类（排除自己及其子分类）
    available_parents = DocumentCategory.objects.filter(
        is_active=True
    ).exclude(
        id__in=[category.id] + [c.id for c in category.get_descendants()]
    )
    
    context = {
        'title': f'编辑分类：{category.name}',
        'category': category,
        'available_parents': available_parents,
    }
    return render(request, 'documents/category_form.html', context)

@login_required
def category_delete(request, pk):
    """删除文档分类"""
    if request.method == 'POST':
        try:
            category = get_object_or_404(DocumentCategory, pk=pk)
            
            # 检查是否有子分类
            if category.children.exists():
                raise ValidationError('无法删除含有子分类的分类')
                
            # 检查是否有关联的文档
            if category.document_relations.exists():
                raise ValidationError('无法删除含有关联文档的分类')
                
            category.delete()
            messages.success(request, '分类删除成功')
            
        except Exception as e:
            messages.error(request, f'删除失败：{str(e)}')
            
    return redirect('documents:category_list')
