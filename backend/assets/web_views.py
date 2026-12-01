"""网页界面视图 —— 给人用的手动操作入口。

和 assets/views.py 的分工：
    views.py      纯 JSON 接口，供 AI / MCP / Agent 调用（X-Auth-Token 或 session）
    web_views.py  服务端渲染页面，会员自己点鼠标完成借、还、查（纯 session）

两边共用同一套 models 与业务规则，库存扣减、越权检查的口径保持一致。
所有页面路由都不带结尾斜杠，配合 nginx 的 /club/ 子路径反代。
"""
from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Item, Loan, LoanLog, Member

OPEN_STATUSES = [Loan.STATUS_PENDING, Loan.STATUS_APPROVED]


# ---------------------------------------------------------------- 公共小工具

def _member(request):
    """取当前登录用户的成员档案；没登录或没档案都返回 None。"""
    if request.user.is_authenticated:
        return getattr(request.user, 'member', None)
    return None


def _parse_local(value: str):
    """把 datetime-local 控件传来的 '2026-12-05T18:00' 解析成带时区的 datetime。"""
    if not value:
        return None
    text = value.strip().replace('/', '-')
    for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S',
                '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            return timezone.make_aware(datetime.strptime(text, fmt))
        except ValueError:
            continue
    return None


def _decorate(loans):
    """给每张单补上逾期标记，模板里直接读。"""
    now = timezone.now()
    for loan in loans:
        loan.is_overdue = (
            loan.status == Loan.STATUS_APPROVED and loan.due_at < now
        )
        loan.days_left = None
        if loan.status == Loan.STATUS_APPROVED:
            loan.days_left = (loan.due_at - now).days
    return loans


# ---------------------------------------------------------------- 物资广场

@require_http_methods(['GET', 'POST'])
def index(request):
    member = _member(request)

    if request.method == 'POST':
        if member is None:
            messages.warning(request, '请先登录再提交借用申请')
            return redirect('web_login')
        return _submit_loan(request, member)

    q = request.GET.get('q', '').strip()
    items = list(Item.objects.all())
    if q:
        items = [i for i in items if i.matches(q)]
    categories = sorted({i.category for i in Item.objects.all() if i.category})

    my_open = 0
    if member:
        my_open = Loan.objects.filter(borrower=member, status__in=OPEN_STATUSES).count()

    return render(request, 'assets/index.html', {
        'member': member, 'active': 'index',
        'items': items, 'q': q, 'categories': categories,
        'my_open': my_open,
    })


def _submit_loan(request, member):
    """处理网页上的借用表单。"""
    try:
        item_id = int(request.POST.get('item_id', ''))
    except (TypeError, ValueError):
        messages.error(request, '没有选中要借的物资')
        return redirect('web_index')

    purpose = (request.POST.get('purpose') or '').strip()
    try:
        quantity = int(request.POST.get('quantity') or 1)
    except (TypeError, ValueError):
        quantity = 0
    due_at = _parse_local(request.POST.get('due_at') or '')

    if quantity < 1:
        messages.error(request, '借用数量至少为 1')
        return redirect('web_index')
    if not purpose:
        messages.error(request, '请填写借用用途，方便管理员判断')
        return redirect('web_index')
    if due_at is None:
        messages.error(request, '请填写预计归还时间')
        return redirect('web_index')
    if due_at <= timezone.now():
        messages.error(request, '归还时间必须晚于当前时间')
        return redirect('web_index')

    with transaction.atomic():
        item = Item.objects.select_for_update().filter(pk=item_id).first()
        if item is None:
            messages.error(request, '没有找到这个物资')
            return redirect('web_index')
        if item.status != Item.STATUS_AVAILABLE:
            messages.error(request, f'{item.name} 当前处于停借状态')
            return redirect('web_index')
        if quantity > item.available:
            messages.error(request, f'{item.name} 只剩 {item.available} 件可借')
            return redirect('web_index')

        loan = Loan.objects.create(
            item=item, borrower=member, quantity=quantity,
            purpose=purpose, start_at=timezone.now(), due_at=due_at,
        )
        LoanLog.objects.create(
            loan=loan, action='create', actor=member,
            detail=f'网页提交借用 {item.name}×{quantity}，用途：{purpose}',
        )

    messages.success(
        request,
        f'已提交申请：{item.name}×{quantity}。管理员确认后即可取用，可在「我的借用」查看进度。',
    )
    return redirect('web_my_loans')


# ---------------------------------------------------------------- 我的借用

