"""HTTP 接口层。

认证支持两种：浏览器 session（网页登录）与 X-Auth-Token（MCP / Agent 调用）。
所有写操作都做越权检查，A 用户不能动 B 用户的单。
"""
import json
from functools import wraps

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import Item, Loan, LoanLog, Member


def _json(request) -> dict:
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _error(code: str, message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({'error': code, 'message': message}, status=status)


def current_member(request):
    if request.user.is_authenticated:
        member = getattr(request.user, 'member', None)
        if member:
            return member
    token = request.headers.get('X-Auth-Token', '').strip()
    if token:
        return Member.objects.filter(api_token=token).select_related('user').first()
    return None


def api_login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        member = current_member(request)
        if not member:
            return _error('unauthorized', '请先登录', 401)
        request.member = member
        return view(request, *args, **kwargs)

    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        member = current_member(request)
        if not member:
            return _error('unauthorized', '请先登录', 401)
        if not member.is_admin:
            return _error('forbidden', '只有物资管理员可以执行这个操作', 403)
        request.member = member
        return view(request, *args, **kwargs)

    return wrapper


def _parse_dt(value: str):
    if not value:
        return None
    text = value.strip().replace('/', '-')
    dt = parse_datetime(text)
    if dt is None:
        from datetime import datetime

        for fmt in ('%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if dt and timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return dt


@csrf_exempt
@require_http_methods(['POST'])
def register(request):
    body = _json(request)
    username = (body.get('username') or '').strip()
    password = body.get('password') or ''
    display_name = (body.get('display_name') or username).strip()

    if len(username) < 3:
        return _error('bad_request', '账号至少 3 个字符')
    if len(password) < 6:
        return _error('bad_request', '密码至少 6 位')
    if User.objects.filter(username=username).exists():
        return _error('conflict', '这个账号已经注册过了', 409)

    with transaction.atomic():
        user = User.objects.create_user(username=username, password=password)
        member = Member.objects.create(user=user, display_name=display_name)

    return JsonResponse({'token': member.api_token, 'display_name': member.display_name,
                         'role': member.role})


@csrf_exempt
@require_http_methods(['POST'])
def login_view(request):
    body = _json(request)
    user = authenticate(request, username=(body.get('username') or '').strip(),
                        password=body.get('password') or '')
    if user is None:
        return _error('unauthorized', '账号或密码不对', 401)
    login(request, user)
    member = getattr(user, 'member', None)
    if member is None:
        return _error('forbidden', '这个账号没有社团成员档案', 403)
    return JsonResponse({'token': member.api_token, 'display_name': member.display_name,
                         'role': member.role})


@csrf_exempt
@require_http_methods(['POST'])
def logout_view(request):
    logout(request)
    return JsonResponse({'ok': True})


@api_login_required
@require_http_methods(['GET'])
def me(request):
    m = request.member
    return JsonResponse({'display_name': m.display_name, 'role': m.role,
                         'role_text': m.get_role_display(), 'department': m.department})


@api_login_required
@require_http_methods(['GET'])
def list_items(request):
    q = request.GET.get('q', '').strip()
    items = [i for i in Item.objects.all() if i.matches(q)] if q else list(Item.objects.all())
    return JsonResponse({
        'query': q,
        'count': len(items),
        'items': [{
            'id': i.pk, 'name': i.name, 'aliases': i.alias_list(), 'category': i.category,
            'total': i.total, 'available': i.available, 'location': i.location,
            'status': i.status, 'status_text': i.get_status_display(), 'note': i.note,
        } for i in items],
    })


@api_login_required
@require_http_methods(['GET'])
def my_loans(request):
    loans = Loan.objects.filter(borrower=request.member).select_related('item', 'borrower')
    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        loans = loans.filter(status=status_filter)
    return JsonResponse({'count': loans.count(), 'loans': [l.to_dict() for l in loans]})


@csrf_exempt
@require_http_methods(['GET', 'POST'])
def loans_collection(request):
    """GET 列出全部（管理员），POST 创建借用单。"""
    if request.method == 'POST':
        return create_loan(request)
    return all_loans(request)


@admin_required
@require_http_methods(['GET'])
def all_loans(request):
    loans = Loan.objects.select_related('item', 'borrower')
    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        loans = loans.filter(status=status_filter)
    return JsonResponse({'count': loans.count(), 'loans': [l.to_dict() for l in loans]})


@csrf_exempt
@api_login_required
@require_http_methods(['POST'])
def create_loan(request):
    body = _json(request)
    item_id = body.get('item_id')
    quantity = body.get('quantity', 1)
    purpose = (body.get('purpose') or '').strip()
    due_at = _parse_dt(body.get('due_at') or '')
    start_at = _parse_dt(body.get('start_at') or '') or timezone.now()

    if not item_id:
        return _error('bad_request', '缺少物资 id')
    if not purpose:
        return _error('bad_request', '请说明用途')
    if due_at is None:
        return _error('bad_request', '请给出归还时间')
    if due_at <= timezone.now():
        return _error('bad_request', '归还时间必须晚于现在')

    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        return _error('bad_request', '数量必须是整数')
    if quantity < 1:
        return _error('bad_request', '数量至少为 1')

    with transaction.atomic():
        item = Item.objects.select_for_update().filter(pk=item_id).first()
        if item is None:
            return _error('not_found', '没有找到这个物资', 404)
        if item.status != Item.STATUS_AVAILABLE:
            return _error('conflict', f'{item.name} 当前停借', 409)
        if quantity > item.available:
            return _error('conflict', f'{item.name} 只剩 {item.available} 件可借', 409)

        loan = Loan.objects.create(
            item=item, borrower=request.member, quantity=quantity,
            purpose=purpose, start_at=start_at, due_at=due_at,
        )
        LoanLog.objects.create(loan=loan, action='create', actor=request.member,
                               detail=f'申请借用 {item.name}×{quantity}')

    return JsonResponse({'loan': loan.to_dict()}, status=201)


def _load_loan_for(request, loan_id: int, allow_admin: bool = True):
    loan = Loan.objects.select_related('item', 'borrower').filter(pk=loan_id).first()
    if loan is None:
        return None, _error('not_found', '没有找到这张借用单', 404)
    member = request.member
    if loan.borrower_id != member.pk and not (allow_admin and member.is_admin):
        return None, _error('forbidden', '不能操作别人的借用单', 403)
    return loan, None


@csrf_exempt
@api_login_required
@require_http_methods(['POST'])
def return_loan(request, loan_id: int):
    with transaction.atomic():
        loan, err = _load_loan_for(request, loan_id)
        if err:
            return err
        if loan.status != Loan.STATUS_APPROVED:
            return _error('conflict', '只有已借出的单才能归还', 409)

        loan.status = Loan.STATUS_RETURNED
        loan.returned_at = timezone.now()
        loan.save(update_fields=['status', 'returned_at'])

        item = Item.objects.select_for_update().get(pk=loan.item_id)
        item.available = min(item.total, item.available + loan.quantity)
        item.save(update_fields=['available'])

        LoanLog.objects.create(loan=loan, action='return', actor=request.member,
                               detail=f'归还 {item.name}×{loan.quantity}')

    return JsonResponse({'loan': loan.to_dict()})


@csrf_exempt
@api_login_required
@require_http_methods(['POST'])
def cancel_loan(request, loan_id: int):
    with transaction.atomic():
        loan, err = _load_loan_for(request, loan_id, allow_admin=False)
        if err:
            return err
        if loan.status != Loan.STATUS_PENDING:
            return _error('conflict', '只有待确认的单可以取消', 409)
        loan.status = Loan.STATUS_CANCELLED
        loan.save(update_fields=['status'])
        LoanLog.objects.create(loan=loan, action='cancel', actor=request.member, detail='本人取消申请')
    return JsonResponse({'loan': loan.to_dict()})


@csrf_exempt
@admin_required
@require_http_methods(['POST'])
def approve_loan(request, loan_id: int):
    body = _json(request)
    approve = body.get('approve', True)
    with transaction.atomic():
        loan = Loan.objects.select_related('item', 'borrower').filter(pk=loan_id).first()
        if loan is None:
            return _error('not_found', '没有找到这张借用单', 404)
        if loan.status != Loan.STATUS_PENDING:
            return _error('conflict', '这张单已经处理过了', 409)

        item = Item.objects.select_for_update().get(pk=loan.item_id)
        if not approve:
            loan.status = Loan.STATUS_REJECTED
            loan.save(update_fields=['status'])
            LoanLog.objects.create(loan=loan, action='reject', actor=request.member,
                                   detail=body.get('reason', '管理员拒绝'))
            return JsonResponse({'loan': loan.to_dict()})

        if loan.quantity > item.available:
            return _error('conflict', f'{item.name} 库存不足，无法确认', 409)

        item.available -= loan.quantity
        item.save(update_fields=['available'])
        loan.status = Loan.STATUS_APPROVED
        loan.save(update_fields=['status'])
        LoanLog.objects.create(loan=loan, action='approve', actor=request.member,
                               detail=f'确认借出 {item.name}×{loan.quantity}')

    return JsonResponse({'loan': loan.to_dict()})


@api_login_required
@require_http_methods(['GET'])
def loan_detail(request, loan_id: int):
    loan, err = _load_loan_for(request, loan_id)
    if err:
        return err
    logs = [{'action': l.action, 'action_text': l.get_action_display(),
             'actor': l.actor.display_name, 'detail': l.detail,
             'created_at': l.created_at.isoformat()} for l in loan.logs.select_related('actor')]
    return JsonResponse({'loan': loan.to_dict(), 'logs': logs})


@require_http_methods(['GET'])
def health(request):
    return JsonResponse({'ok': True, 'time': timezone.now().isoformat()})
