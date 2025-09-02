# Add necessary imports at the top of the file if they are missing:
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.urls import reverse_lazy, reverse # Added reverse
from django.views.generic import CreateView
from django.contrib.auth.views import LoginView
from django.contrib.auth import login, authenticate, get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
from django.db import transaction, models # Added models
from django.db.models import Q, F, Count, Case, When, Value, IntegerField, Prefetch # Added Prefetch # Added Case, When, Value, IntegerField
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse, Http404 # Added Http404
import logging
from .models import Enterprise, Department, EnterprisePlaceholderValue # Added EnterprisePlaceholderValue
from .forms import EnterpriseForm
from documents.models import DocumentTemplate, DocumentCategory, DocumentCategoryRelation # Added DocumentCategoryRelation
from datetime import timedelta # Added timedelta
from enterprise_documents.models import EnterpriseDocument, EnterpriseDocumentStatus
from configuration.models import DynamicChoice
from placeholders.models import Placeholder
from datetime import date
import json

toDay = date.today() # 例如，如果今天是 2025年5月14日, today 将是 date(2025, 5, 14)

# 获取当前年份
current_year = toDay.year # 例如, 2025


logger = logging.getLogger(__name__)

User = get_user_model()

# Create your views here.

class EnterpriseLoginView(LoginView):
    template_name = 'registration/enterprise_login.html'
    redirect_authenticated_user = True
    
    def get_success_url(self):
        return reverse_lazy('enterprises:dashboard')
    
    def get(self, request, *args, **kwargs):
        """处理GET请求"""
        # 如果用户已经认证且是企业用户，直接跳转到仪表盘
        if self.request.user.is_authenticated and hasattr(self.request.user, 'role'):
            if self.request.user.role == 'enterprise':
                return redirect('enterprises:dashboard')
            # 如果是管理员，跳转到管理页面
            elif self.request.user.is_staff:
                return redirect('admin:index')
        return super().get(request, *args, **kwargs)
    
    def form_valid(self, form):
        """验证表单，确保用户是企业用户"""
        try:
            user = form.get_user()
            if not user.is_active:
                form.add_error(None, '该账号已被禁用')
                return self.form_invalid(form)
            
            if not hasattr(user, 'role'):
                form.add_error(None, '该账号类型不正确')
                return self.form_invalid(form)
            
            if user.role != 'enterprise':
                form.add_error(None, '该账号不是企业用户账号')
                return self.form_invalid(form)
            
            if not user.enterprise:
                form.add_error(None, '该账号未关联任何企业')
                return self.form_invalid(form)
            
            # 登录用户
            login(self.request, user)
            logger.info(f'企业用户登录成功: {user.username}')
            return redirect(self.get_success_url())
            
        except Exception as e:
            logger.error(f'企业用户登录出错: {str(e)}')
            form.add_error(None, '登录过程中出现错误，请稍后重试')
            return self.form_invalid(form)

    def form_invalid(self, form):
        """处理表单验证失败的情况"""
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, f'{error}')
        return super().form_invalid(form)

# @login_required
# def dashboard(request):
#     """企业仪表盘视图"""
#     # 检查用户是否是企业用户
#     if not hasattr(request.user, 'role') or request.user.role != 'enterprise':
#         messages.error(request, '您没有访问企业仪表盘的权限')
#         return redirect('enterprises:login')
    
#     # 获取当前用户关联的企业
#     if not hasattr(request.user, 'enterprise'):
#         messages.error(request, '用户未关联企业属性')
#         return redirect('enterprises:login')
        
#     enterprise = request.user.enterprise
#     if not enterprise:
#         messages.error(request, '您的账号未关联任何企业')
#         return redirect('enterprises:login')
    
#     if request.method == 'POST':
#         form = EnterpriseForm(request.POST, request.FILES, instance=enterprise)
#         if form.is_valid():
#             form.save()
#             messages.success(request, '企业信息更新成功！')
#             return redirect('enterprises:dashboard')
#         else:
#             messages.error(request, '表单验证失败，请检查输入！')
#     else:
#         form = EnterpriseForm(instance=enterprise)
    
#     return render(request, 'enterprises/dashboard.html', {
#         'enterprise': enterprise,
#         'form': form,
#         'user': request.user,
#         'title': f'企业仪表盘 - {enterprise.name}'
#     })



