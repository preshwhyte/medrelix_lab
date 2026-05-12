from calendar import month_name
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from django.http import HttpResponse
from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash, get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count, F, Q, Prefetch, Value, DecimalField
from django.db import transaction
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from collections import defaultdict

from django.db.models.functions import Coalesce


import logging


logger = logging.getLogger(__name__)

# ==========================================
# LOCAL APP IMPORTS
# ==========================================
from .models import (

    AntibioticResult,
    CultureResult,
    InventoryItem,
    MacroscopyResult,
    MicroscopyResult,
    OrderTest,
    Patient,
    Payment,
    SemenAnalysis,
    Test,
    TestCategory,
    TestOrder,
    User,
    WidalResult,

)

from .forms import (

    AdminResetPasswordForm,
    AdminUserEditForm,
    InventoryForm,
    PatientForm,
    LoginForm,
    PaymentForm,

    StaffRegisterForm,
    TestCategoryForm,
    TestForm,
    TestOrderForm,

)

# ==========================================
# PDF 
# ==========================================
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Table, TableStyle, Spacer
from reportlab.lib.enums import TA_LEFT

import os
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required

from reportlab.platypus import KeepTogether

# Create your views here.

def index(request):
    return render(request, 'base.html')

# -------------------
# LOGIN VIEW
# -------------------
def login_view(request):
    try:
        if request.user.is_authenticated:
            return redirect('dashboard')

        form = LoginForm(request.POST or None)

        if request.method == 'POST':
            if form.is_valid():
                username = form.cleaned_data.get('username')
                password = form.cleaned_data.get('password')

                user = authenticate(request, username=username, password=password)

                if user:
                    login(request, user)
                    return redirect('dashboard')
                else:
                    messages.error(request, "Invalid credentials")

        return render(request, 'auth/login.html', {'form': form})

    except Exception as e:
        messages.error(request, "Login failed due to a system error.")
        return redirect('login')


# -------------------
# LOGOUT VIEW
# -------------------
def logout_view(request):
    try:
        logout(request)
        return redirect('login')
    except Exception as e:
        messages.error(request, "Logout failed.")
        return redirect('login')
    

def register_staff(request):
    try:
        if request.user.role != 'admin':
            messages.error(request, "Access denied.")
            return redirect('dashboard')

        form = StaffRegisterForm(request.POST or None)

        if request.method == 'POST':
            if form.is_valid():
                form.save()
                messages.success(request, "Staff created successfully.")
                return redirect('dashboard')

        return render(request, 'auth/register.html', {'form': form})

    except Exception as e:
        messages.error(request, "An error occurred while creating staff.")
        return redirect('dashboard')

# -------------------
# DASHBOARD
# -------------------


def dashboard(request):
    user = request.user

    context = {}

# ============================================
# SUPER ADMIN DASHBOARD
# ============================================
    
    if user.role == 'admin':
        try:

            # =====================================================
            # CURRENT DATE
            # =====================================================
            today = timezone.localdate()

            # =====================================================
            # USERS
            # =====================================================
            total_users = User.objects.count()

            active_users = User.objects.filter(
                is_active=True
            ).count()

            # =====================================================
            # PATIENTS
            # =====================================================
            total_patients = Patient.objects.count()

            today_patients = Patient.objects.filter(
                created_at__date=today
            ).count()

            # =====================================================
            # LAB ORDERS
            # =====================================================
            total_lab_orders = TestOrder.objects.count()

            today_test_orders = TestOrder.objects.filter(
                created_at__date=today
            ).count()

            pending_lab = TestOrder.objects.filter(
                status='pending'
            ).count()

            processing_lab = TestOrder.objects.filter(
                status='processing'
            ).count()

            awaiting_approval = TestOrder.objects.filter(
                status='awaiting_approval'
            ).count()

            completed_lab = TestOrder.objects.filter(
                status='completed'
            ).count()

            # =====================================================
            # FINANCE
            # =====================================================
            # =====================================================
            # FINANCE
            # =====================================================
            total_revenue = (
                Payment.objects.aggregate(
                    total=Coalesce(Sum('amount'), Value(Decimal('0.00')))
                )['total']
            )

            today_revenue = (
                Payment.objects.filter(
                    date_paid__date=today
                ).aggregate(
                    total=Coalesce(Sum('amount'), Value(Decimal('0.00')))
                )['total']
            )


            # =====================================================
            # FULLY PAID ORDERS (BASED ON PAYMENTS)
            # =====================================================

            paid_orders = TestOrder.objects.annotate(
                paid_amount=Coalesce(
                    Sum('payments__amount'),
                    Value(Decimal('0.00')),
                    output_field=DecimalField()
                )
            )

            fully_paid_orders = paid_orders.filter(
                paid_amount__gte=F('total_amount')
            )


            # =====================================================
            # OUTSTANDING BALANCE (PARTIALLY PAID ORDERS)
            # =====================================================

            partial_orders = TestOrder.objects.annotate(
                paid_amount=Coalesce(
                    Sum('payments__amount'),
                    Value(Decimal('0.00')),
                    output_field=DecimalField()
                ),
                balance=F('total_amount') - F('discount') - Coalesce(
                    Sum('payments__amount'),
                    Value(Decimal('0.00')),
                    output_field=DecimalField()
                )
            ).filter(
                balance__gt=Decimal('0.00')
            )

            total_outstanding_balance = partial_orders.aggregate(
                total=Coalesce(
                    Sum('balance'),
                    Value(Decimal('0.00')),
                    output_field=DecimalField()
                )
            )['total']



            # =====================================================
            # INVENTORY
            # =====================================================
            low_stock_count = InventoryItem.objects.filter(
                quantity__lte=F("minimum_threshold")
            ).count()

            # =====================================================
            # CONTEXT
            # =====================================================
            context = {

                # ================= USERS =================
                'total_users': total_users,
                'active_users': active_users,

                # ================= PATIENTS =================
                'total_patients': total_patients,
                'today_patients': today_patients,

                # ================= LAB =================
                'total_lab_orders': total_lab_orders,
                'today_test_orders_count': today_test_orders,
                'pending_lab': pending_lab,
                'processing_lab': processing_lab,
                'awaiting_approval': awaiting_approval,
                'completed_lab': completed_lab,

                # ================= FINANCE =================
                'total_revenue': total_revenue or Decimal('0.00'),
                'today_revenue': today_revenue or Decimal('0.00'),

                'total_outstanding_balance': total_outstanding_balance or Decimal('0.00'),

                # ================= INVENTORY =================
                'low_stock_count': low_stock_count,
            }

            return render(
                request,
                "dashboard/admin_dashboard.html",
                context
            )

        except Exception as e:

            # Log full error for production/server debugging
            logger.exception(
                f"Admin dashboard failed to load: {str(e)}"
            )

            messages.error(
                request,
                "An error occurred while loading the admin dashboard."
            )

            return redirect('dashboard')
        
            



# RECEPTION DASHBOARD

    elif user.role == 'reception':

        try:

            today = timezone.now().date()

            # =========================
            # TEST ORDERS
            # =========================

            today_test_orders = TestOrder.objects.filter(
                created_at__date=today
            )

            pending_test_orders = TestOrder.objects.filter(
                status="pending"
            )

            processing_orders = TestOrder.objects.filter(
                status="processing"
            )

            awaiting_approval_orders = TestOrder.objects.filter(
                status="awaiting_approval"
            )

            completed_orders = TestOrder.objects.filter(
                status="completed"
            )

            # =========================
            # PAYMENT STATISTICS
            # =========================

            paid_orders = [
                order for order in TestOrder.objects.all()
                if order.payment_status == "Paid"
            ]

            partial_paid_orders = [
                order for order in TestOrder.objects.all()
                if order.payment_status == "Partially Paid"
            ]

            unpaid_orders = [
                order for order in TestOrder.objects.all()
                if order.payment_status == "Unpaid"
            ]

            # =========================
            # TODAY PAYMENTS
            # =========================

            today_payments = Payment.objects.filter(
                date_paid__date=today
            )

            today_revenue = sum(
                payment.amount
                for payment in today_payments
            )

            # =========================
            # RECENT ORDERS
            # =========================

            recent_orders = (
                TestOrder.objects
                .select_related("patient")
                .prefetch_related(
                    "order_tests",
                    "payments"
                )
                .order_by("-created_at")[:10]
            )

            # =========================
            # CONTEXT
            # =========================

            context = {

                # ================= PATIENTS =================

                "total_patients":
                    Patient.objects.count(),

                # ================= TEST ORDERS =================

                "today_test_orders_count":
                    today_test_orders.count(),

                "pending_test_orders":
                    pending_test_orders.count(),

                "processing_orders":
                    processing_orders.count(),

                "awaiting_approval_orders":
                    awaiting_approval_orders.count(),

                "completed_orders":
                    completed_orders.count(),

                # ================= PAYMENTS =================

                "paid_orders_count":
                    len(paid_orders),

                "partial_paid_orders_count":
                    len(partial_paid_orders),

                "unpaid_orders_count":
                    len(unpaid_orders),

                "today_payments_count":
                    today_payments.count(),

                "today_revenue":
                    today_revenue,

                # ================= RECENT ORDERS =================

                "recent_orders":
                    recent_orders,
            }

            return render(
                request,
                'dashboard/reception_dashboard.html',
                context
            )

        except Exception as e:

            messages.error(
                request,
                "An error occurred while loading the reception dashboard."
            )

            # Console Debug
            print("Dashboard Error:", str(e))

            # Log Error
            logger.error(
                f"Reception dashboard error: {str(e)}"
            )

            return redirect('dashboard')



# ACCOUNTANT DASHBOARD
    elif user.role == "accountant":
        


        return render(request, "dashboard/accountant_dashboard.html", context)
    
