from django.urls import path

from . import views

urlpatterns = [
    path('health', views.health),
    path('register', views.register),
    path('login', views.login_view),
    path('logout', views.logout_view),
    path('me', views.me),
    path('items', views.list_items),
    path('loans/mine', views.my_loans),
    path('loans', views.loans_collection),
    path('loans/<int:loan_id>', views.loan_detail),
    path('loans/<int:loan_id>/return', views.return_loan),
    path('loans/<int:loan_id>/cancel', views.cancel_loan),
    path('loans/<int:loan_id>/approve', views.approve_loan),
]