@login_required
def dashboard(request):
    """
    Displays the enterprise user dashboard.
    Shows enterprise info, accessible document categories, document templates with status,
    and a todo list based on document print frequency.
    """
    enterprise = getattr(request.user, 'enterprise', None)
    if not enterprise:
        messages.error(request, "您的用户账号未关联到任何企业。请联系管理员。")
        return redirect('login')

    # 获取企业信息占位符配置
    enterprise_placeholders = DynamicChoice.objects.filter(
        location="企业信息于占位符"
    ).values('display_value', 'stored_value')
    
    # 获取所有占位符配置
    all_placeholders = Placeholder.objects.all().values('key', 'name', 'description', 'type')

    # 获取企业自定义占位符值
    enterprise_placeholder_values = EnterprisePlaceholderValue.objects.filter(
        enterprise=enterprise
    ).values('placeholder', 'value', 'type')

    # 创建占位符映射字典
    placeholder_mapping = {}
    # 添加配置的企业字段映射
    for ph in enterprise_placeholders:
        data_type = 'text'
        if all_placeholders.filter(key=ph['display_value']).exists():
            data_type =all_placeholders.filter(key=ph['display_value']).first()['type']
        placeholder_mapping[ph['display_value']] = {
            'type': data_type,
            'field': ph['stored_value'],
            'value': getattr(enterprise, ph['stored_value'], '')
        }

    # 添加自定义占位符值
    for ph in enterprise_placeholder_values:
        data_type = 'text'
        data_type = ph['value']
        placeholder_mapping[ph['placeholder']] = {
            'type': data_type,
            'value': ph['value'],
            'data_type': "custom",
        }

    # 获取企业直接可访问的分类ID
    direct_accessible_category_ids = set(enterprise.accessible_categories.values_list('id', flat=True))
    
    # 获取所有分类
    all_categories = DocumentCategory.objects.all()
    
    # 创建一个字典来存储分类的父子关系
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
    
    # 获取可访问的分类
    accessible_categories = DocumentCategory.objects.filter(
        id__in=accessible_category_ids
    ).prefetch_related('children')

    # 获取所有可访问的文档模板
    templates_qs = DocumentTemplate.objects.filter(
        is_active=True,
        categories__id__in=accessible_category_ids
    ).select_related().prefetch_related(
        'categories'
    ).distinct()

    # 处理文档模板的占位符
    for template in templates_qs:
        if template.placeholder_keys:
            placeholders = []
            for key in template.placeholder_keys.split(','):
                key = key.strip()
                if key in placeholder_mapping:
                    placeholders.append({
                        'key': key,
                        'mapping': placeholder_mapping[key]
                    })
                else:
                    data_type = all_placeholders.filter(key=key).first()['type']
                    value=""
                    if key=="年份":
                        value = current_year

                    placeholders.append({
                        'key': key,
                        'mapping': {'type': data_type, 'value': value, 'data_type': 'custom'}
                    })
            template.processed_placeholders = placeholders

    # --- 获取文档状态 ---
    enterprise_docs_data = {
        ed.document_template_id: ed
        for ed in EnterpriseDocument.objects.filter(
            enterprise=enterprise,
            document_template__in=templates_qs
        ).select_related('document_template')
    }

    annotated_templates = []
    today = timezone.now().date()

    for template in templates_qs:
        enterprise_doc = enterprise_docs_data.get(template.id)
        status = EnterpriseDocumentStatus.PENDING
        next_due = None
        last_print = None
        print_count = 0
        priority = 'low'

        if enterprise_doc:
            status = enterprise_doc.status
            next_due = enterprise_doc.next_due_date
            last_print = enterprise_doc.last_print_date
            print_count = enterprise_doc.print_count
        else:
            if template.frequency_type != 'once':
                status = EnterpriseDocumentStatus.PENDING

        if status == EnterpriseDocumentStatus.OVERDUE:
            priority = 'high'
        elif status == EnterpriseDocumentStatus.UPCOMING:
            priority = 'medium'
        elif status == EnterpriseDocumentStatus.PENDING and template.frequency_type != 'once' and print_count == 0:
            priority = 'medium'

        annotated_templates.append({
            'template': template,
            'status': status,
            'next_print_due': next_due,
            'last_print_date': last_print,
            'print_count': print_count,
            'priority': priority,
        })

    todos = [
        item for item in annotated_templates
        if item['status'] in [EnterpriseDocumentStatus.OVERDUE, EnterpriseDocumentStatus.UPCOMING] or \
           (item['status'] == EnterpriseDocumentStatus.PENDING and item['priority'] == 'medium')
    ]

    todos.sort(key=lambda x: (
        0 if x['priority'] == 'high' else (1 if x['priority'] == 'medium' else 2),
        x['next_print_due'] or today
    ))

    overdue_count = sum(1 for item in annotated_templates if item['status'] == EnterpriseDocumentStatus.OVERDUE)
    upcoming_count = sum(1 for item in annotated_templates if item['status'] == EnterpriseDocumentStatus.UPCOMING)
    pending_required_count = sum(1 for item in annotated_templates if item['status'] == EnterpriseDocumentStatus.PENDING and item['priority'] == 'medium')

    enterprise_form = EnterpriseForm(instance=enterprise)

    context = {
        'enterprise': enterprise,
        'enterprise_form': enterprise_form,
        'accessible_categories': accessible_categories,
        'enterprise_documents_annotated': annotated_templates,
        'todos': todos,
        'overdue_count': overdue_count,
        'upcoming_count': upcoming_count,
        'pending_required_count': pending_required_count,
        'placeholder_mapping': placeholder_mapping,
    }

    return render(request, 'enterprises/dashboard.html', context)