# SCIENTIST DASHBOARD
    elif user.role == 'scientist':
        try:

            orders = (
                TestOrder.objects
                .select_related('patient')
                .prefetch_related('order_tests')
                .filter(status__in=['collected', 'awaiting_approval'])
                .order_by('-id')[:20]
            )

            context = {
                'orders': orders,
                'total_orders': orders.count(),
            }

            return render(request, 'dashboard/scientist_dashboard.html', context)

        except Exception as e:
            messages.error(request, "An error occurred while loading the scientist dashboard.")
                 # Print to console
            print("Error:", str(e))
            # Log for debugging
            logger.error(f"Login error: {str(e)}")
            return redirect('dashboard')


    # ============================================
    # DEFAULT FALLBACK
    # ============================================
    else:
        messages.warning(request, "No dashboard assigned to your role.")
        return redirect("login")


def patient_create(request):
    # if request.user.role != 'reception':
    #     return redirect('dashboard')

    try:
        form = PatientForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            form.save()
            messages.success(request, "Patient created successfully.")
            return redirect('patient_list')
    except Exception:
        messages.error(request, "Error creating patient.")
        return redirect('patient_list')

    return render(request, 'patients/patient_form.html', {'form': form})


def patient_list(request):
    try:
        query = request.GET.get('q')

        if query:
            patients = Patient.objects.filter(
                Q(first_name__icontains=query) |
                Q(last_name__icontains=query) |
                Q(patient_id__icontains=query)
            ).order_by('-id')  # newest first
        else:
            patients = Patient.objects.all().order_by('-id')  # newest first

        paginator = Paginator(patients, 10)
        page_number = request.GET.get('page')
        patients = paginator.get_page(page_number)

    except Exception:
        patients = []
        messages.error(request, "Error fetching patient list.")

    context = {
        'patients': patients,
        'query': query
    }

    return render(request, 'patients/patient_list.html', context)

@login_required
def patient_detail(request, pk):
    try:
        patient = get_object_or_404(Patient, pk=pk)
        orders = patient.orders.all().order_by('-created_at')
    except Exception:
        messages.error(request, "Unable to retrieve patient details.")
        return redirect('patient_list')

    return render(request, 'patients/patient_detail.html', {
        'patient': patient,
        'orders': orders
    })

@login_required
def patient_update(request, pk):
    try:
        patient = get_object_or_404(Patient, pk=pk)
        form = PatientForm(request.POST or None, instance=patient)
        if request.method == 'POST' and form.is_valid():
            form.save()
            messages.success(request, "Patient updated successfully.")
            return redirect('patient_list')
    except Exception:
        messages.error(request, "Error updating patient.")
        return redirect('patient_list')

    return render(request, 'patients/patient_form.html', {'form': form})


@login_required
def patient_delete(request, pk):
    try:
        patient = get_object_or_404(Patient, pk=pk)
        patient.delete()
        messages.success(request, "Patient deleted successfully.")
    except Exception:
        messages.error(request, "Error deleting patient.")

    return redirect('patient_list')

@login_required
def order_create(request):

    # =========================
    # ACCESS CONTROL
    # =========================
    if request.user.role != 'reception':
        return redirect('dashboard')

    patients = None
    selected_patient = None

    query = request.GET.get('q')
    selected_patient_id = request.GET.get('patient_id')

    try:

        # =========================
        # PATIENT SEARCH
        # =========================
        if query:

            patients = Patient.objects.filter(
                Q(first_name__icontains=query) |
                Q(last_name__icontains=query) |
                Q(patient_id__icontains=query)
            )

        # =========================
        # SELECT PATIENT
        # =========================
        if selected_patient_id:

            selected_patient = get_object_or_404(
                Patient,
                id=selected_patient_id
            )

        # =========================
        # FORM
        # =========================
        form = TestOrderForm(
            request.POST or None
        )

        # =========================
        # CREATE ORDER
        # =========================
        if request.method == 'POST' and form.is_valid():

            patient = get_object_or_404(
                Patient,
                id=request.POST.get('patient')
            )

            # Discount entered from form
            discount = Decimal(
                request.POST.get('discount', 0)
            )

            with transaction.atomic():

                # =========================
                # CREATE ORDER
                # =========================
                order = TestOrder.objects.create(
                    patient=patient,
                    ordered_by=request.user,
                    discount=discount
                )

                # =========================
                # GET SELECTED TESTS
                # =========================
                test_ids = form.cleaned_data['tests']

                tests = Test.objects.filter(
                    id__in=test_ids
                )

                # =========================
                # ADD TESTS TO ORDER
                # =========================
                for test in tests:
                    OrderTest.create_from_test(
                        order,
                        test
                    )

                # =========================
                # CALCULATE TOTAL
                # =========================
                order.calculate_total()

                # =========================
                # VALIDATE DISCOUNT
                # =========================
                if order.discount > order.total_amount:

                    transaction.set_rollback(True)

                    messages.error(
                        request,
                        "Discount cannot exceed total amount."
                    )

                    return redirect(
                        'order_create'
                    )

            # =========================
            # SUCCESS MESSAGE
            # =========================
            messages.success(
                request,
                (
                    f"Order created successfully. "
                    f"Total: ₦{order.total_amount} | "
                    f"Discount: ₦{order.discount} | "
                    f"Final Bill: ₦{order.discounted_total}"
                )
            )

            return redirect('order_list')

    except Exception as e:

        messages.error(
            request,
            f"Error creating order: {str(e)}"
        )

        return redirect('order_list')

    # =========================
    # TEMPLATE
    # =========================
    return render(request, 'orders/order_form.html', {
        'form': form,
        'patients': patients,
        'selected_patient': selected_patient
    })

@login_required
def order_list(request):
    try:
        orders_queryset = TestOrder.objects.all().order_by('-created_at')
    except Exception:
        orders_queryset = []
        messages.error(request, "Error fetching orders.")

    # ================= PAGINATION =================
    paginator = Paginator(orders_queryset, 10)  # 10 orders per page
    page_number = request.GET.get('page')

    try:
        orders = paginator.get_page(page_number)
    except PageNotAnInteger:
        orders = paginator.page(1)
    except EmptyPage:
        orders = paginator.page(paginator.num_pages)

    return render(request, 'orders/order_list.html', {'orders': orders})

@login_required
def order_detail(request, pk):

    try:

        order = get_object_or_404(
            TestOrder.objects.select_related(
                "patient",
                "ordered_by",
                "approved_by"
            ).prefetch_related(
                "order_tests__test",
                "payments"   # important for balance/payment info
            ),
            pk=pk
        )

        return render(request, "orders/order_detail.html", {
            "order": order,

            # optional but useful for templates
            "total_amount": order.total_amount,
            "discount": order.discount,
            "discounted_total": order.discounted_total,
            "total_paid": order.total_paid,
            "balance": order.balance,
            "payment_status": order.payment_status,
        })

    except Exception as e:

        messages.error(
            request,
            f"Error loading order details: {str(e)}"
        )

        return redirect('order_list')

@login_required
def order_edit(request, pk):

    # =========================
    # ACCESS CONTROL
    # =========================
    if request.user.role != "admin":
        return redirect("dashboard")

    try:

        # =========================
        # LOAD ORDER
        # =========================
        order = get_object_or_404(
            TestOrder.objects.prefetch_related(
                "order_tests__test",
                "payments"
            ),
            pk=pk
        )

        form = TestOrderForm()

        # =========================
        # UPDATE ORDER
        # =========================
        if request.method == "POST":

            selected_tests = request.POST.getlist("tests")

            # =========================
            # VALIDATION
            # =========================
            if not selected_tests:
                messages.error(
                    request,
                    "Please select at least one test."
                )
                return redirect("order_edit", pk=order.id)

            with transaction.atomic():

                # =========================
                # DELETE OLD TESTS
                # =========================
                order.order_tests.all().delete()

                # =========================
                # ADD NEW TESTS
                # =========================
                for test_id in selected_tests:

                    test = get_object_or_404(
                        Test,
                        id=test_id
                    )

                    OrderTest.create_from_test(
                        order,
                        test
                    )

                # =========================
                # RECALCULATE TOTAL
                # =========================
                order.calculate_total()

                # =========================
                # SAFETY CHECK (DISCOUNT)
                # =========================
                if order.discount > order.total_amount:

                    messages.error(
                        request,
                        "Existing discount exceeds new total. Please adjust discount."
                    )

                    return redirect(
                        "order_detail",
                        pk=order.id
                    )

            messages.success(
                request,
                "Order updated successfully."
            )

            return redirect(
                "order_detail",
                pk=order.id
            )

    except Exception as e:

        messages.error(
            request,
            f"Error updating order: {str(e)}"
        )

        return redirect("order_list")

    # =========================
    # TEMPLATE
    # =========================
    return render(request, "orders/order_edit.html", {
        "order": order,
        "form": form
    })

@login_required
def order_delete(request, pk):

    if request.user.role != "admin":
        return redirect("dashboard")

    try:
        order = get_object_or_404(
            TestOrder.objects.select_related("patient"),
            pk=pk
        )

        if request.method == "POST":

            from django.db import transaction

            with transaction.atomic():
                # Delete related items first (safe)
                order.order_tests.all().delete()

                # Delete payments if any
                order.payments.all().delete()

                # Delete order
                order.delete()

            messages.success(request, "Order deleted successfully.")
            return redirect("order_list")

    except Exception:
        messages.error(request, "Error deleting order.")
        return redirect("order_list")

    return render(request, "orders/order_confirm_delete.html", {
        "order": order
    })

@login_required
def order_test_for_patient(request, patient_id):
        
    if request.user.role not in ["reception"]:
        messages.error(request, "You do not have permission to add tests.")
        return redirect("dashboard")
    try:
        patient = get_object_or_404(Patient, pk=patient_id)
    except Exception:
        messages.error(request, "Patient not found.")
        return redirect('patient_list')

    form = TestOrderForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        try:
            order = TestOrder.objects.create(
                patient=patient,
                ordered_by=request.user
            )

            # Convert IDs → Test queryset
            test_ids = form.cleaned_data.get('tests', [])
            tests = Test.objects.filter(id__in=test_ids)

            # Panel-aware creation
            for test in tests:
                OrderTest.create_from_test(order, test)

            # Calculate total after panel expansion
            order.calculate_total()

            messages.success(request, "Test order created successfully.")
            return redirect('patient_detail', pk=patient.id)
        except Exception:
            messages.error(request, "Failed to create test order.")

    return render(request, 'reception/order_test.html', {
        'form': form,
        'patient': patient
    })

