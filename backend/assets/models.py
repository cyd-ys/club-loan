"""数据模型：成员、物资、借用单、操作记录。

四张表的关系：
    User 1—1 Member            （账号与角色）
    Member 1—N Loan            （谁借的）
    Item   1—N Loan            （借了什么）
    Loan   1—N LoanLog         （这张单发生过什么）
"""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


def new_token() -> str:
    return uuid.uuid4().hex


class Member(models.Model):
    ROLE_STUDENT = 'student'
    ROLE_ADMIN = 'admin'
    ROLE_CHOICES = [
        (ROLE_STUDENT, '社团成员'),
        (ROLE_ADMIN, '物资管理员'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='member'
    )
    display_name = models.CharField('姓名', max_length=32)
    role = models.CharField('角色', max_length=16, choices=ROLE_CHOICES, default=ROLE_STUDENT)
    department = models.CharField('部门', max_length=32, blank=True)
    phone = models.CharField('手机号', max_length=20, blank=True)
    api_token = models.CharField('接口令牌', max_length=64, unique=True, default=new_token)

    class Meta:
        verbose_name = '成员'
        verbose_name_plural = '成员'

    def __str__(self) -> str:
        return f'{self.display_name}({self.get_role_display()})'

    @property
    def is_admin(self) -> bool:
        return self.role == self.ROLE_ADMIN


class Item(models.Model):
    STATUS_AVAILABLE = 'available'
    STATUS_BROKEN = 'broken'
    STATUS_CHOICES = [
        (STATUS_AVAILABLE, '可借'),
        (STATUS_BROKEN, '损坏停借'),
    ]

    name = models.CharField('名称', max_length=64)
    aliases = models.CharField(
        '别名', max_length=255, blank=True, help_text='逗号分隔，例如：投影,投影仪,投影机'
    )
    category = models.CharField('分类', max_length=32, blank=True)
    total = models.PositiveIntegerField('总数', default=1)
    available = models.PositiveIntegerField('可借数量', default=1)
    location = models.CharField('存放位置', max_length=64, blank=True)
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default=STATUS_AVAILABLE)
    note = models.TextField('备注', blank=True)

    class Meta:
        verbose_name = '物资'
        verbose_name_plural = '物资'
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name}（可借 {self.available}/{self.total}）'

    def alias_list(self) -> list[str]:
        return [a.strip() for a in self.aliases.replace('，', ',').split(',') if a.strip()]

    def matches(self, query: str) -> bool:
        q = query.strip().lower()
        if not q:
            return True
        return q in self.name.lower() or any(q in a.lower() for a in self.alias_list())


class Loan(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_RETURNED = 'returned'
    STATUS_CANCELLED = 'cancelled'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, '待确认'),
        (STATUS_APPROVED, '已借出'),
        (STATUS_RETURNED, '已归还'),
        (STATUS_CANCELLED, '已取消'),
        (STATUS_REJECTED, '已拒绝'),
    ]

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name='loans', verbose_name='物资')
    borrower = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='loans', verbose_name='借用人')
    quantity = models.PositiveIntegerField('数量', default=1)
    purpose = models.CharField('用途', max_length=128)
    start_at = models.DateTimeField('开始时间', default=timezone.now)
    due_at = models.DateTimeField('归还时间')
    status = models.CharField('状态', max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    returned_at = models.DateTimeField('实际归还时间', null=True, blank=True)

    class Meta:
        verbose_name = '借用单'
        verbose_name_plural = '借用单'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['borrower', 'status'])]

    def __str__(self) -> str:
        return f'#{self.pk} {self.borrower.display_name} 借 {self.item.name}×{self.quantity}'

    @property
    def is_open(self) -> bool:
        return self.status in {self.STATUS_PENDING, self.STATUS_APPROVED}

    def to_dict(self) -> dict:
        return {
            'id': self.pk,
            'item': self.item.name,
            'item_id': self.item_id,
            'quantity': self.quantity,
            'purpose': self.purpose,
            'status': self.status,
            'status_text': self.get_status_display(),
            'start_at': self.start_at.isoformat(),
            'due_at': self.due_at.isoformat(),
            'created_at': self.created_at.isoformat(),
            'borrower': self.borrower.display_name,
        }


class LoanLog(models.Model):
    ACTION_CHOICES = [
        ('create', '创建'),
        ('approve', '确认借出'),
        ('reject', '拒绝'),
        ('return', '归还'),
        ('cancel', '取消'),
    ]

    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name='logs', verbose_name='借用单')
    action = models.CharField('动作', max_length=16, choices=ACTION_CHOICES)
    actor = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='logs', verbose_name='操作人')
    detail = models.TextField('说明', blank=True)
    created_at = models.DateTimeField('时间', auto_now_add=True)

    class Meta:
        verbose_name = '操作记录'
        verbose_name_plural = '操作记录'
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.loan_id} {self.get_action_display()} by {self.actor.display_name}'
