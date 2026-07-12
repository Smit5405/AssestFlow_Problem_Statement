from django.urls import path
from . import views

urlpatterns = [
    # Dashboard
    path('', views.dashboard, name='dashboard'),
    
    # Auth
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'),
    
    # Org Setup
    path('org-setup/', views.org_setup, name='org_setup'),
    path('org-setup/promote/<int:emp_id>/', views.promote_employee, name='promote_employee'),
    path('org-setup/add-dept/', views.add_department, name='add_department'),
    path('org-setup/edit-dept/', views.edit_department, name='edit_department'),
    path('org-setup/add-category/', views.add_category, name='add_category'),
    
    # Assets Directory
    path('assets/', views.assets, name='assets'),
    path('assets/register/', views.register_asset, name='register_asset'),
    path('assets/<int:asset_id>/history/', views.asset_history, name='asset_history'),
    
    # Allocations & Transfers
    path('allocations/', views.allocations, name='allocations'),
    path('allocations/checkout/', views.checkout_asset, name='checkout_asset'),
    path('allocations/return/', views.return_asset, name='return_asset'),
    path('allocations/transfer/', views.request_transfer, name='request_transfer'),
    path('allocations/transfer/<int:req_id>/<str:action>/', views.process_transfer, name='process_transfer'),
    
    # Resource Bookings
    path('bookings/', views.bookings, name='bookings'),
    path('bookings/create/', views.create_booking, name='create_booking'),
    path('bookings/cancel/<int:booking_id>/', views.cancel_booking, name='cancel_booking'),
    
    # Maintenance Request Management
    path('maintenance/', views.maintenance, name='maintenance'),
    path('maintenance/raise/', views.raise_maintenance, name='raise_maintenance'),
    path('maintenance/approve/', views.approve_maintenance, name='approve_maintenance'),
    path('maintenance/assign/', views.assign_technician, name='assign_technician'),
    path('maintenance/process/<int:req_id>/<str:action>/', views.process_maintenance, name='process_maintenance'),
    path('maintenance/resolve/', views.resolve_maintenance, name='resolve_maintenance'),
    
    # Audit Cycles
    path('audits/', views.audits, name='audits'),
    path('audits/create/', views.create_audit, name='create_audit'),
    path('audits/verify/', views.verify_audit_asset, name='verify_audit_asset'),
    path('audits/close/<int:cycle_id>/', views.close_audit, name='close_audit'),
    
    # Notifications & Activity Logs
    path('notifications-logs/', views.notifications_logs, name='notifications_logs'),
    path('notifications/mark-read/<int:notif_id>/', views.mark_read, name='mark_read'),
    path('notifications/mark-all-read/', views.mark_all_read, name='mark_all_read'),
]