# -----------------------------
# TEST CATEGORY & TESTS
# -----------------------------
@login_required
def testcategory_list(request):
    try:
        
        categories = TestCategory.objects.all()
    except Exception:
        messages.error(request, "Error retrieving test categories.")
        categories = []
    return render(request, 'reception/testcategory_list.html', {'categories': categories})


@login_required
def testcategory_create(request):
    # Allow only manager and admin
    if request.user.role not in [ "admin"]:
        messages.error(request, "You do not have permission to access this page.")
        return redirect("dashboard")

    form = TestCategoryForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            form.save()
            messages.success(request, "Test category added successfully.")
            return redirect("testcategory_list")
        except Exception:
            messages.error(request, "Error saving test category.")

    return render(request, "reception/testcategory_form.html", {"form": form})

@login_required
def test_list(request):
    query = request.GET.get("q", "").strip()  # Get search query
    try:
        tests = Test.objects.select_related("category", "parent_panel").order_by("-id")

        if query:
            tests = tests.filter(name__icontains=query)  # Search by test name

        # Pagination
        paginator = Paginator(tests, 10)
        page = request.GET.get("page")
        try:
            tests_page = paginator.get_page(page)
        except PageNotAnInteger:
            tests_page = paginator.page(1)
        except EmptyPage:
            tests_page = paginator.page(paginator.num_pages)
    except Exception:
        messages.error(request, "Error retrieving tests.")
        tests_page = []

    return render(request, "reception/test_list.html", {"tests": tests_page})

@login_required
def test_list_csv(request):
    try:
        # Fetch all tests with related category and parent_panel
        tests = Test.objects.select_related("category", "parent_panel").order_by("-id")

        # Create HTTP response for CSV
        response = HttpResponse(content_type="text/csv")
        response['Content-Disposition'] = 'attachment; filename="tests.csv"'

        writer = csv.writer(response)

        # CSV Header
        writer.writerow(["ID", "Name", "Category", "Parent Panel", "Price"])

        # CSV rows
        for test in tests:
            writer.writerow([
                test.id,
                test.name,
                test.category.name if test.category else "",
                test.parent_panel.name if test.parent_panel else "",
                float(test.price) if test.price else "",
                
            ])

        return response

    except Exception as e:
        # Return error info (helps debug)
        return HttpResponse(f"Error generating CSV: {str(e)}", content_type="text/plain")

@login_required
def test_create(request):
    if request.user.role not in ["admin"]:
        messages.error(request, "You do not have permission to add tests.")
        return redirect("dashboard")

    form = TestForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            test = form.save(commit=False)
            if test.test_type == "panel":
                test.parent_panel = None
            test.save()
            messages.success(request, "Test added successfully.")
            return redirect("test_list")
        except Exception:
            messages.error(request, "Error saving test.")

    return render(request, "reception/test_form.html", {"form": form})

@login_required
def test_edit(request, pk):

    if request.user.role not in ["admin"]:
        messages.error(request, "You do not have permission to edit tests.")
        return redirect("dashboard")

    test = get_object_or_404(Test, pk=pk)

    form = TestForm(request.POST or None, instance=test)

    if request.method == "POST" and form.is_valid():
        try:
            test = form.save(commit=False)

            # 🔥 Ensure panels don’t have parent_panel
            if test.test_type == "panel":
                test.parent_panel = None

            test.save()
            messages.success(request, "Test updated successfully.")
            return redirect("test_list")

        except Exception:
            messages.error(request, "Error updating test.")

    return render(request, "reception/test_form.html", {
        "form": form,
        "edit": True   # 👈 flag for template
    })

@login_required
def test_delete(request, pk):

    if request.user.role not in ["admin"]:
        messages.error(request, "You do not have permission to delete tests.")
        return redirect("dashboard")

    test = get_object_or_404(Test, pk=pk)

    if request.method == "POST":
        try:
            test.delete()
            messages.success(request, "Test deleted successfully.")
            return redirect("test_list")
        except Exception:
            messages.error(request, "Error deleting test.")
            return redirect("test_list")

    return render(request, "reception/test_confirm_delete.html", {
        "test": test
    })


@login_required
def billing_queue(request):
    if request.user.role != 'reception':
        return redirect('dashboard')

    try:
        orders = TestOrder.objects.select_related(
            'patient'
        ).prefetch_related('payments').order_by('-created_at')

        # ================= PAGINATION =================
        paginator = Paginator(orders, 10)  # 🔥 10 orders per page
        page = request.GET.get('page')

        try:
            orders_page = paginator.get_page(page)
        except PageNotAnInteger:
            orders_page = paginator.get_page(1)
        except EmptyPage:
            orders_page = paginator.get_page(paginator.num_pages)

    except Exception:
        messages.error(request, "Unable to load billing queue. Please try again.")
        orders_page = []

    return render(request, 'accountant/billing_queue.html', {
        'orders': orders_page
    })

@login_required
def payment_list(request):
    if request.user.role not in ["reception", "admin"]:
        return redirect("dashboard")

    selected_date = None
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    try:
        payments = Payment.objects.select_related(
            'order',
            'received_by'
        ).order_by('-date_paid')

        # ================= DATE FILTERING =================
        if start_date and end_date:
            try:
                start = datetime.strptime(start_date, "%Y-%m-%d")
                end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

                payments = payments.filter(
                    date_paid__gte=start,
                    date_paid__lt=end
                )
            except ValueError:
                messages.warning(request, "Invalid date range. Showing all payments.")

        elif start_date:
            try:
                selected_date = datetime.strptime(start_date, "%Y-%m-%d").date()
                payments = payments.filter(
                    date_paid__gte=selected_date,
                    date_paid__lt=selected_date + timedelta(days=1)
                )
            except ValueError:
                messages.warning(request, "Invalid date format.")

        # ================= PAGINATION =================
        paginator = Paginator(payments, 10)
        page = request.GET.get('page')

        try:
            payments_page = paginator.get_page(page)
        except PageNotAnInteger:
            payments_page = paginator.get_page(1)
        except EmptyPage:
            payments_page = paginator.get_page(paginator.num_pages)

        # ================= TODAY REVENUE =================
        today = timezone.now().date()
        today_total = Payment.objects.filter(
            date_paid__date=today
        ).aggregate(total=Sum('amount'))['total'] or 0

    except Exception:
        messages.error(request, "Unable to load payments. Please try again.")
        payments_page = []
        today_total = 0

    return render(request, 'accountant/payment_list.html', {
        'payments': payments_page,
        'today_total': today_total,
        'selected_date': selected_date,
        'start_date': start_date,
        'end_date': end_date,
    })

@login_required
def make_payment(request, order_id):

    # Restrict access
    if request.user.role != 'reception':
        return redirect('dashboard')

    try:
        # =========================
        # FETCH ORDER
        # =========================
        order = get_object_or_404(
            TestOrder.objects.select_related(
                "patient",
                "ordered_by",
                "approved_by"
            ).prefetch_related(
                "order_tests__test",
                "payments"
            ),
            id=order_id
        )

        # =========================
        # PAYMENT SUMMARY
        # =========================
        total_amount = order.total_amount
        discount = order.discount
        discounted_total = order.discounted_total
        total_paid = order.total_paid
        balance = order.balance

        # =========================
        # HANDLE FORM SUBMISSION
        # =========================
        if request.method == 'POST':

            form = PaymentForm(request.POST)

            if form.is_valid():

                amount = form.cleaned_data['amount']
                method = form.cleaned_data['payment_method']

                # =========================
                # CHECK IF FULLY PAID
                # =========================
                if balance <= 0:
                    messages.info(
                        request,
                        "This order has already been fully paid."
                    )
                    return redirect('billing_queue')

                # =========================
                # PREVENT OVERPAYMENT
                # =========================
                if amount > balance:
                    messages.error(
                        request,
                        f"Payment exceeds remaining balance of ₦{balance}."
                    )
                    return redirect(
                        'make_payment',
                        order_id=order.id
                    )

                # =========================
                # SAVE PAYMENT
                # =========================
                payment = form.save(commit=False)
                payment.order = order
                payment.received_by = request.user
                payment.payment_method = method
                payment.save()

                # =========================
                # RECALCULATE VALUES
                # =========================
                new_total_paid = order.total_paid
                new_balance = order.balance

                # =========================
                # SUCCESS MESSAGES
                # =========================
                if new_balance > 0:

                    messages.success(
                        request,
                        (
                            f"Partial payment recorded successfully. "
                            f"Remaining balance: ₦{new_balance}"
                        )
                    )

                else:

                    messages.success(
                        request,
                        "Full payment completed successfully."
                    )

                return redirect('payment_list')

        else:
            form = PaymentForm()

    except Exception as e:

        messages.error(
            request,
            f"Error processing payment: {str(e)}"
        )

        return redirect('billing_queue')

    # =========================
    # RENDER PAGE
    # =========================
    return render(request, 'accountant/make_payment.html', {
        'order': order,
        'form': form,

        # Billing Summary
        'total_amount': total_amount,
        'discount': discount,
        'discounted_total': discounted_total,
        'total_paid': total_paid,
        'balance': balance,
    })



