from django.urls import path
from . import views


urlpatterns = [
    path('', views.index, name='index'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('registers/', views.register_staff, name='register'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('patients/create/', views.patient_create, name='patient_create'),
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/<int:pk>/', views.patient_detail, name='patient_detail'),
    path('patients/<int:pk>/update/', views.patient_update, name='patient_update'),
    path('patients/<int:pk>/delete/', views.patient_delete, name='patient_delete'),
    path('orders/create/', views.order_create, name='order_create'),
    path('orders/', views.order_list, name='order_list'),
    path("orders/<int:pk>/detail/",views.order_detail,name="order_detail"),
    path("orders/<int:pk>/edit/",views.order_edit,name="order_edit"),
    path("orders/<int:pk>/delete/",views.order_delete,name="order_delete"),
    path(
        'reception/patients/<int:patient_id>/order/',views.order_test_for_patient,name='order_test_for_patient'
    ),


    path('reception/categories/', views.testcategory_list, name='testcategory_list'),
    path('reception/categories/create/', views.testcategory_create, name='testcategory_create'),
     path('reception/tests/', views.test_list, name='test_list'),
    path('reception/tests/create/', views.test_create, name='test_create'),
    path('tests/download-csv/', views.test_list_csv, name='test_list_csv'),

        # ✅ EDIT
    path('tests/<int:pk>/edit/', views.test_edit, name='test_edit'),

    # ✅ DELETE
    path('tests/<int:pk>/delete/', views.test_delete, name='test_delete'),

    path('accountant/billing/', views.billing_queue, name='billing_queue'),
    path('accountant/payments/', views.payment_list, name='payment_list'),
    path('accountant/payments/<int:pk>/', views.payment_detail, name='payment_detail'),
    path('monthly-report/', views.monthly_report, name='monthly_report'),
    path('accountant/test-payment/<int:order_id>/', views.make_payment, name='make_payment'),
    path('monthly-report/pdf/', views.export_monthly_pdf, name='monthly_report_pdf'),
    path('monthly-report/csv/', views.export_monthly_csv, name='monthly_report_csv'),


    path(
    "scientist/orders/",views.scientist_orders,
    name="scientist_orders"
),
    path(
        'scientist/order/<int:order_id>/results/',
        views.enter_results,
        name='enter_results'
    ),
    path(
        'scientist/order/<int:order_id>/approve/',
        views.approve_results,
        name='approve_results'
    ),

    
    path("results/", views.result_report_list, name="result_report_list"),
    path("results/<int:order_id>/", views.result_report_detail, name="result_report_detail"),
    path("results/download-all/csv/",views.download_all_reports_csv,name="download_all_reports_csv"),
    path("results/<int:order_id>/pdf/", views.download_result_pdf, name="report_pdf"),



     path("admin_user/users/", views.admin_user_management, name="admin_user_management"),
    path("admin_user/users/edit/<int:pk>/", views.admin_edit_user, name="admin_edit_user"),
    path("admin_user/users/toggle-status/<int:pk>/", views.toggle_user_status, name="toggle_user_status"),
    path("admin_user/users/reset-password/<int:pk>/", views.admin_reset_password, name="admin_reset_password"),


     path("manager/inventory/", views.inventory_dashboard, name="inventory_dashboard"),



    path('today_test_orders/', views.today_test_orders, name='today_test_orders'),
    path('today-patients/', views.today_patients, name='today_patients'),
    path('today-lab-revenue/', views.today_lab_revenue, name='today_lab_revenue'),

    path(
    "inventory/test-configuration/",
    views.test_inventory_config,
    name="test_inventory_config"
    ),

    path(
        "inventory/test-configuration/<int:test_id>/",
        views.configure_test_inventory,
        name="configure_test_inventory"
    ),

    path(
    "inventory/notifications/",
    views.inventory_notifications,
    name="inventory_notifications"
    ),

    
   
    

    
   
]