@staff_member_required
def enterprise_list(request):
    """企业列表视图"""
    enterprises = Enterprise.objects.all().order_by('-created_at')
    return render(request, 'enterprises/enterprise_list.html', {
        'enterprises': enterprises
    })

@login_required
def enterprise_detail(request):
    """企业详细信息视图"""
    # 检查用户是否是企业用户
    if not hasattr(request.user, 'role') or request.user.role != 'enterprise':
        messages.error(request, '您没有访问企业详细信息的权限')
        return redirect('enterprises:login')
    
    enterprise = request.user.enterprise
    if not enterprise:
        messages.error(request, '您的账号未关联任何企业')
        return redirect('enterprises:login')
    
    if request.method == 'POST':
        form = EnterpriseForm(request.POST, request.FILES, instance=enterprise)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, '企业信息更新成功')
                return redirect('enterprises:enterprise_detail')
            except Exception as e:
                messages.error(request, f'保存失败：{str(e)}')
        else:
            messages.error(request, '表单验证失败，请检查输入！')
    else:
        form = EnterpriseForm(instance=enterprise)
    
    return render(request, 'enterprises/enterprise_detail_edit.html', {
        'enterprise': enterprise,
        'form': form,
        'title': f'企业详细信息 - {enterprise.name}'
    })