@login_required
def payment_detail(request, pk):

    # =========================
    # ACCESS CONTROL
    # =========================
    if request.user.role != 'reception':
        return redirect('dashboard')

    try:

        # =========================
        # FETCH PAYMENT
        # =========================
        payment = get_object_or_404(
            Payment.objects.select_related(
                'order',
                'received_by',
                'order__patient'
            ).prefetch_related(
                'order__order_tests__test',
                'order__order_tests__parent_panel',
                'order__payments'
            ),
            pk=pk
        )

        order = payment.order

        # =========================
        # GROUP TESTS
        # =========================
        grouped_tests = defaultdict(list)

        for item in order.order_tests.all():
            grouped_tests[item.parent_panel].append(item)

        processed_data = []

        # =========================
        # PROCESS PANELS & TESTS
        # =========================
        for panel, items in grouped_tests.items():

            # PANEL TESTS
            if panel:

                total = sum(
                    (i.price for i in items),
                    Decimal('0.00')
                )

                processed_data.append({
                    'type': 'panel',
                    'name': panel.name,
                    'items': items,
                    'total': total
                })

            # SINGLE TESTS
            else:

                for i in items:

                    processed_data.append({
                        'type': 'single',
                        'name': i.test.name,
                        'total': i.price
                    })

        # =========================
        # PAYMENT SUMMARY
        # =========================
        context = {

            # Payment
            'payment': payment,
            'order': order,

            # Tests
            'processed_data': processed_data,

            # Billing Summary
            'total_amount': order.total_amount,
            'discount': order.discount,
            'discounted_total': order.discounted_total,
            'total_paid': order.total_paid,
            'balance': order.balance,
            'payment_status': order.payment_status,
        }

        return render(
            request,
            'accountant/payment_detail.html',
            context
        )

    except Exception as e:

        messages.error(
            request,
            f"Unable to load payment details: {str(e)}"
        )

        return redirect('payment_list')


@login_required
def monthly_report(request):
    if request.user.role != 'reception':
        return redirect('dashboard')

    today = timezone.now()
    month = request.GET.get('month')
    year = request.GET.get('year')

    try:
        month = int(month) if month else today.month
    except (ValueError, TypeError):
        month = today.month
        messages.warning(request, "Invalid month value. Defaulting to current month.")

    try:
        year = int(year) if year else today.year
    except (ValueError, TypeError):
        year = today.year
        messages.warning(request, "Invalid year value. Defaulting to current year.")

    months = [(i, month_name[i]) for i in range(1, 13)]

    try:
        payments = Payment.objects.filter(
            date_paid__year=year,
            date_paid__month=month
        ).select_related('order', 'received_by')

        totals = payments.aggregate(
            total_revenue=Sum('amount'),
            transactions=Count('id')
        )

        total_revenue = totals['total_revenue'] or 0
        total_transactions = totals['transactions'] or 0

        cash_total = payments.filter(payment_method='cash').aggregate(
            total=Sum('amount')
        )['total'] or 0

        pos_total = payments.filter(payment_method='pos').aggregate(
            total=Sum('amount')
        )['total'] or 0

        transfer_total = payments.filter(payment_method='transfer').aggregate(
            total=Sum('amount')
        )['total'] or 0

        # =====================================================
        # OUTSTANDING BALANCE (PARTIAL PAYMENTS)
        # =====================================================

        partial_orders = TestOrder.objects.annotate(
            paid_amount=Coalesce(
                Sum('payments__amount'),
                Value(Decimal('0.00')),
                output_field=DecimalField()
            ),
            net_total=F('total_amount') - F('discount'),
            balance=(
                F('total_amount') -
                F('discount') -
                Coalesce(
                    Sum('payments__amount'),
                    Value(Decimal('0.00')),
                    output_field=DecimalField()
                )
            )
        ).filter(
            balance__gt=0,
            payments__date_paid__year=year,
            payments__date_paid__month=month
        ).distinct()

        total_outstanding_balance = partial_orders.aggregate(
            total=Coalesce(
                Sum('balance'),
                Value(Decimal('0.00')),
                output_field=DecimalField()
            )
        )['total']

    except Exception:
        messages.error(request, "Error fetching monthly report.")
        payments = []
        total_revenue = 0
        total_transactions = 0
        cash_total = 0
        pos_total = 0
        transfer_total = 0
        total_outstanding_balance = 0

    return render(request, 'accountant/monthly_report.html', {
        'payments': payments,
        'month': month,
        'year': year,
        'months': months,
        'total_revenue': total_revenue,
        'total_transactions': total_transactions,
        'cash_total': cash_total,
        'pos_total': pos_total,
        'transfer_total': transfer_total,
        'total_outstanding_balance': total_outstanding_balance,
    })



@login_required
def scientist_orders(request):

    try:

        # =========================
        # ACCESS CONTROL
        # =========================
        if request.user.role != "scientist":
            return redirect("dashboard")

        # =========================
        # GET ORDERS
        # =========================
        orders_queryset = (
            TestOrder.objects
            .select_related('patient')
            .prefetch_related(
                'order_tests',
                'payments'
            )
            .filter(
                status__in=[
                    'collected',
                    'awaiting_approval'
                ]
            )
            .order_by('-id')
        )

        # =========================
        # ALLOW PARTIAL PAYMENTS
        # =========================
        orders_list = [
            order for order in orders_queryset
            if order.total_paid > 0
        ]

        # =========================
        # PAGINATION
        # =========================
        paginator = Paginator(
            orders_list,
            25
        )

        page_number = request.GET.get("page")

        orders = paginator.get_page(
            page_number
        )

        context = {
            "orders": orders,
        }

        return render(
            request,
            "scientist/scientist_orders.html",
            context
        )

    except Exception as e:

        messages.error(
            request,
            f"An error occurred while loading scientist orders: {str(e)}"
        )

        return redirect("dashboard")

# -----------------------------
# RESULT REPORTS
# -----------------------------


@login_required
def result_report_list(request):
    reports = TestOrder.objects.filter(
        status="approved"
    ).select_related(
        "patient",
        "approved_by"
    ).order_by("-approved_at")

    # 🔎 Search by Patient ID
    patient_id = request.GET.get("patient_id")
    if patient_id:
        reports = reports.filter(
            patient__patient_id__icontains=patient_id
        )

    # 📅 Filter by date range
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    try:
        if start_date:
            reports = reports.filter(approved_at__date__gte=start_date)
        if end_date:
            reports = reports.filter(approved_at__date__lte=end_date)
    except ValueError:
        messages.error(request, "Invalid date format provided.")
        return redirect("result_report_list")

    # PAGINATION
    paginator = Paginator(reports, 20)
    page_number = request.GET.get("page")
    try:
        reports = paginator.get_page(page_number)
    except Exception:
        reports = paginator.page(1)

    context = {
        "reports": reports,
        "patient_id": patient_id,
        "start_date": start_date,
        "end_date": end_date
    }

    return render(request, "reports/report_list.html", context)


@login_required
def result_report_detail(request, order_id):
    try:
        # ✅ Only fetch approved orders
        order = get_object_or_404(
            TestOrder.objects.select_related("patient", "approved_by"),
            id=order_id,
            status="approved"
        )

        # ✅ Fetch tests (SAFE)
        order_tests = order.order_tests.select_related(
            "test",
            "parent_panel"
        ).prefetch_related(
            "culture__antibiotics"
        )

        # =====================================================
        # ✅ FIX: Attach ALL related lab components properly
        # (INCLUDING semen analysis from approve_results logic)
        # =====================================================
        for ot in order_tests:

            test_name = ot.test.name.lower()

            # ----------------------------
            # 🧪 SEMEN ANALYSIS (MISSING FIX)
            # ----------------------------
            if 'semen analysis' in test_name:
                ot.semen_analysis = getattr(ot, 'semen_analysis', None)

                ot.microscopy = None
                ot.macroscopy = None
                ot.culture = None
                ot.widal_result = None

            # ----------------------------
            # 🧪 MCS TEST HANDLING
            # ----------------------------
            elif 'mcs' in test_name:

                if any(x in test_name for x in ['urethral swab', 'ear swab']):
                    ot.microscopy = None
                else:
                    ot.microscopy = getattr(ot, 'microscopy', None)

                if any(x in test_name for x in ['urine', 'semen']):
                    ot.macroscopy = getattr(ot, 'macroscopy', None)
                else:
                    ot.macroscopy = None

                ot.culture = getattr(ot, 'culture', None)
                ot.widal_result = None
                ot.semen_analysis = None

            # ----------------------------
            # 🧪 WIDAL TEST HANDLING
            # ----------------------------
            elif 'widal' in test_name:

                ot.widal_result = getattr(ot, 'widal_result', None)

                ot.microscopy = None
                ot.macroscopy = None
                ot.culture = None
                ot.semen_analysis = None

            # ----------------------------
            # 🧪 NORMAL TESTS
            # ----------------------------
            else:
                ot.microscopy = None
                ot.macroscopy = None
                ot.culture = None
                ot.widal_result = None
                ot.semen_analysis = None

    except Exception as e:
        print("Error in result_report_detail:", e)
        messages.error(request, "Requested report not found.")
        return redirect("result_report_list")

    return render(request, "reports/report_detail.html", {
        "order": order,
        "order_tests": order_tests
    })

@login_required
def download_all_reports_csv(request):
    try:
        # ✅ Get all approved orders
        orders = TestOrder.objects.filter(
            status="approved"
        ).select_related(
            "patient",
            "approved_by"
        ).prefetch_related(
            "order_tests__test"
        )

        response = HttpResponse(content_type="text/csv")
        response['Content-Disposition'] = 'attachment; filename="All_Patient_Reports.csv"'

        writer = csv.writer(response)

        # ==========================================
        # 🔥 CSV HEADER
        # ==========================================
        writer.writerow([
            "Patient Name",
            "Patient ID",
            "Order ID",
            "Test",
            "Result",
            "Unit",
            "Reference Range",
            "Abnormal",
            "Remark",
            "Approved By",
            "Approved Date"
        ])

        # ==========================================
        # 🔥 LOOP THROUGH ALL ORDERS
        # ==========================================
        for order in orders:
            for ot in order.order_tests.all():
                writer.writerow([
                    f"{order.patient.last_name} {order.patient.first_name}",
                    order.patient.patient_id,
                    order.id,
                    ot.test.name,
                    ot.result or "",
                    ot.unit or "",
                    ot.reference_range or "",
                    "YES" if ot.is_abnormal else "NO",
                    order.remark or "",
                    order.approved_by.username if order.approved_by else "",
                    order.approved_at.strftime("%d %b %Y %H:%M") if order.approved_at else ""
                ])

        return response

    except Exception as e:
        messages.error(request, f"Error exporting CSV: {str(e)}")
        return redirect("result_report_list")



