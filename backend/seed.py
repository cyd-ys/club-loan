"""演示数据：一个管理员、两个成员、八件物资。

用法：python manage.py shell < seed.py
"""
from django.contrib.auth.models import User

from assets.models import Item, Member

admin_user, created = User.objects.get_or_create(username='admin')
if created:
    admin_user.set_password('admin123456')
    admin_user.save()
Member.objects.get_or_create(
    user=admin_user,
    defaults={'display_name': '林晓', 'role': Member.ROLE_ADMIN, 'department': '器材部'},
)

for username, name, dept in [
    ('chenyu', '陈宇', '宣传部'),
    ('zhaolei', '赵磊', '外联部'),
]:
    u, created = User.objects.get_or_create(username=username)
    if created:
        u.set_password('test123456')
        u.save()
    Member.objects.get_or_create(user=u, defaults={'display_name': name, 'department': dept})

ITEMS = [
    ('投影仪', '投影,投影机,projector', '电子设备', 2, 'A-201 器材柜', '含 HDMI 线，用完请绕好'),
    ('蓝牙音箱', '音箱,音响,speaker', '电子设备', 3, 'A-201 器材柜', ''),
    ('对讲机', '对讲,手台', '电子设备', 6, 'A-202 抽屉', '共 6 台，成对借'),
    ('折叠桌', '桌子,长桌,展台', '家具', 8, 'B-103 储物间', ''),
    ('易拉宝', '展架,立牌,x展架', '宣传物料', 4, 'B-103 储物间', '画面可更换'),
    ('插线板', '排插,插座,拖线板', '电子设备', 10, 'A-201 器材柜', '5 米线'),
    ('摄影灯', '补光灯,打光灯', '电子设备', 2, 'A-203 器材室', '含灯架'),
    ('折叠椅', '椅子,凳子', '家具', 20, 'B-103 储物间', ''),
]

for name, aliases, category, total, location, note in ITEMS:
    Item.objects.get_or_create(
        name=name,
        defaults={
            'aliases': aliases,
            'category': category,
            'total': total,
            'available': total,
            'location': location,
            'note': note,
        },
    )

print('成员:', Member.objects.count(), '物资:', Item.objects.count())