@require_http_methods(['GET', 'POST'])
def my_loans(request):
    member = _member(request)
    if member is None:
        messages.warning(request, '请先登录')
        return redirect('web_login')

    if request.method == 'POST':
        action = request.POST.get('action', '')
        try:
            loan_id = int(request.POST.get('loan_id', ''))
        except (TypeError, ValueError):
            messages.error(request, '借用单编号不对')
            return redirect('web_my_loans')

        loan = Loan.objects.select_related('item').filter(pk=loan_id).first()
        if loan is None:
            messages.error(request, '没有找到这张借用单')
            return redirect('web_my_loans')
        if loan.borrower_id != member.pk and not member.is_admin:
            messages.error(request, '不能操作别人的借用单')
            return redirect('web_my_loans')

        if action == 'return':
            return _do_return(request, member, loan)
        if action == 'cancel':
            return _do_cancel(request, member, loan)

        messages.error(request, '未知操作')
        return redirect('web_my_loans')

    status_filter = request.GET.get('status', '').strip()
    loans = Loan.objects.filter(borrower=member).select_related('item')
    if status_filter:
        loans = loans.filter(status=status_filter)
    loans = _decorate(list(loans))

    stats = {
        'pending': Loan.objects.filter(borrower=member, status=Loan.STATUS_PENDING).count(),
        'approved': Loan.objects.filter(borrower=member, status=Loan.STATUS_APPROVED).count(),
        'overdue': sum(1 for l in _decorate(list(
            Loan.objects.filter(borrower=member, status=Loan.STATUS_APPROVED))) if l.is_overdue),
    }

    return render(request, 'assets/my_loans.html', {
        'member': member, 'active': 'my',
        'loans': loans, 'status_filter': status_filter,
        'statuses': Loan.STATUS_CHOICES, 'stats': stats,
        'now': timezone.now(),
    })


def _do_return(request, member, loan):
    if loan.status != Loan.STATUS_APPROVED:
        messages.error(request, '只有已借出的单才能归还')
        return redirect('web_my_loans')

    with transaction.atomic():
        loan.status = Loan.STATUS_RETURNED
        loan.returned_at = timezone.now()
        loan.save(update_fields=['status', 'returned_at'])

        item = Item.objects.select_for_update().get(pk=loan.item_id)
        item.available = min(item.total, item.available + loan.quantity)
        item.save(update_fields=['available'])

        LoanLog.objects.create(
            loan=loan, action='return', actor=member,
            detail=f'网页归还 {item.name}×{loan.quantity}',
        )

    messages.success(request, f'已归还 {loan.item.name}×{loan.quantity}，库存已自动回补')
    return redirect('web_my_loans')


def _do_cancel(request, member, loan):
    if loan.status != Loan.STATUS_PENDING:
        messages.error(request, '只有待确认的申请才能取消')
        return redirect('web_my_loans')

    with transaction.atomic():
        loan.status = Loan.STATUS_CANCELLED
        loan.save(update_fields=['status'])
        LoanLog.objects.create(
            loan=loan, action='cancel', actor=member, detail='网页取消申请',
        )

    messages.success(request, '已取消这张申请')
    return redirect('web_my_loans')


@require_http_methods(['GET'])
def loan_detail(request, loan_id: int):
    member = _member(request)
    if member is None:
        messages.warning(request, '请先登录')
        return redirect('web_login')

    loan = Loan.objects.select_related('item', 'borrower').filter(pk=loan_id).first()
    if loan is None:
        messages.error(request, '没有找到这张借用单')
        return redirect('web_my_loans')
    if loan.borrower_id != member.pk and not member.is_admin:
        messages.error(request, '不能查看别人的借用单')
        return redirect('web_my_loans')

    _decorate([loan])
    logs = loan.logs.select_related('actor')

    return render(request, 'assets/loan_detail.html', {
        'member': member, 'active': 'my',
        'loan': loan, 'logs': logs, 'now': timezone.now(),
    })


# ---------------------------------------------------------------- 管理员审批台

@require_http_methods(['GET', 'POST'])
def approvals(request):
    member = _member(request)
    if member is None:
        messages.warning(request, '请先登录')
        return redirect('web_login')
    if not member.is_admin:
        messages.error(request, '只有物资管理员能进入审批台')
        return redirect('web_index')

    if request.method == 'POST':
        action = request.POST.get('action', '')
        try:
            loan_id = int(request.POST.get('loan_id', ''))
        except (TypeError, ValueError):
            messages.error(request, '借用单编号不对')
            return redirect('web_approvals')
        return _do_review(request, member, loan_id, action)

    pending = _decorate(list(
        Loan.objects.filter(status=Loan.STATUS_PENDING).select_related('item', 'borrower')))
    approved = _decorate(list(
        Loan.objects.filter(status=Loan.STATUS_APPROVED).select_related('item', 'borrower')))
    recent = Loan.objects.exclude(status=Loan.STATUS_PENDING).select_related(
        'item', 'borrower')[:20]

    return render(request, 'assets/approvals.html', {
        'member': member, 'active': 'approvals',
        'pending': pending, 'approved': approved, 'recent': recent,
        'stats': {
            'pending': len(pending),
            'approved': len(approved),
            'overdue': sum(1 for l in approved if l.is_overdue),
        },
        'now': timezone.now(),
    })


