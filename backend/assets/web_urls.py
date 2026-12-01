"""网页界面路由。

挂在根路径下（clubassets/urls.py 里 include），因为 nginx 已经把 /club/ 前缀
剥掉了，Django 这边看到的就是 / 、/login 这样的干净路径。

注意：全部路由都不带结尾斜杠，避免 APPEND_SLASH 生成缺少 /club 前缀的跳转。
"""
from django.urls import path

from . import web_views

urlpatterns = [
    path('', web_views.index, name='web_index'),
    path('login', web_views.login_page, name='web_login'),
    path('register', web_views.register_page, name='web_register'),
    path('logout', web_views.logout_page, name='web_logout'),
    path('my', web_views.my_loans, name='web_my_loans'),
    path('my/<int:loan_id>', web_views.loan_detail, name='web_loan_detail'),
    path('approvals', web_views.approvals, name='web_approvals'),
]