# =====================================================
# result
# =====================================================

@login_required
def enter_results(request, order_id):
    try:
        if request.user.role != 'scientist':
            return redirect('dashboard')

        order = get_object_or_404(TestOrder, id=order_id)

        if order.total_paid <= 0:
            messages.error(
                request,"This order requires payment before processing.")

        if order.status == 'approved':
            messages.warning(request, "This result has already been approved.")
            return redirect('dashboard')

        order_tests = order.order_tests.select_related('test', 'parent_panel')

        # ============================
        # ✅ CENTRALIZED ANTIBIOTIC LIST
        # ============================
        antibiotics_list = [
            "Ciprofloxacin", "Ampicillin", "Gentamicin", "Nitrofurantoin",
            "Ceftriaxone", "Ofloxacin", "Levofloxacin", "Amoxicillin",
            "Ceftazidime", "Cefuroxime", "Streptomycin", "Erythromycin",
            "Azithromycin", "Cotrimoxazole"
        ]

        if request.method == "POST":

            for ot in order_tests:
                test_name = ot.test.name.lower()


                


                # =====================================================
                # 🧪 MCS TEST HANDLER
                # =====================================================
                if 'mcs' in test_name:

                    # -------- MICROSCOPY --------
                    if not any(x in test_name for x in ['urethral swab', 'ear swab', 'blood culture']):
                        microscopy, _ = MicroscopyResult.objects.get_or_create(order_test=ot)
                        microscopy.pus_cells = request.POST.get(f"pus_{ot.id}")
                        microscopy.rbc = request.POST.get(f"rbc_{ot.id}")
                        microscopy.epithelial_cells = request.POST.get(f"epi_{ot.id}")
                        microscopy.casts = request.POST.get(f"casts_{ot.id}")
                        microscopy.crystals = request.POST.get(f"crystals_{ot.id}")
                        microscopy.yeast_cells = request.POST.get(f"yeast_{ot.id}")
                        microscopy.gram_reaction = request.POST.get(f"gram_{ot.id}")
                        microscopy.save()

                    # -------- MACROSCOPY --------
                    if any(x in test_name for x in ['urine', 'semen']):
                        macroscopy, _ = MacroscopyResult.objects.get_or_create(order_test=ot)
                        macroscopy.appearance = request.POST.get(f"appearance_{ot.id}")
                        macroscopy.color = request.POST.get(f"color_{ot.id}")
                        macroscopy.turbidity = request.POST.get(f"turbidity_{ot.id}")
                        macroscopy.save()

                    # -------- CULTURE --------
                    culture, _ = CultureResult.objects.get_or_create(order_test=ot)
                    culture.organism = request.POST.get(f"organism_{ot.id}")
                    culture.growth = request.POST.get(f"growth_{ot.id}")
                    culture.save()

                    # -------- ANTIBIOTICS --------
                    AntibioticResult.objects.filter(culture=culture).delete()

                    for ab in antibiotics_list:
                        value = request.POST.get(f"{ab}_{ot.id}")
                        if value:
                            AntibioticResult.objects.create(
                                culture=culture,
                                antibiotic=ab,
                                result=value
                            )

                # =====================================================
                # 🧪 WIDAL TEST HANDLER
                # =====================================================
                elif 'widal' in test_name:

                    widal, _ = WidalResult.objects.get_or_create(order_test=ot)

                    # -------- TITERS --------
                    widal.s_typhi_o = request.POST.get(f"typhi_o_{ot.id}")
                    widal.s_typhi_h = request.POST.get(f"typhi_h_{ot.id}")

                    widal.s_paratyphi_a_o = request.POST.get(f"para_a_o_{ot.id}")
                    widal.s_paratyphi_a_h = request.POST.get(f"para_a_h_{ot.id}")

                    widal.s_paratyphi_b_o = request.POST.get(f"para_b_o_{ot.id}")
                    widal.s_paratyphi_b_h = request.POST.get(f"para_b_h_{ot.id}")

                    widal.s_paratyphi_c_o = request.POST.get(f"para_c_o_{ot.id}")
                    widal.s_paratyphi_c_h = request.POST.get(f"para_c_h_{ot.id}")

                    # -------- COMMENT --------
                    widal.comment = request.POST.get(f"comment_{ot.id}")

                    # -------- SIGNIFICANCE CHECK --------
                    def is_high(value):
                        try:
                            return int(value.split(":")[1]) >= 160
                        except:
                            return False

                    widal.is_significant = any([
                        is_high(widal.s_typhi_o),
                        is_high(widal.s_typhi_h),
                        is_high(widal.s_paratyphi_a_o),
                        is_high(widal.s_paratyphi_a_h),
                        is_high(widal.s_paratyphi_b_o),
                        is_high(widal.s_paratyphi_b_h),
                    ])

                    widal.save()

                # =====================================================
                # 🧪 SEMEN ANALYSIS HANDLER
                # =====================================================
                elif 'semen analysis' in test_name:

                    semen, _ = SemenAnalysis.objects.get_or_create(
                        order_test=ot
                    )

                    # ============================
                    # PATIENT INFO
                    # ============================
                    semen.days_of_abstinence = request.POST.get(
                        f"days_of_abstinence_{ot.id}"
                    )

                    semen.method_of_production = request.POST.get(
                        f"method_of_production_{ot.id}"
                    )

                    # ============================
                    # TIMINGS
                    # ============================
                    semen.time_of_production = request.POST.get(
                        f"time_of_production_{ot.id}"
                    )

                    semen.time_received = request.POST.get(
                        f"time_received_{ot.id}"
                    )

                    semen.time_processed = request.POST.get(
                        f"time_processed_{ot.id}"
                    )

                    # ============================
                    # PHYSICAL EXAMINATION
                    # ============================
                    semen.volume = request.POST.get(
                        f"volume_{ot.id}"
                    )

                    semen.colour = request.POST.get(
                        f"colour_{ot.id}"
                    )

                    semen.ph = request.POST.get(
                        f"ph_{ot.id}"
                    )

                    semen.viscosity = request.POST.get(
                        f"viscosity_{ot.id}"
                    )

                    semen.liquefaction_time = request.POST.get(
                        f"liquefaction_time_{ot.id}"
                    )

                    # ============================
                    # MICROSCOPY
                    # ============================
                    semen.pus_cells = request.POST.get(
                        f"pus_cells_{ot.id}"
                    )

                    semen.yeast_cells = request.POST.get(
                        f"yeast_cells_{ot.id}"
                    )

                    semen.epithelial_cells = request.POST.get(
                        f"epithelial_cells_{ot.id}"
                    )

                    semen.rbc = request.POST.get(
                        f"rbc_{ot.id}"
                    )

                    # ============================
                    # SPERM ANALYSIS
                    # ============================
                    semen.sperm_cell_concentration = request.POST.get(
                        f"sperm_concentration_{ot.id}"
                    )

                    semen.total_sperm_cell_count = request.POST.get(
                        f"total_sperm_count_{ot.id}"
                    )

                    semen.motility_active = request.POST.get(
                        f"motility_active_{ot.id}"
                    )

                    semen.motility_sluggish = request.POST.get(
                        f"motility_sluggish_{ot.id}"
                    )

                    semen.motility_non_motile = request.POST.get(
                        f"motility_non_motile_{ot.id}"
                    )

                    semen.morphology_normal = request.POST.get(
                        f"morphology_normal_{ot.id}"
                    )

                    # ============================
                    # COMMENT
                    # ============================
                    semen.comment = request.POST.get(
                        f"comment_{ot.id}"
                    )

                    semen.save()

                # =====================================================
                # 🧪 NORMAL TESTS
                # =====================================================
                else:
                    result_value = request.POST.get(f"result_{ot.id}")

                    if result_value:
                        ot.result = result_value
                        ot.is_abnormal = False

                        if ot.reference_range:
                            try:
                                low, high = map(float, ot.reference_range.split('-'))
                                result_float = float(result_value)

                                if result_float < low or result_float > high:
                                    ot.is_abnormal = True

                            except ValueError:
                                pass

                        ot.save()

            # ============================
            # FINALIZE ORDER
            # ============================
            order.status = "awaiting_approval"
            order.save()

            messages.success(request, "Results submitted. Awaiting approval.")
            return redirect('approve_results', order.id)

        return render(request, "scientist/enter_results.html", {
            "order": order,
            "order_tests": order_tests,
            "antibiotics_list": antibiotics_list
        })

    except Exception as e:
        print("Error in enter_results:", e)
        messages.error(request, "Unable to submit results. Please try again.")
        return redirect('dashboard')