def _do_review(request, member, loan_id: int, action: str):
    if action not in {'approve', 'reject'}:
        messages.error(request, '未知操作')
        return redirect('web_approvals')

    with transaction.atomic():
        loan = Loan.objects.select_related('item', 'borrower').filter(pk=loan_id).first()
        if loan is None:
            messages.error(request, '没有找到这张借用单')
            return redirect('web_approvals')
        if loan.status != Loan.STATUS_PENDING:
            messages.error(request, '这张单已经处理过了')
            return redirect('web_approvals')

        item = Item.objects.select_for_update().get(pk=loan.item_id)

        if action == 'reject':
            loan.status = Loan.STATUS_REJECTED
            loan.save(update_fields=['status'])
            LoanLog.objects.create(
                loan=loan, action='reject', actor=member,
                detail=(request.POST.get('reason') or '').strip() or '管理员拒绝',
            )
            messages.success(request, f'已拒绝 {loan.borrower.display_name} 的申请')
            return redirect('web_approvals')

        if loan.quantity > item.available:
            messages.error(
                request,
                f'{item.name} 库存不足（仅剩 {item.available} 件），无法确认借出',
            )
            return redirect('web_approvals')

        item.available -= loan.quantity
        item.save(update_fields=['available'])
        loan.status = Loan.STATUS_APPROVED
        loan.save(update_fields=['status'])
        LoanLog.objects.create(
            loan=loan, action='approve', actor=member,
            detail=f'确认借出 {item.name}×{loan.quantity}',
        )

    messages.success(
        request,
        f'已确认借出 {item.name}×{loan.quantity} 给 {loan.borrower.display_name}',
    )
    return redirect('web_approvals')


# ---------------------------------------------------------------- 登录 / 注册

@require_http_methods(['GET', 'POST'])
def login_page(request):
    if _member(request):
        return redirect('web_index')

    error = ''
    if request.method == 'POST':
        demo_key = (request.POST.get('demo_key') or '').strip()
        if demo_key:
            account = _find_demo_account(demo_key)
            if account is None:
                error = '这个演示账号不可用'
            else:
                user = authenticate(request, username=account['username'],
                                    password=account['password'])
                if user is None:
                    error = '演示账号的密码已被改动，请手动登录'
                else:
                    login(request, user)
                    messages.success(request, f'已用演示账号登录：{user.member.display_name}')
                    return redirect('web_index')
        else:
            username = (request.POST.get('username') or '').strip()
            password = request.POST.get('password') or ''
            user = authenticate(request, username=username, password=password)
            if user is None:
                error = '账号或密码不正确'
            elif getattr(user, 'member', None) is None:
                error = '这个账号还没有社团成员档案，请先注册'
            else:
                login(request, user)
                messages.success(request, f'欢迎回来，{user.member.display_name}')
                nxt = request.GET.get('next') or request.POST.get('next') or ''
                return redirect(nxt if nxt.startswith('/') else 'web_index')

    return render(request, 'assets/login.html', {
        'error': error, 'active': 'login',
        'demo_accounts': _demo_accounts(),
    })


def _demo_accounts():
    """演示账号列表；在 settings 里用 DJANGO_DEMO_LOGIN=0 可整体关掉。"""
    if not getattr(settings, 'DEMO_LOGIN_ENABLED', False):
        return []
    return list(getattr(settings, 'DEMO_ACCOUNTS', []))


def _find_demo_account(key: str):
    for account in _demo_accounts():
        if account.get('key') == key:
            return account
    return None


@require_http_methods(['GET', 'POST'])
def register_page(request):
    if _member(request):
        return redirect('web_index')

    error = ''
    form = {'username': '', 'display_name': '', 'department': '', 'phone': ''}
    if request.method == 'POST':
        form['username'] = (request.POST.get('username') or '').strip()
        form['display_name'] = (request.POST.get('display_name') or '').strip()
        form['department'] = (request.POST.get('department') or '').strip()
        form['phone'] = (request.POST.get('phone') or '').strip()
        password = request.POST.get('password') or ''
        password2 = request.POST.get('password2') or ''

        if len(form['username']) < 3:
            error = '账号至少 3 个字符'
        elif len(password) < 6:
            error = '密码至少 6 位'
        elif password != password2:
            error = '两次输入的密码不一致'
        elif User.objects.filter(username=form['username']).exists():
            error = '这个账号已经被注册了'
        else:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=form['username'], password=password)
                member = Member.objects.create(
                    user=user,
                    display_name=form['display_name'] or form['username'],
                    department=form['department'],
                    phone=form['phone'],
                )
            login(request, user)
            messages.success(request, f'注册成功，欢迎 {member.display_name}')
            return redirect('web_index')

    return render(request, 'assets/register.html', {
        'error': error, 'form': form, 'active': 'register',
    })


@require_http_methods(['GET', 'POST'])
def logout_page(request):
    logout(request)
    messages.success(request, '已退出登录')
    return redirect('web_index')
