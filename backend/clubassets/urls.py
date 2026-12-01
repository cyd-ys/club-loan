"""项目总路由。

    /api/...   JSON 接口，供 AI / MCP / Agent 调用
    /...       网页界面，给人手动操作（借用、归还、审批）

nginx 把 /club/ 前缀剥掉后转发到 8001，所以网页路由直接挂在根路径。
"""
from django.urls import include, path

urlpatterns = [
    path('api/', include('assets.urls')),
    path('', include('assets.web_urls')),
]