@login_required
def approve_results(request, order_id):
    try:
        if request.user.role != 'scientist':
            return redirect('dashboard')

        order = get_object_or_404(TestOrder, id=order_id)

        # ============================
        # ✅ Must be awaiting approval
        # ============================
        if order.status != 'awaiting_approval':
            messages.warning(request, "This order is not awaiting approval.")
            return redirect('dashboard')

        # ============================
        # ✅ Fetch tests
        # ============================
        order_tests = order.order_tests.select_related(
            'test',
            'parent_panel'
        ).prefetch_related(
            'culture__antibiotics'
        )

        # ============================
        # ✅ Attach related objects safely
        # ============================
        for ot in order_tests:
            test_name = ot.test.name.lower()

            # ----------------------------
            # 🧪 SEMEN ANALYSIS HANDLING
            # ----------------------------
            if 'semen analysis' in test_name:

                ot.semen_analysis = getattr(ot, 'semen_analysis', None)

                # ensure others are None
                ot.microscopy = None
                ot.macroscopy = None
                ot.culture = None
                ot.widal_result = None

            # ----------------------------
            # 🧪 MCS TEST HANDLING
            # ----------------------------
            elif 'mcs' in test_name:

                # ❌ Remove microscopy for urethral & ear swab
                if any(x in test_name for x in ['urethral swab', 'ear swab']):
                    ot.microscopy = None
                else:
                    ot.microscopy = getattr(ot, 'microscopy', None)

                # ✅ Macroscopy only for urine & semen
                if any(x in test_name for x in ['urine', 'semen']):
                    ot.macroscopy = getattr(ot, 'macroscopy', None)
                else:
                    ot.macroscopy = None

                ot.culture = getattr(ot, 'culture', None)
                ot.widal_result = None
                ot.semen_analysis = None

            # ----------------------------
            # 🧪 WIDAL TEST HANDLING
            # ----------------------------
            elif 'widal' in test_name:

                ot.widal_result = getattr(ot, 'widal_result', None)

                # ensure others are None
                ot.microscopy = None
                ot.macroscopy = None
                ot.culture = None
                ot.semen_analysis = None

            # ----------------------------
            # 🧪 NORMAL TESTS
            # ----------------------------
            else:
                ot.microscopy = None
                ot.macroscopy = None
                ot.culture = None
                ot.widal_result = None
                ot.semen_analysis = None

        # ============================
        # ✅ Antibiotics list
        # ============================
        antibiotics_list = [
            "Ciprofloxacin",
            "Ampicillin",
            "Gentamicin",
            "Nitrofurantoin",
            "Ceftriaxone"
        ]

        # ============================
        # ✅ APPROVAL ACTION
        # ============================
        if request.method == "POST":
            remark = request.POST.get("remark")

            order.remark = remark
            order.status = "approved"
            order.approved_by = request.user
            order.approved_at = timezone.now()
            order.save()

            messages.success(request, "Results approved successfully.")
            return redirect('dashboard')

        return render(request, "scientist/approve_results.html", {
            "order": order,
            "order_tests": order_tests,
            "antibiotics_list": antibiotics_list
        })

    except Exception as e:
        print("Error in approve_results:", e)
        messages.error(request, "Unable to approve results. Please try again.")
        return redirect('dashboard')