@staff_member_required
@transaction.atomic
def create_enterprise_user(request, enterprise_id):
    """创建企业用户"""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': '仅支持POST请求'}, status=405)

    enterprise = get_object_or_404(Enterprise, pk=enterprise_id)
    
    try:
        username = request.POST['username']
        email = request.POST['email']
        password = request.POST['password']
        
        # 检查用户名是否已存在
        if User.objects.filter(username=username).exists():
            return JsonResponse({
                'status': 'error',
                'message': '用户名已存在'
            }, status=400)
        
        # 创建用户
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            role='enterprise'
        )
        
        # 关联企业
        user.enterprise = enterprise
        user.save()
        
        # 将用户设置为企业的创建者（如果企业还没有创建者）
        if not enterprise.created_by:
            enterprise.created_by = user
            enterprise.save()
        
        return JsonResponse({
            'status': 'success',
            'message': '企业用户创建成功',
            'user_id': user.id
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=400)

@staff_member_required
@transaction.atomic
def manage_membership(request, enterprise_id):
    """管理企业成员"""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': '仅支持POST请求'}, status=405)

    enterprise = get_object_or_404(Enterprise, pk=enterprise_id)
    
    try:
        user_id = request.POST['user_id']
        action = request.POST['action']
        
        user = get_object_or_404(User, pk=user_id)
        
        if action == 'add':
            if user.enterprise:
                return JsonResponse({
                    'status': 'error',
                    'message': '该用户已经属于其他企业'
                }, status=400)
            user.enterprise = enterprise
            user.save()
            
        elif action == 'remove':
            if user.enterprise != enterprise:
                return JsonResponse({
                    'status': 'error',
                    'message': '该用户不属于当前企业'
                }, status=400)
            user.enterprise = None
            user.save()
            
        else:
            return JsonResponse({
                'status': 'error',
                'message': '不支持的操作类型'
            }, status=400)
        
        return JsonResponse({
            'status': 'success',
            'message': '企业成员更新成功'
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=400)

def check_enterprise_user(request):
    """检查当前用户是否是企业用户"""
    if not request.user.is_authenticated:
        return JsonResponse({
            'status': 'error',
            'message': '用户未登录'
        }, status=401)
        
    if not hasattr(request.user, 'role') or request.user.role != 'enterprise':
        return JsonResponse({
            'status': 'error',
            'message': '非企业用户'
        }, status=403)
        
    if not request.user.enterprise:
        return JsonResponse({
            'status': 'error',
            'message': '用户未关联企业'
        }, status=403)
        
    return JsonResponse({
        'status': 'success',
        'enterprise_id': request.user.enterprise.id
    })

@login_required
def save_placeholders(request):
    """保存企业文档占位符数据"""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': '不支持的请求方法'})

    try:
        data = json.loads(request.body)
        template_id = data.get('template_id')
        placeholders = data.get('placeholders', {})

        enterprise = request.user.enterprise
        if not enterprise:
            return JsonResponse({'status': 'error', 'message': '未找到关联的企业'})

        # 处理每个占位符
        for key, ph_data in placeholders.items():
            value = ph_data.get('value', '').strip()
            ph_type = ph_data.get('type')
            field = ph_data.get('field')

            if ph_type == 'field':
                # 更新企业字段
                if hasattr(enterprise, field):
                    setattr(enterprise, field, value)
            else:
                # 更新或创建自定义占位符值
                EnterprisePlaceholderValue.objects.update_or_create(
                    enterprise=enterprise,
                    placeholder=key,
                    defaults={'value': value}
                )

        # 保存企业字段更新
        enterprise.save()

        return JsonResponse({'status': 'success', 'message': '占位符数据保存成功'})

    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': '无效的JSON数据'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})

@login_required
def save_placeholder(request):
    """保存单个占位符值"""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': '不支持的请求方法'})

    try:
        data = json.loads(request.body)
        placeholder = data.get('placeholder')
        value = data.get('value')
        ph_type = data.get('type', 'text')

        if not placeholder or value is None:
            return JsonResponse({'status': 'error', 'message': '缺少必要参数'})

        enterprise = request.user.enterprise
        if not enterprise:
            return JsonResponse({'status': 'error', 'message': '未找到关联的企业'})

        # 更新或创建占位符值
        EnterprisePlaceholderValue.objects.update_or_create(
            enterprise=enterprise,
            placeholder=placeholder,
            defaults={
                'value': value,
                'type': ph_type
            }
        )

        return JsonResponse({'status': 'success', 'message': '保存成功'})

    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': '无效的JSON数据'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})

@login_required
def upload_placeholder_image(request):
    """处理占位符图片上传"""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': '不支持的请求方法'})

    try:
        if 'value' not in request.FILES:
            return JsonResponse({'status': 'error', 'message': '未找到上传的文件'})

        image = request.FILES['value']
        placeholder = request.POST.get('placeholder')
        
        if not placeholder:
            return JsonResponse({'status': 'error', 'message': '缺少占位符参数'})

        enterprise = request.user.enterprise
        if not enterprise:
            return JsonResponse({'status': 'error', 'message': '未找到关联的企业'})

        # 生成文件保存路径
        import os
        from django.conf import settings
        
        # 确保上传目录存在
        upload_dir = os.path.join(settings.MEDIA_ROOT, 'enterprise_placeholders', str(enterprise.id))
        os.makedirs(upload_dir, exist_ok=True)

        # 生成文件名
        file_name = f"{placeholder}_{timezone.now().strftime('%Y%m%d_%H%M%S')}{os.path.splitext(image.name)[1]}"
        file_path = os.path.join(upload_dir, file_name)

        # 保存文件
        with open(file_path, 'wb+') as destination:
            for chunk in image.chunks():
                destination.write(chunk)

        # 生成相对URL
        relative_url = f'/media/enterprise_placeholders/{enterprise.id}/{file_name}'

        # 更新或创建占位符值
        EnterprisePlaceholderValue.objects.update_or_create(
            enterprise=enterprise,
            placeholder=placeholder,
            defaults={
                'value': relative_url,
                'type': 'image'
            }
        )

        return JsonResponse({
            'status': 'success',
            'message': '图片上传成功',
            'url': relative_url
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})