@login_required
def download_result_pdf(request, order_id):
    try:

        # =====================================================
        # ✅ IMPORTS
        # =====================================================
        import os
        import re

        from collections import defaultdict

        from django.conf import settings
        from django.contrib import messages
        from django.http import HttpResponse
        from django.shortcuts import get_object_or_404, redirect
        from django.utils.html import strip_tags

        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import (
            ParagraphStyle,
            getSampleStyleSheet
        )
        from reportlab.lib.units import inch

        from reportlab.platypus import (
            HRFlowable,
            Image,
            KeepTogether,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle
        )

        # =====================================================
        # ✅ HTML CLEANER
        # =====================================================
        import re

       

        

        def clean_html_for_pdf(text):
            if not text:
                return "-"

            text = str(text)

            # Convert safe tags
            text = text.replace("<strong>", "<b>").replace("</strong>", "</b>")
            text = text.replace("<em>", "<i>").replace("</em>", "</i>")

            # Remove ONLY unwanted block/inline wrappers (NOT b/i)
            text = re.sub(r'</?(p|span|div|br)[^>]*>', '', text, flags=re.IGNORECASE)

            # DO NOT remove <b> or <i> or </b> or </i>

            # Remove attributes inside tags like <b style="">
            text = re.sub(r'<(b|i)[^>]*>', r'<\1>', text)

            text = text.replace('&nbsp;', ' ')
            text = re.sub(r'\s+', ' ', text).strip()

            return text or "-"
        # =====================================================
        # 🔥 FIX: UNIFIED LEFT ALIGNMENT GUIDE
        # =====================================================
        LEFT_ALIGN_INDENT = 0  # keeps tables aligned with titles

        # =====================================================
        # ✅ FETCH ORDER
        # =====================================================
        order = get_object_or_404(
            TestOrder.objects.select_related(
                "patient",
                "approved_by"
            ),
            id=order_id,
            status="approved"
        )

        # =====================================================
        # ✅ FETCH TESTS + RELATIONS
        # =====================================================
        order_tests = order.order_tests.select_related(
            "test",
            "parent_panel",
            "microscopy",
            "macroscopy",
            "culture",
            "widal_result",
            "semen_analysis"
        ).prefetch_related(
            "culture__antibiotics"
        )

        # =====================================================
        # ✅ FILE NAME
        # =====================================================
        patient_full_name = (
            f"{order.patient.first_name}_"
            f"{order.patient.last_name}"
        )

        file_name = (
            f"{patient_full_name}_"
            f"Lab_Report_{order.id}.pdf"
        )

        # =====================================================
        # ✅ RESPONSE
        # =====================================================
        response = HttpResponse(
            content_type="application/pdf"
        )

        response[
            "Content-Disposition"
        ] = f'attachment; filename="{file_name}"'

        # =====================================================
        # ✅ DOCUMENT
        # =====================================================
        doc = SimpleDocTemplate(
            response,
            pagesize=A4,
            rightMargin=35,
            leftMargin=35,
            topMargin=70,
            bottomMargin=40
        )

        elements = []

        styles = getSampleStyleSheet()

        # =====================================================
        # ✅ STYLES
        # =====================================================
        title_style = ParagraphStyle(
            'TitleStyle',
            parent=styles['Heading1'],
            fontSize=20,
            leading=24,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0F5132"),
            spaceAfter=3
        )

        subtitle_style = ParagraphStyle(
            'SubtitleStyle',
            parent=styles['Normal'],
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            textColor=colors.grey
        )

        section_style = ParagraphStyle(
            'SectionStyle',
            parent=styles['Heading2'],
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#0F5132"),
            spaceBefore=10,
            spaceAfter=8
        )

        label_style = ParagraphStyle(
            'LabelStyle',
            parent=styles['Normal'],
            fontSize=9,
            fontName='Helvetica-Bold',
            textColor=colors.HexColor("#333333")
        )

        value_style = ParagraphStyle(
            'ValueStyle',
            parent=styles['Normal'],
            fontSize=9,
            leading=12,
            allowHTML=True  # (not required in all versions, but safe to include conceptually)
        )

        normal_style = ParagraphStyle(
            'NormalStyle',
            parent=styles['Normal'],
            fontSize=9,
            leading=12
        )

        abnormal_style = ParagraphStyle(
            'AbnormalStyle',
            parent=styles['Normal'],
            fontSize=9,
            leading=12,
            textColor=colors.red
        )

        # =====================================================
        # ✅ HEADER
        # =====================================================
        logo_path = os.path.join(
            settings.BASE_DIR,
            "static/images/logo.png"
        )

        logo = ""

        if os.path.exists(logo_path):
            logo = Image(
                logo_path,
                width=0.85 * inch,
                height=0.85 * inch
            )

        hospital_name = Paragraph(
            "<b>MEDICAL LABORATORY REPORT</b>",
            title_style
        )

        hospital_subtitle = Paragraph(
            "Professional Diagnostic Laboratory Services<br/>"
            "Accurate • Reliable • Timely",
            subtitle_style
        )

        header_table = Table(
            [
                [logo, hospital_name],
                ["", hospital_subtitle]
            ],
            colWidths=[0.9 * inch, 5.9 * inch]
        )

        header_table.setStyle(TableStyle([
            ('SPAN', (1, 0), (1, 1)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ]))

        elements.append(header_table)
        elements.append(Spacer(1, 15))

        # =====================================================
        # ✅ PATIENT INFORMATION
        # =====================================================
        elements.append(
            Paragraph(
                "PATIENT INFORMATION",
                section_style
            )
        )

        full_name = (
            f"{order.patient.first_name} "
            f"{order.patient.middle_name or ''} "
            f"{order.patient.last_name}"
        )

        patient_data = [

            [
                Paragraph("<b>Patient Name</b>", label_style),
                Paragraph(full_name, value_style),

                Paragraph("<b>Order ID</b>", label_style),
                Paragraph(f"#{order.id}", value_style)
            ],

            [
                Paragraph("<b>Patient ID</b>", label_style),
                Paragraph(order.patient.patient_id, value_style),

                Paragraph("<b>Date Approved</b>", label_style),
                Paragraph(
                    order.approved_at.strftime("%d %b %Y %H:%M"),
                    value_style
                )
            ],

            [
                Paragraph("<b>Age / Gender</b>", label_style),
                Paragraph(
                    f"{order.patient.age}Y / "
                    f"{order.patient.get_gender_display()}",
                    value_style
                ),

                Paragraph("<b>Status</b>", label_style),
                Paragraph("Final Report", value_style)
            ],

            [
                Paragraph("<b>Phone</b>", label_style),
                Paragraph(order.patient.phone or "-", value_style),

                Paragraph("<b>Address</b>", label_style),
                Paragraph(order.patient.address or "-", value_style)
            ],

        ]

        patient_table = Table(
            patient_data,
            colWidths=[
                1.4 * inch,
                2.0 * inch,
                1.4 * inch,
                2.0 * inch
            ],
            hAlign='LEFT'
        )

        patient_table.setStyle(TableStyle([
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))

        elements.append(patient_table)
        elements.append(Spacer(1, 0))

        # =====================================================
        # ✅ GENERAL RESULTS TABLE
        # =====================================================
        elements.append(
            Paragraph(
                "LABORATORY RESULTS",
                section_style
            )
        )

        result_data = [[
            "TEST",
            "RESULT",
            "UNIT",
            "REFERENCE RANGE"
        ]]

        panel_groups = defaultdict(list)

        for ot in order_tests:

            key = (
                ot.parent_panel.id
                if ot.parent_panel
                else ot.test.id
            )

            panel_groups[key].append(ot)

        # =====================================================
        # ✅ LOOP TESTS
        # =====================================================
        for key, tests in panel_groups.items():

            panel_name = (
                tests[0].parent_panel.name
                if tests[0].parent_panel
                else None
            )

            if panel_name:

                result_data.append([
                    Paragraph(
                        f"<b>{panel_name}</b>",
                        value_style
                    ),
                    "",
                    "",
                    ""
                ])

            for ot in tests:

                test_name = ot.test.name.lower().strip()

                is_semen_analysis = 'semen analysis' in test_name
                is_widal = 'widal' in test_name
                is_mcs = 'mcs' in test_name

                # ❌ SKIP SPECIAL TESTS FROM GENERAL TABLE
                if is_semen_analysis or is_widal or is_mcs:
                    continue

                result_style = (
                    abnormal_style
                    if ot.is_abnormal
                    else normal_style
                )

                result_data.append([

                    Paragraph(
                        ot.test.name,
                        value_style
                    ),

                    Paragraph(
                        f"<b>{ot.result or '-'}</b>",
                        result_style
                    ),

                    Paragraph(
                        ot.unit or "-",
                        value_style
                    ),

                    Paragraph(
                        ot.reference_range or "-",
                        value_style
                    ),
                ])

        # =====================================================
        # ✅ RESULT TABLE
        # =====================================================
        result_table = Table(
            result_data,
            colWidths=[
                2.75 * inch,
                1.55 * inch,
                0.75 * inch,
                1.55 * inch
            ],
            repeatRows=1,
            hAlign='LEFT'
        )

        result_table.setStyle(TableStyle([

            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#0F5132")),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),

            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),

            ('GRID', (0, 0), (-1, -1), 0.35, colors.lightgrey),

            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
                colors.white,
                colors.HexColor("#FAFAFA")
            ]),

            ('FONTSIZE', (0, 0), (-1, -1), 9),

            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),

            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),

            ('VALIGN', (0, 0), (-1, -1), 'TOP'),

        ]))

        elements.append(result_table)
        elements.append(Spacer(1, 7))

        # =====================================================
        # ✅ MCS DETAILS
        # =====================================================
        for ot in order_tests:

            if 'mcs' not in ot.test.name.lower():
                continue

            display_name = ot.test.name

            # Remove MCS only for specific tests
            if (
                'blood culture' in display_name.lower()
                or 'urethral' in display_name.lower()
            ):
                display_name = re.sub(
                    r'\bmcs\b',
                    '',
                    display_name,
                    flags=re.IGNORECASE
                )

                display_name = re.sub(r'\s+', ' ', display_name).strip()

            elements.append(
                Paragraph(
                    f"{display_name.upper()} RESULT",
                    section_style
                )
            )

            # elements.append(
            #     Paragraph(
            #         f"{ot.test.name.upper()} RESULT",
            #         section_style
            #     )
            # )

            mcs_data = [["TEST TYPE / ANTIBIOTICS", "DETAILS"]]

            microscopy = getattr(ot, "microscopy", None)

            if microscopy:

                micro_lines = []

                if microscopy.pus_cells:
                    micro_lines.append(f"Pus Cells: {clean_html_for_pdf(microscopy.pus_cells)}")

                if microscopy.rbc:
                    micro_lines.append(f"RBC: {clean_html_for_pdf(microscopy.rbc)}")

                if microscopy.epithelial_cells:
                    micro_lines.append(f"Epithelial Cells: {clean_html_for_pdf(microscopy.epithelial_cells)}")

                if micro_lines:
                    mcs_data.append([
                        Paragraph("<b>Microscopy</b>", value_style),
                        Paragraph("<br/>".join(micro_lines), value_style)
                    ])


            # =========================
            # CULTURE (FIXED)
            # =========================
                culture = getattr(ot, "culture", None)

                if culture:

                    organism = clean_html_for_pdf(culture.organism)
                    growth = clean_html_for_pdf(culture.growth)

                    culture_text = Paragraph(
                        "<b>Organism:</b> " + organism + "<br/>"
                        "<b>Growth:</b> " + growth,
                        value_style
                    )

                    mcs_data.append([
                        Paragraph("<b>Culture</b>", value_style),
                        culture_text
                    ])
                # antibiotics SAFETY FIX
                if culture.antibiotics.exists():

                    mcs_data.append([
                        Paragraph("<b>Antibiotic Sensitivity</b>", value_style),
                        ""
                    ])

                    for ab in culture.antibiotics.all():

                        mcs_data.append([
                            "",
                            Paragraph(
                                clean_html_for_pdf(
                                    f"{ab.antibiotic}: {ab.get_result_display()}"
                                ),
                                value_style
                            )
                        ])

            mcs_table = Table(
                mcs_data,
                colWidths=[2.5 * inch, 4.0 * inch],
                hAlign='LEFT'
            )

            mcs_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#0F5132")),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('GRID', (0, 0), (-1, -1), 0.35, colors.lightgrey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
                    colors.white,
                    colors.HexColor("#FAFAFA")
                ]),
            ]))
            

            elements.append(mcs_table)
            elements.append(Spacer(1, 20))

        # =====================================================
        # ✅ WIDAL DETAILS
        # =====================================================
        for ot in order_tests:

            if 'widal' not in ot.test.name.lower():
                continue

            widal = getattr(ot, "widal_result", None)

            if not widal:
                continue

            elements.append(
                Paragraph(
                    f"{ot.test.name.upper()} RESULT",
                    section_style
                )
            )

            widal_data = [
                ["", "O", "H"],
                ["Salmonella Typhi", widal.s_typhi_o or "-", widal.s_typhi_h or "-"],
                ["Salmonella Paratyphi A", widal.s_paratyphi_a_o or "-", widal.s_paratyphi_a_h or "-"],
                ["Salmonella Paratyphi B", widal.s_paratyphi_b_o or "-", widal.s_paratyphi_b_h or "-"],
                [
                    "Salmonella Paratyphi C",
                    widal.s_paratyphi_c_o or "-",
                    widal.s_paratyphi_c_h or "-"
                ],
            ]

            if widal.comment:

                widal_data.append([
                    Paragraph("<b>Comment</b>", value_style),
                    Paragraph(clean_html_for_pdf(widal.comment), value_style),
                    ""
                ])

            widal_table = Table(
                widal_data,
                colWidths=[3.0 * inch, 1.7 * inch, 1.7 * inch],
                hAlign='LEFT'
            )

            widal_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#0F5132")),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('GRID', (0, 0), (-1, -1), 0.35, colors.lightgrey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
                    colors.white,
                    colors.HexColor("#FAFAFA")
                ]),
                ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ]))

            elements.append(widal_table)
            elements.append(Spacer(1, 20))

        # =====================================================
        # ✅ SEMEN ANALYSIS DETAILS
        # =====================================================
        for ot in order_tests:

            if 'semen analysis' not in ot.test.name.lower():
                continue

            semen = getattr(
                ot,
                'semen_analysis',
                None
            )

            if not semen:
                continue

            elements.append(
                Paragraph(
                    f"{ot.test.name.upper()} DETAILS",
                    section_style
                )
            )

            semen_data = [

                ["PARAMETER", "RESULT"],

                ["Days of Abstinence", semen.days_of_abstinence or "-"],
                ["Method of Production", semen.method_of_production or "-"],
                ["Time of Production", semen.time_of_production or "-"],
                ["Time Received", semen.time_received or "-"],
                ["Time Processed", semen.time_processed or "-"],
                ["Volume", semen.volume or "-"],
                ["Colour", semen.colour or "-"],
                ["pH", semen.ph or "-"],
                ["Viscosity", semen.viscosity or "-"],
                ["Liquefaction Time", semen.liquefaction_time or "-"],
                ["Pus Cells", semen.pus_cells or "-"],
                ["Yeast Cells", semen.yeast_cells or "-"],
                ["Epithelial Cells", semen.epithelial_cells or "-"],
                ["RBC", semen.rbc or "-"],
                ["Sperm Cell Concentration", semen.sperm_cell_concentration or "-"],
                ["Total Sperm Cell Count", semen.total_sperm_cell_count or "-"],
                ["Active Motility", semen.motility_active or "-"],
                ["Sluggish Motility", semen.motility_sluggish or "-"],
                ["Non-Motile", semen.motility_non_motile or "-"],
                ["Normal Morphology", semen.morphology_normal or "-"],

            ]

            if semen.comment:

                semen_data.append([
                    "Comment",
                    Paragraph(
                        clean_html_for_pdf(semen.comment),
                        value_style
                    )
                ])

            semen_table = Table(
                semen_data,
                colWidths=[3 * inch, 3.7 * inch],
                hAlign='LEFT'
            )

            semen_table.setStyle(TableStyle([

                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#0F5132")),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),

                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),

                ('GRID', (0, 0), (-1, -1), 0.35, colors.lightgrey),

                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
                    colors.white,
                    colors.HexColor("#FAFAFA")
                ]),

                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),

            ]))

            elements.append(semen_table)
            elements.append(Spacer(1, 7))

        # =====================================================
        # ✅ REMARK
        # =====================================================
        if order.remark:

            elements.append(
                Paragraph(
                    "OVERALL REMARK",
                    section_style
                )
            )

            elements.append(
                Paragraph(
                    clean_html_for_pdf(order.remark),
                    value_style
                )
            )

            elements.append(Spacer(1, 20))

        # =====================================================
        # ✅ SIGNATURE
        # =====================================================
        sig_path = os.path.join(
            settings.BASE_DIR,
            "static/images/default_signature1.png"
        )

        if os.path.exists(sig_path):

            signature = Image(
                sig_path,
                width=1.5 * inch,
                height=0.6 * inch
            )

        else:
            signature = Paragraph("", value_style)

        scientist_name = (
            str(order.approved_by)
            if order.approved_by
            else "Authorized Signatory"
        )

        sig_table = Table([

            ["", signature],

            [
                "",
                Paragraph(
                    "<font size=8>Signature</font>",
                    normal_style
                )
            ],

            [
                "",
                HRFlowable(
                    width=2 * inch,
                    thickness=1,
                    color=colors.black
                )
            ],

            [
                "",
                Paragraph(
                    f"<b>{scientist_name}</b><br/>"
                    f"Medical Laboratory Scientist",
                    normal_style
                )
            ]

        ], colWidths=[4.7 * inch, 1.8 * inch])

        sig_table.setStyle(TableStyle([
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ]))

        elements.append(
            KeepTogether([sig_table])
        )

        # =====================================================
        # ✅ WATERMARK
        # =====================================================
        def add_watermark(canvas, doc):

            canvas.saveState()

            canvas.setFillColor(
                colors.HexColor("#0F5132"),
                alpha=0.03
            )

            canvas.rect(
                0,
                0,
                A4[0],
                A4[1],
                fill=1,
                stroke=0
            )

            canvas.restoreState()

        # =====================================================
        # ✅ BUILD PDF
        # =====================================================
        doc.build(
            elements,
            onFirstPage=add_watermark,
            onLaterPages=add_watermark
        )

        return response

    except Exception as e:

        print("PDF Error:", e)

        messages.error(
            request,
            f"Error generating PDF: {str(e)}"
        )

        return redirect("result_report_list")
  # Patient Details


@login_required
def export_monthly_pdf(request):
    if request.user.role != 'accountant':
        return redirect('dashboard')

    try:
        month = int(request.GET.get('month'))
        year = int(request.GET.get('year'))
        if month < 1 or month > 12:
            raise ValueError
    except (TypeError, ValueError):
        messages.error(request, "Invalid month or year selected.")
        return redirect('monthly_report')

    try:
        payments = Payment.objects.filter(
            date_paid__year=year,
            date_paid__month=month
        ).select_related('order', 'received_by')
    except Exception:
        messages.error(request, "Failed to retrieve payments for this period.")
        return redirect('monthly_report')

    # ✅ Create Response
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Monthly_Report_{month}_{year}.pdf"'

    try:
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        styles = getSampleStyleSheet()

        elements.append(Paragraph(
            f"<b>Monthly Financial Report</b><br/>"
            f"Month: {month_name[month]} {year}",
            styles["Title"]
        ))
        elements.append(Spacer(1, 0.5 * inch))

        data = [
            ["Date", "Order", "Patient", "Amount", "Method", "Received By"]
        ]

        for payment in payments:
            patient_id = getattr(payment.order.patient, 'patient_id', '-') if payment.order else '-'
            received_by = payment.received_by.username if payment.received_by else '-'
            order_id = f"#{payment.order.id}" if payment.order else '-'

            data.append([
                str(payment.date_paid.date()),
                order_id,
                patient_id,
                f"₦{payment.amount}",
                payment.payment_method,
                received_by
            ])

        table = Table(data, colWidths=[1*inch]*6)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.grey),
            ('GRID', (0,0), (-1,-1), 1, colors.black),
            ('PADDING', (0,0), (-1,-1), 5),
        ]))

        elements.append(table)
        doc.build(elements)

    except Exception:
        messages.error(request, "Failed to generate PDF.")
        return redirect('monthly_report')

    return response


@login_required
def export_monthly_csv(request):
    if request.user.role != 'accountant':
        return redirect('dashboard')

    try:
        month = int(request.GET.get('month'))
        year = int(request.GET.get('year'))
        if month < 1 or month > 12:
            raise ValueError
    except (TypeError, ValueError):
        messages.error(request, "Invalid month or year selected.")
        return redirect('monthly_report')

    try:
        payments = Payment.objects.filter(
            date_paid__year=year,
            date_paid__month=month
        ).select_related('order', 'received_by')
    except Exception:
        messages.error(request, "Failed to retrieve payments for this period.")
        return redirect('monthly_report')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="Monthly_Report_{month}_{year}.csv"'

    try:
        writer = csv.writer(response)

        # Header
        writer.writerow([
            "Date",
            "Order",
            "Patient",
            "Amount",
            "Payment Method",
            "Received By"
        ])

        for payment in payments:
            order_id = f"#{payment.order.id}" if payment.order else "-"
            patient_id = getattr(payment.order.patient, 'patient_id', '-') if payment.order else "-"
            received_by = payment.received_by.username if payment.received_by else "-"

            writer.writerow([
                payment.date_paid.date(),
                order_id,
                patient_id,
                payment.amount,
                payment.payment_method,
                received_by
            ])
    except Exception:
        messages.error(request, "Failed to generate CSV.")
        return redirect('monthly_report')

    return response






@login_required
def admin_user_management(request):

    try:

        # 🔐 Only Admin allowed
        if request.user.role != "admin":
            return redirect("dashboard")

        users = User.objects.all().order_by("-date_joined")

        role = request.GET.get("role")

        if role:
            users = users.filter(role=role)

        return render(request, "admin/user_management.html", {
            "users": users
        })

    except Exception as e:
        print("ADMIN USER MANAGEMENT ERROR:", e)

        messages.error(request, "Unable to load user management page.")
        return redirect("dashboard")

@login_required
def admin_edit_user(request, pk):

    try:

        if request.user.role != "admin":
            return redirect("dashboard")

        user_obj = get_object_or_404(User, pk=pk)

        # 🚫 Prevent admin from deactivating themselves
        if request.method == "POST":
            form = AdminUserEditForm(request.POST, instance=user_obj)

            if form.is_valid():

                edited_user = form.save(commit=False)

                if request.user == edited_user and not form.cleaned_data.get("is_active"):
                    messages.error(request, "You cannot deactivate yourself.")
                    return redirect("admin_edit_user", pk=pk)

                edited_user.save()
                messages.success(request, "User updated successfully.")
                return redirect("admin_user_management")

        else:
            form = AdminUserEditForm(instance=user_obj)

        return render(request, "admin/edit_user.html", {
            "form": form,
            "user_obj": user_obj
        })

    except Exception:
        messages.error(request, "An error occurred while updating the user.")
        return redirect("admin_user_management")


@login_required
def toggle_user_status(request, pk):

    try:

        if request.user.role != "admin":
            return redirect("dashboard")

        user_obj = get_object_or_404(User, pk=pk)

        # 🚫 Prevent self-deactivation
        if request.user == user_obj:
            messages.error(request, "You cannot deactivate yourself.")
            return redirect("admin_user_management")

        # 🚫 Prevent deactivating last active admin
        if user_obj.role == "admin" and user_obj.is_active:
            active_admins = User.objects.filter(role="admin", is_active=True).count()
            if active_admins <= 1:
                messages.error(request, "Cannot deactivate the last active admin.")
                return redirect("admin_user_management")

        # 🔁 Toggle status
        user_obj.is_active = not user_obj.is_active
        user_obj.save()

        if user_obj.is_active:
            messages.success(request, f"{user_obj.username} has been activated.")
        else:
            messages.success(request, f"{user_obj.username} has been deactivated.")

        return redirect("admin_user_management")

    except Exception:
        messages.error(request, "Unable to change user status.")
        return redirect("admin_user_management")
    


@login_required
def admin_reset_password(request, pk):

    try:

        if request.user.role != "admin":
            return redirect("dashboard")

        user_obj = get_object_or_404(User, pk=pk)

        # 🚫 Optional: Prevent resetting your own password here
        if request.user == user_obj:
            messages.error(request, "Use profile settings to change your own password.")
            return redirect("admin_user_management")

        if request.method == "POST":
            form = AdminResetPasswordForm(request.POST)

            if form.is_valid():
                new_password = form.cleaned_data["new_password"]

                user_obj.set_password(new_password)
                user_obj.save()

                messages.success(
                    request,
                    f"Password reset successfully for {user_obj.username}."
                )
                return redirect("admin_user_management")

        else:
            form = AdminResetPasswordForm()

        return render(request, "admin/reset_password.html", {
            "form": form,
            "user_obj": user_obj
        })

    except Exception:
        messages.error(request, "Unable to reset user password.")
        return redirect("admin_user_management")


# ============================================
# Managers View
# ============================================
@login_required
def user_management(request):

    try:

        # ✅ Allow manager OR admin
        if request.user.role not in ["manager", "admin"]:
            return redirect("dashboard")

        users = User.objects.all()

        # 🔥 Optional: Manager cannot edit admin accounts
        if request.user.role == "manager":
            users = users.exclude(role="admin")

        role = request.GET.get("role")

        if role:
            users = users.filter(role=role)

        return render(request, "manager/user_management.html", {
            "users": users
        })

    except Exception:
        messages.error(request, "Unable to load user management.")
        return redirect("dashboard")

@login_required
def inventory_dashboard(request):

    try:

        if request.user.role not in ["manager", "admin"]:
            return redirect("dashboard")

        items = InventoryItem.objects.all()

        form = InventoryForm(request.POST or None)

        if request.method == "POST" and form.is_valid():
            form.save()
            messages.success(request, "Inventory item added successfully.")
            return redirect("inventory_dashboard")

        return render(request, "manager/inventory.html", {
            "items": items,
            "form": form
        })

    except Exception:
        messages.error(request, "Unable to load inventory dashboard.")
        return redirect("dashboard")

# =========================
# TODAY
# =========================
def today_test_orders(request):
    orders = TestOrder.objects.filter(
        created_at__date=timezone.now().date()
    ).order_by('-id')

    context = {
        "orders": orders
    }
    return render(request, "today/today_test_orders.html", context)


def today_patients(request):
    patients = Patient.objects.filter(
        created_at__date=timezone.now().date()
    ).order_by('-id')

    context = {
        "patients": patients
    }
    return render(request, "today/today_patients.html", context)


def today_lab_revenue(request):
    payments = Payment.objects.filter(
        date_paid__date=timezone.now().date()
    ).order_by('-id')

    total = payments.aggregate(total=Sum('amount'))['total'] or 0

    context = {
        "payments": payments,
        "total": total
    }
    return render(request, "today/today_lab_revenue.html", context)