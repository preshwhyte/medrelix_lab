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
from django.core.exceptions import ValidationError

from .models import TestInventoryRequirement
from .forms import TestInventoryRequirementFormSet

import logging


logger = logging.getLogger(__name__)

# ==========================================
# LOCAL APP IMPORTS
# ==========================================
from .models import (

    AntibioticResult,
    CultureResult,
    InventoryItem,
    InventoryTransaction,
    TestInventoryRequirement,
    InventoryNotification,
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
    HormonalProfileResult,
    MalariaParasiteResult,
    UrinalysisResult,

)

from .forms import (

    AdminResetPasswordForm,
    AdminUserEditForm,
    InventoryForm,
    InventoryTransactionForm,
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
    return render(request, 'index.html')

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

# @login_required
# def order_create(request):

#     # =========================
#     # ACCESS CONTROL
#     # =========================
#     if request.user.role != 'reception':
#         return redirect('dashboard')

#     patients = None
#     selected_patient = None

#     query = request.GET.get('q')
#     selected_patient_id = request.GET.get('patient_id')

#     try:

#         # =========================
#         # PATIENT SEARCH
#         # =========================
#         if query:

#             patients = Patient.objects.filter(
#                 Q(first_name__icontains=query) |
#                 Q(last_name__icontains=query) |
#                 Q(patient_id__icontains=query)
#             )

#         # =========================
#         # SELECT PATIENT
#         # =========================
#         if selected_patient_id:

#             selected_patient = get_object_or_404(
#                 Patient,
#                 id=selected_patient_id
#             )

#         # =========================
#         # FORM
#         # =========================
#         form = TestOrderForm(
#             request.POST or None
#         )

#         # =========================
#         # CREATE ORDER
#         # =========================
#         if request.method == 'POST' and form.is_valid():

#             patient = get_object_or_404(
#                 Patient,
#                 id=request.POST.get('patient')
#             )

#             # Discount entered from form
#             discount = Decimal(
#                 request.POST.get('discount', 0)
#             )

#             with transaction.atomic():

#                 # =========================
#                 # CREATE ORDER
#                 # =========================
#                 order = TestOrder.objects.create(
#                     patient=patient,
#                     ordered_by=request.user,
#                     discount=discount
#                 )

#                 # =========================
#                 # GET SELECTED TESTS
#                 # =========================
#                 test_ids = form.cleaned_data['tests']

#                 tests = Test.objects.filter(
#                     id__in=test_ids
#                 )

#                 # =========================
#                 # ADD TESTS TO ORDER
#                 # =========================
#                 for test in tests:
#                     OrderTest.create_from_test(
#                         order,
#                         test
#                     )

#                 # =========================
#                 # CALCULATE TOTAL
#                 # =========================
#                 order.calculate_total()

#                 # =========================
#                 # VALIDATE DISCOUNT
#                 # =========================
#                 if order.discount > order.total_amount:

#                     transaction.set_rollback(True)

#                     messages.error(
#                         request,
#                         "Discount cannot exceed total amount."
#                     )

#                     return redirect(
#                         'order_create'
#                     )

#             # =========================
#             # SUCCESS MESSAGE
#             # =========================
#             messages.success(
#                 request,
#                 (
#                     f"Order created successfully. "
#                     f"Total: ₦{order.total_amount} | "
#                     f"Discount: ₦{order.discount} | "
#                     f"Final Bill: ₦{order.discounted_total}"
#                 )
#             )

#             return redirect('order_list')

#     except Exception as e:

#         messages.error(
#             request,
#             f"Error creating order: {str(e)}"
#         )

#         return redirect('order_list')

#     # =========================
#     # TEMPLATE
#     # =========================
#     return render(request, 'orders/order_form.html', {
#         'form': form,
#         'patients': patients,
#         'selected_patient': selected_patient
#     })


from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render




@login_required
def order_create(request):

    # =========================
    # ACCESS CONTROL
    # =========================
    if request.user.role != "reception":
        messages.error(
            request,
            "You do not have permission to create test orders."
        )
        return redirect("dashboard")

    patients = None
    selected_patient = None

    query = request.GET.get("q", "").strip()
    selected_patient_id = request.GET.get("patient_id")

    # =========================
    # PATIENT SEARCH
    # =========================
    if query:
        patients = Patient.objects.filter(
            Q(first_name__icontains=query)
            | Q(middle_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(patient_id__icontains=query)
        ).order_by("first_name", "last_name")

    # =========================
    # SELECT PATIENT
    # =========================
    if selected_patient_id:
        selected_patient = get_object_or_404(
            Patient,
            pk=selected_patient_id
        )

    form = TestOrderForm(request.POST or None)

    # =========================
    # CREATE ORDER
    # =========================
    if request.method == "POST" and form.is_valid():

        patient_id = request.POST.get("patient")

        if not patient_id:
            messages.error(request, "Please select a patient.")
            return redirect("order_create")

        patient = get_object_or_404(
            Patient,
            pk=patient_id
        )

        # =========================
        # VALIDATE DISCOUNT
        # =========================
        try:
            discount = Decimal(
                request.POST.get("discount") or "0"
            )
        except (InvalidOperation, TypeError, ValueError):
            messages.error(
                request,
                "Please enter a valid discount amount."
            )
            return redirect("order_create")

        if not discount.is_finite() or discount < Decimal("0.00"):
            messages.error(
                request,
                "Discount must be a valid, non-negative amount."
            )
            return redirect("order_create")

        # =========================
        # NORMALIZE SELECTED TESTS
        # =========================
        # A ModelMultipleChoiceField normally returns model
        # instances. However, this also safely handles a form
        # that returns test IDs as strings.
        selected_values = form.cleaned_data.get("tests")

        if selected_values is None:
            messages.error(
                request,
                "Please select at least one test."
            )
            return redirect("order_create")

        selected_ids = []

        for item in selected_values:
            value = getattr(item, "pk", item)

            try:
                selected_ids.append(int(value))
            except (TypeError, ValueError):
                messages.error(
                    request,
                    "One or more selected tests are invalid. "
                    "Please select your tests again."
                )
                return redirect("order_create")

        selected_ids = list(dict.fromkeys(selected_ids))

        if not selected_ids:
            messages.error(
                request,
                "Please select at least one test."
            )
            return redirect("order_create")

        try:
            with transaction.atomic():

                # =========================
                # RELOAD TEST MODEL INSTANCES
                # =========================
                tests_by_id = Test.objects.filter(
                    pk__in=selected_ids,
                    is_active=True
                ).in_bulk()

                # Ensure every selected test still exists
                # and is active.
                if len(tests_by_id) != len(selected_ids):
                    raise ValueError(
                        "One or more selected tests are no longer "
                        "available. Please refresh and try again."
                    )

                # Preserve the selection order.
                selected_tests = [
                    tests_by_id[test_id]
                    for test_id in selected_ids
                ]

                # =========================
                # IDENTIFY SELECTED PANELS
                # =========================
                selected_panel_ids = {
                    test.pk
                    for test in selected_tests
                    if test.test_type == "panel"
                }

                # If a panel is selected, do not process its
                # components again as standalone tests.
                tests_to_process = [
                    test
                    for test in selected_tests
                    if not (
                        test.test_type == "single"
                        and test.parent_panel_id in selected_panel_ids
                    )
                ]

                if not tests_to_process:
                    raise ValueError(
                        "No valid tests remain after checking "
                        "the selected panels and components."
                    )

                # =========================
                # CREATE ORDER
                # =========================
                order = TestOrder.objects.create(
                    patient=patient,
                    ordered_by=request.user,
                    discount=Decimal("0.00")
                )

                # =========================
                # CREATE BILLING AND RESULT RECORDS
                # =========================
                for test in tests_to_process:
                    OrderTest.create_from_test(order, test)

                # =========================
                # CALCULATE BILLABLE TOTAL
                # =========================
                # This method must sum only OrderTest records
                # where is_billable=True.
                order.calculate_total()
                order.refresh_from_db()

                # =========================
                # VALIDATE AND SAVE DISCOUNT
                # =========================
                if discount > order.total_amount:
                    raise ValueError(
                        "Discount cannot exceed the total amount."
                    )

                order.discount = discount
                order.save(update_fields=["discount"])

        except ValueError as exc:
            logger.warning(
                "Order validation failed: %s",
                exc,
                exc_info=True
            )
            messages.error(request, str(exc))
            return redirect("order_create")

        except Exception:
            logger.exception(
                "Unexpected error while creating order"
            )
            messages.error(
                request,
                "An error occurred while creating the order. "
                "Check the server terminal for the exact error."
            )
            return redirect("order_create")

        # =========================
        # SUCCESS MESSAGE
        # =========================
        messages.success(
            request,
            (
                f"Order created successfully. "
                f"Total: ₦{order.total_amount:,.2f} | "
                f"Discount: ₦{order.discount:,.2f} | "
                f"Final Bill: ₦{order.discounted_total:,.2f}"
            )
        )

        return redirect("order_list")

    # =========================
    # TEMPLATE
    # =========================
    return render(
        request,
        "orders/order_form.html",
        {
            "form": form,
            "patients": patients,
            "selected_patient": selected_patient,
        }
    )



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

# @login_required
# def test_create(request):
#     if request.user.role not in ["admin"]:
#         messages.error(request, "You do not have permission to add tests.")
#         return redirect("dashboard")

#     form = TestForm(request.POST or None)

#     if request.method == "POST" and form.is_valid():
#         try:
#             test = form.save(commit=False)
#             if test.test_type == "panel":
#                 test.parent_panel = None
#             test.save()
#             messages.success(request, "Test added successfully.")
#             return redirect("test_list")
#         except Exception:
#             messages.error(request, "Error saving test.")

#     return render(request, "reception/test_form.html", {"form": form})


@login_required
def test_create(request):
    if request.user.role != "admin":
        messages.error(
            request,
            "You do not have permission to add tests."
        )
        return redirect("dashboard")

    form = TestForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                test = form.save(commit=False)

                if test.test_type == "panel":
                    test.parent_panel = None

                test.save()

                if test.test_type == "panel":
                    selected_components = form.cleaned_data.get(
                        "components"
                    )

                    if selected_components:
                        selected_components.update(
                            parent_panel=test
                        )

                messages.success(
                    request,
                    "Panel and component tests saved successfully."
                    if test.test_type == "panel"
                    else "Test added successfully."
                )

                return redirect("test_list")

        except Exception:
            messages.error(
                request,
                "Unable to save the test. Please check your entries "
                "and try again."
            )

    return render(
        request,
        "reception/test_form.html",
        {"form": form}
    )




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
    if request.user.role not in ["accountant", "admin"]:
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
    if request.user.role not in ["accountant", "admin"]:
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
    if request.user.role not in ["accountant", "admin"]:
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
    if request.user.role not in ["accountant", "admin"]:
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
        # FETCH ORDER TESTS
        # =========================
        order_tests = list(
            order.order_tests.select_related(
                'test',
                'parent_panel'
            ).order_by('id')
        )

        # =========================
        # IDENTIFY PANEL RECORDS
        # =========================
        # A panel's billable record is the OrderTest whose test
        # is a panel and whose parent_panel is None.
        panel_records = {
            item.test_id: item
            for item in order_tests
            if item.test.test_type == 'panel'
            and item.parent_panel_id is None
        }

        # Group actual component records by their parent panel.
        panel_components = defaultdict(list)

        for item in order_tests:
            if item.parent_panel_id:
                panel_components[item.parent_panel_id].append(item)

        processed_data = []
        included_component_ids = set()

        # =========================
        # PROCESS PANELS FIRST
        # =========================
        for panel_id, panel_record in panel_records.items():

            components = panel_components.get(panel_id, [])

            # Remember components so they are not listed again
            # as independent tests.
            included_component_ids.update(
                component.pk for component in components
            )

            processed_data.append({
                'type': 'panel',
                'name': panel_record.test.name,
                'items': components,
                # Charge the panel record only.
                'total': (
                    panel_record.price
                    if panel_record.price is not None
                    else Decimal('0.00')
                ),
            })

        # =========================
        # PROCESS STANDALONE TESTS
        # =========================
        for item in order_tests:

            # Skip panel billing records already displayed above.
            if (
                item.test.test_type == 'panel'
                and item.parent_panel_id is None
            ):
                continue

            # Skip components already displayed inside their panel.
            if item.pk in included_component_ids:
                continue

            # Skip any component whose panel has a billing record.
            # This prevents duplicate display and duplicate charging.
            if item.parent_panel_id in panel_records:
                continue

            # Display standalone single tests separately.
            if item.test.test_type == 'single':
                processed_data.append({
                    'type': 'single',
                    'name': item.test.name,
                    'total': (
                        item.price
                        if item.price is not None
                        else Decimal('0.00')
                    ),
                    'items': [],
                })

        # =========================
        # PAYMENT SUMMARY
        # =========================
        context = {
            'payment': payment,
            'order': order,
            'processed_data': processed_data,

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

    except Exception:
        # Log the detailed exception in the server logs rather
        # than exposing internal error details on the receipt.
        import logging
        logging.getLogger(__name__).exception(
            "Unable to load payment detail for payment ID %s",
            pk
        )

        messages.error(
            request,
            "Unable to load payment details. Please try again."
        )



@login_required
def monthly_report(request):
    if request.user.role not in ['accountant','admin']:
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

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Max, Q
from django.shortcuts import render, redirect
from django.utils.dateparse import parse_date


@login_required
def result_report_list(request):

    # =====================================================
    # FETCH ORDERS WITH AT LEAST ONE APPROVED RESULT
    # =====================================================
    reports = (
        TestOrder.objects.annotate(
            latest_result_approval=Max(
                "order_tests__approved_at",
                filter=Q(
                    order_tests__test__test_type="single",
                    order_tests__is_approved=True,
                )
            )
        )
        .filter(
            latest_result_approval__isnull=False
        )
        .select_related(
            "patient",
            "approved_by"
        )
        .prefetch_related(
            "order_tests__test"
        )
        .distinct()
        .order_by(
            "-latest_result_approval",
            "-created_at"
        )
    )

    # =====================================================
    # SEARCH BY PATIENT ID
    # =====================================================
    patient_id = request.GET.get("patient_id", "").strip()

    if patient_id:
        reports = reports.filter(
            patient__patient_id__icontains=patient_id
        )

    # =====================================================
    # FILTER BY RESULT APPROVAL DATE
    # Uses individual OrderTest approval dates,
    # not the overall TestOrder approval date.
    # =====================================================
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()

    if start_date:
        parsed_start_date = parse_date(start_date)

        if not parsed_start_date:
            messages.error(request, "Invalid start date provided.")
            return redirect("result_report_list")

        reports = reports.filter(
            latest_result_approval__date__gte=parsed_start_date
        )

    if end_date:
        parsed_end_date = parse_date(end_date)

        if not parsed_end_date:
            messages.error(request, "Invalid end date provided.")
            return redirect("result_report_list")

        reports = reports.filter(
            latest_result_approval__date__lte=parsed_end_date
        )

    # =====================================================
    # PAGINATION
    # =====================================================
    paginator = Paginator(reports, 20)
    page_number = request.GET.get("page")
    reports = paginator.get_page(page_number)

    # =====================================================
    # CONTEXT
    # =====================================================
    context = {
        "reports": reports,
        "patient_id": patient_id,
        "start_date": start_date,
        "end_date": end_date,
    }

    return render(
        request,
        "reports/report_list.html",
        context
    )


# @login_required
# def result_report_list(request):
#     reports = TestOrder.objects.filter(
#         status="approved"
#     ).select_related(
#         "patient",
#         "approved_by"
#     ).order_by("-approved_at")

#     # 🔎 Search by Patient ID
#     patient_id = request.GET.get("patient_id")
#     if patient_id:
#         reports = reports.filter(
#             patient__patient_id__icontains=patient_id
#         )

#     # 📅 Filter by date range
#     start_date = request.GET.get("start_date")
#     end_date = request.GET.get("end_date")

#     try:
#         if start_date:
#             reports = reports.filter(approved_at__date__gte=start_date)
#         if end_date:
#             reports = reports.filter(approved_at__date__lte=end_date)
#     except ValueError:
#         messages.error(request, "Invalid date format provided.")
#         return redirect("result_report_list")

#     # PAGINATION
#     paginator = Paginator(reports, 20)
#     page_number = request.GET.get("page")
#     try:
#         reports = paginator.get_page(page_number)
#     except Exception:
#         reports = paginator.page(1)

#     context = {
#         "reports": reports,
#         "patient_id": patient_id,
#         "start_date": start_date,
#         "end_date": end_date
#     }

#     return render(request, "reports/report_list.html", context)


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


import re



@login_required
def enter_results(request, order_id):

    # ==========================================
    # ACCESS CONTROL
    # ==========================================
    if request.user.role != "scientist":
        messages.error(
            request,
            "You do not have permission to enter laboratory results."
        )
        return redirect("dashboard")

    try:
        order = get_object_or_404(
            TestOrder,
            pk=order_id
        )

        # ==========================================
        # PAYMENT VALIDATION
        # ==========================================
        if order.total_paid <= 0:
            messages.error(
                request,
                "This order requires payment before processing."
            )
            return redirect("dashboard")

        # ==========================================
        # APPROVAL VALIDATION
        # ==========================================
        if order.status == "approved":
            messages.warning(
                request,
                "This result has already been approved."
            )
            return redirect("dashboard")

        # ==========================================
        # LOAD RESULT-ENTRY TESTS
        # ==========================================
        # Panel billing records are excluded.
        # Standalone tests and panel component tests remain.
        order_tests = list(
            order.order_tests
            .filter(test__test_type="single")
            .select_related("test", "parent_panel")
            .order_by("id")
        )

        if not order_tests:
            messages.error(
                request,
                "No laboratory tests are available for result entry."
            )
            return redirect("dashboard")

        # ==========================================
        # CENTRALIZED ANTIBIOTIC LIST
        # ==========================================
        antibiotics_list = [
            "Ciprofloxacin",
            "Ampicillin",
            "Gentamicin",
            "Nitrofurantoin",
            "Ceftriaxone",
            "Ofloxacin",
            "Levofloxacin",
            "Amoxicillin",
            "Ceftazidime",
            "Cefuroxime",
            "Streptomycin",
            "Erythromycin",
            "Azithromycin",
            "Cotrimoxazole",
        ]

        # ==========================================
        # HELPERS
        # ==========================================
        def save_posted_fields(instance, field_mapping):
            """
            Update only fields supplied by the form.

            Blank nullable fields are set to None.
            Blank non-nullable numeric/date/time fields are
            left unchanged to avoid invalid database values.
            Blank text fields are saved as empty strings.
            """
            numeric_or_temporal_types = {
                "IntegerField",
                "BigIntegerField",
                "SmallIntegerField",
                "PositiveIntegerField",
                "PositiveSmallIntegerField",
                "PositiveBigIntegerField",
                "FloatField",
                "DecimalField",
                "DateField",
                "DateTimeField",
                "TimeField",
                "DurationField",
            }

            for model_field, post_key in field_mapping.items():
                if post_key not in request.POST:
                    continue

                value = request.POST.get(post_key, "")
                model_field_obj = instance._meta.get_field(model_field)

                if value == "":
                    if model_field_obj.null:
                        value = None
                    elif (
                        model_field_obj.get_internal_type()
                        in numeric_or_temporal_types
                    ):
                        continue

                setattr(instance, model_field, value)

        def is_high_titer(value):
            """Return True when a Widal titer denominator is >= 160."""
            if not value:
                return False

            match = re.search(
                r":\s*(\d+)",
                str(value)
            )

            if not match:
                return False

            try:
                return int(match.group(1)) >= 160
            except (TypeError, ValueError):
                return False

        def check_numeric_abnormality(result_value, reference_range):
            """
            Compare numeric results with a simple range such as
            '4-10' or '4.0 - 10.0'.

            Qualitative results and unsupported ranges are not
            automatically marked abnormal.
            """
            if not result_value or not reference_range:
                return False

            result_match = re.fullmatch(
                r"\s*(-?\d+(?:\.\d+)?)\s*",
                str(result_value)
            )

            range_match = re.fullmatch(
                r"\s*(-?\d+(?:\.\d+)?)\s*-\s*"
                r"(-?\d+(?:\.\d+)?)\s*",
                str(reference_range)
            )

            if not result_match or not range_match:
                return False

            result_number = float(result_match.group(1))
            lower_limit = float(range_match.group(1))
            upper_limit = float(range_match.group(2))

            return (
                result_number < lower_limit
                or result_number > upper_limit
            )

        # ==========================================
        # SUBMIT RESULTS
        # ==========================================
        if request.method == "POST":

            with transaction.atomic():

                # Recheck status and payment inside the transaction.
                locked_order = (
                    TestOrder.objects
                    .select_for_update()
                    .get(pk=order.pk)
                )

                if locked_order.status == "approved":
                    messages.warning(
                        request,
                        "This result has already been approved."
                    )
                    return redirect("dashboard")

                if locked_order.total_paid <= 0:
                    messages.error(
                        request,
                        "This order requires payment before processing."
                    )
                    return redirect("dashboard")

                for ot in order_tests:
                    test_name = ot.test.name.lower().strip()

                    # ==========================================
                    # MCS TEST HANDLER
                    # ==========================================
                    if "mcs" in test_name:

                        # ----------------------------------
                        # MICROSCOPY
                        # ----------------------------------
                        excluded_microscopy = [
                            "urethral swab",
                            "ear swab",
                            "blood culture",
                        ]

                        if not any(
                            item in test_name
                            for item in excluded_microscopy
                        ):
                            microscopy, _ = (
                                MicroscopyResult.objects.get_or_create(
                                    order_test=ot
                                )
                            )

                            save_posted_fields(
                                microscopy,
                                {
                                    "pus_cells": f"pus_{ot.id}",
                                    "rbc": f"rbc_{ot.id}",
                                    "epithelial_cells": f"epi_{ot.id}",
                                    "casts": f"casts_{ot.id}",
                                    "crystals": f"crystals_{ot.id}",
                                    "yeast_cells": f"yeast_{ot.id}",
                                    "bacteria": f"bacteria_{ot.id}",
                                    "gram_reaction": f"gram_{ot.id}",
                                },
                            )

                            microscopy.save()

                        # ----------------------------------
                        # MACROSCOPY
                        # ----------------------------------
                        if any(
                            item in test_name
                            for item in ["urine", "semen"]
                        ):
                            macroscopy, _ = (
                                MacroscopyResult.objects.get_or_create(
                                    order_test=ot
                                )
                            )

                            save_posted_fields(
                                macroscopy,
                                {
                                    "appearance": f"appearance_{ot.id}",
                                    "color": f"color_{ot.id}",
                                    "turbidity": f"turbidity_{ot.id}",
                                },
                            )

                            macroscopy.save()

                        # ----------------------------------
                        # CULTURE
                        # ----------------------------------
                        culture, _ = (
                            CultureResult.objects.get_or_create(
                                order_test=ot
                            )
                        )

                        save_posted_fields(
                            culture,
                            {
                                "organism": f"organism_{ot.id}",
                                "growth": f"growth_{ot.id}",
                            },
                        )

                        culture.save()

                        # ----------------------------------
                        # ANTIBIOTIC SENSITIVITY
                        # ----------------------------------
                        antibiotic_fields_present = any(
                            f"{antibiotic}_{ot.id}" in request.POST
                            for antibiotic in antibiotics_list
                        )

                        if antibiotic_fields_present:
                            AntibioticResult.objects.filter(
                                culture=culture
                            ).delete()

                            for antibiotic in antibiotics_list:
                                value = request.POST.get(
                                    f"{antibiotic}_{ot.id}",
                                    ""
                                ).strip()

                                if value:
                                    AntibioticResult.objects.create(
                                        culture=culture,
                                        antibiotic=antibiotic,
                                        result=value,
                                    )

                    # ==========================================
                    # WIDAL TEST HANDLER
                    # ==========================================
                    elif "widal" in test_name:

                        widal, _ = WidalResult.objects.get_or_create(
                            order_test=ot
                        )

                        save_posted_fields(
                            widal,
                            {
                                "s_typhi_o": f"typhi_o_{ot.id}",
                                "s_typhi_h": f"typhi_h_{ot.id}",
                                "s_paratyphi_a_o": f"para_a_o_{ot.id}",
                                "s_paratyphi_a_h": f"para_a_h_{ot.id}",
                                "s_paratyphi_b_o": f"para_b_o_{ot.id}",
                                "s_paratyphi_b_h": f"para_b_h_{ot.id}",
                                "s_paratyphi_c_o": f"para_c_o_{ot.id}",
                                "s_paratyphi_c_h": f"para_c_h_{ot.id}",
                                "comment": f"comment_{ot.id}",
                            },
                        )

                        widal.is_significant = any(
                            is_high_titer(value)
                            for value in [
                                widal.s_typhi_o,
                                widal.s_typhi_h,
                                widal.s_paratyphi_a_o,
                                widal.s_paratyphi_a_h,
                                widal.s_paratyphi_b_o,
                                widal.s_paratyphi_b_h,
                                widal.s_paratyphi_c_o,
                                widal.s_paratyphi_c_h,
                            ]
                        )

                        widal.save()

                    # ==========================================
                    # SEMEN ANALYSIS HANDLER
                    # ==========================================
                    elif "semen analysis" in test_name:

                        semen, _ = SemenAnalysis.objects.get_or_create(
                            order_test=ot
                        )

                        save_posted_fields(
                            semen,
                            {
                                # Patient information
                                "days_of_abstinence":
                                    f"days_of_abstinence_{ot.id}",
                                "method_of_production":
                                    f"method_of_production_{ot.id}",

                                # Timings
                                "time_of_production":
                                    f"time_of_production_{ot.id}",
                                "time_received":
                                    f"time_received_{ot.id}",
                                "time_processed":
                                    f"time_processed_{ot.id}",

                                # Physical examination
                                "volume": f"volume_{ot.id}",
                                "colour": f"colour_{ot.id}",
                                "ph": f"ph_{ot.id}",
                                "viscosity": f"viscosity_{ot.id}",
                                "liquefaction_time":
                                    f"liquefaction_time_{ot.id}",

                                # Microscopy
                                "pus_cells": f"pus_cells_{ot.id}",
                                "yeast_cells": f"yeast_cells_{ot.id}",
                                "bacteria": f"bacteria_{ot.id}",
                                "epithelial_cells":
                                    f"epithelial_cells_{ot.id}",
                                "rbc": f"rbc_{ot.id}",

                                # Sperm analysis
                                "sperm_cell_concentration":
                                    f"sperm_concentration_{ot.id}",
                                "total_sperm_cell_count":
                                    f"total_sperm_count_{ot.id}",
                                "motility_active":
                                    f"motility_active_{ot.id}",
                                "motility_sluggish":
                                    f"motility_sluggish_{ot.id}",
                                "motility_non_motile":
                                    f"motility_non_motile_{ot.id}",
                                "morphology_normal":
                                    f"morphology_normal_{ot.id}",

                                # Comment
                                "comment": f"comment_{ot.id}",
                            },
                        )

                        semen.save()
                    # ==========================================
                    # HORMONAL PROFILE HANDLER
                    # ==========================================
                    elif "hormonal profile" in test_name:

                        hormonal, _ = HormonalProfileResult.objects.get_or_create(
                            order_test=ot
                        )

                        save_posted_fields(
                            hormonal,
                            {
                                "fsh": f"fsh_{ot.id}",
                                "lh": f"lh_{ot.id}",
                                "prolactin": f"prolactin_{ot.id}",
                                "estradiol": f"estradiol_{ot.id}",
                                "progesterone": f"progesterone_{ot.id}",

                                "cycle_phase": f"cycle_phase_{ot.id}",

                                "comment": f"hormonal_comment_{ot.id}",
                            }
                        )

                        # Checkboxes must be handled explicitly because
                        # unchecked checkboxes are not submitted by HTML.

                        hormonal.day_3 = f"day_3_{ot.id}" in request.POST
                        hormonal.day_21 = f"day_21_{ot.id}" in request.POST

                        hormonal.save()

                    # ==========================================
                    # MALARIA PARASITE HANDLER
                    # ==========================================
                    elif "malaria" in test_name:

                        malaria, _ = MalariaParasiteResult.objects.get_or_create(
                            order_test=ot
                        )

                        save_posted_fields(
                            malaria,
                            {
                                "result": f"malaria_result_{ot.id}",
                            }
                        )

                        malaria.save()

                    # ==========================================
                    # URINALYSIS HANDLER
                    # ==========================================
                    elif "urinalysis" in test_name:

                        urinalysis, _ = UrinalysisResult.objects.get_or_create(
                            order_test=ot
                        )

                        save_posted_fields(
                            urinalysis,
                            {
                                # Physical examination
                                "colour": f"urine_colour_{ot.id}",
                                "appearance": f"urine_appearance_{ot.id}",
                                "specific_gravity": f"urine_specific_gravity_{ot.id}",
                                "ph": f"urine_ph_{ot.id}",

                                # Chemical examination
                                "protein": f"urine_protein_{ot.id}",
                                "glucose": f"urine_glucose_{ot.id}",
                                "ketones": f"urine_ketones_{ot.id}",
                                "bilirubin": f"urine_bilirubin_{ot.id}",
                                "urobilinogen": f"urine_urobilinogen_{ot.id}",
                                "blood": f"urine_blood_{ot.id}",
                                "nitrite": f"urine_nitrite_{ot.id}",
                                "leukocyte_esterase": f"urine_leukocyte_esterase_{ot.id}",
                            }
                        )

                        urinalysis.save()

                    # ==========================================
                    # ROUTINE / OTHER TESTS
                    # ==========================================
                    else:
                        result_key = f"result_{ot.id}"

                        if result_key in request.POST:
                            result_value = request.POST.get(
                                result_key,
                                ""
                            ).strip()

                            if result_value:
                                ot.result = result_value
                                ot.is_abnormal = (
                                    check_numeric_abnormality(
                                        result_value,
                                        ot.reference_range
                                    )
                                )
                                ot.save(
                                    update_fields=[
                                        "result",
                                        "is_abnormal",
                                    ]
                                )

                # ==========================================
                # FINALIZE ORDER
                # ==========================================
                locked_order.status = "awaiting_approval"
                locked_order.save(update_fields=["status"])

            messages.success(
                request,
                "Results submitted successfully and are awaiting approval."
            )

            return redirect("approve_results", order.id)

        # ==========================================
        # DISPLAY RESULT-ENTRY PAGE
        # ==========================================
        return render(
            request,
            "scientist/enter_results.html",
            {
                "order": order,
                "order_tests": order_tests,
                "antibiotics_list": antibiotics_list,
            },
        )

    except Exception:
        logger.exception(
            "Error in enter_results for order ID %s",
            order_id
        )

        messages.error(
            request,
            "Unable to process laboratory results. "
            "Check the server terminal for details."
        )

        return redirect("dashboard")



import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

logger = logging.getLogger(__name__)

def update_order_approval_status(order, approved_by=None):
    """
    Mark the order as approved only when every actual result-entry
    test has been approved.

    Panel billing rows are excluded because they do not contain
    individual laboratory results.
    """

    order_tests = OrderTest.objects.filter(
        order=order,
        test__test_type="single"
    )

    if not order_tests.exists():
        return

    if order_tests.filter(is_approved=False).exists():

        order.status = "awaiting_approval"
        order.approved_by = None
        order.approved_at = None

    else:

        order.status = "approved"
        order.approved_at = timezone.now()

        # Record the scientist who completed the final approval.
        if approved_by:
            order.approved_by = approved_by

    order.save(update_fields=[
        "status",
        "approved_by",
        "approved_at",
    ])



@login_required
def approve_results(request, order_id):

    # ==========================================
    # ACCESS CONTROL
    # ==========================================
    if request.user.role != "scientist":

        messages.error(
            request,
            "You do not have permission to approve laboratory results."
        )

        return redirect("dashboard")

    try:

        order = get_object_or_404(
            TestOrder,
            pk=order_id
        )

        # ==========================================
        # VALIDATE ORDER STATUS
        # ==========================================
        if order.status not in ["awaiting_approval", "approved"]:

            messages.warning(
                request,
                "This order is not available for result approval."
            )

            return redirect("dashboard")

        # ==========================================
        # FETCH RESULT-ENTRY TESTS
        # ==========================================
        order_tests = list(
            order.order_tests
            .filter(test__test_type="single")
            .select_related(
                "test",
                "parent_panel",
                "approved_by",
            )
            .prefetch_related(
                "culture__antibiotics",
            )
            .order_by("id")
        )

        if not order_tests:

            messages.error(
                request,
                "No laboratory results are available for approval."
            )

            return redirect("dashboard")

        # ==========================================
        # ATTACH RELATED RESULT OBJECTS
        # ==========================================
        for ot in order_tests:

            test_name = ot.test.name.lower().strip()

            ot.microscopy = None
            ot.macroscopy = None
            ot.culture = None
            ot.widal_result = None
            ot.semen_analysis = None

            ot.hormonal_profile_result = getattr(
                ot, "hormonal_profile", None
            )

            ot.malaria_result = getattr(
                ot, "malaria_parasite", None
            )

            ot.urinalysis_result = getattr(
                ot, "urinalysis", None
            )

            # --------------------------------------
            # SEMEN ANALYSIS
            # --------------------------------------
            if "semen analysis" in test_name:

                ot.semen_analysis = getattr(
                    ot,
                    "semen_analysis",
                    None
                )

            # --------------------------------------
            # HORMONAL PROFILE
            # --------------------------------------
            if "hormonal profile" in test_name:

                hormonal = ot.hormonal_profile_result

                if hormonal:

                    if hormonal.day_3:
                        selected_phase = "day_3"

                    elif hormonal.day_21:
                        selected_phase = "day_21"

                    else:
                        selected_phase = (
                            hormonal.cycle_phase.lower().strip()
                        )

                    phase_aliases = {
                        "follicular phase": "follicular",
                        "ovulation phase": "ovulation",
                        "luteal phase": "luteal",
                        "post menopausal": "postmenopausal",
                        "post-menopausal": "postmenopausal",
                    }

                    selected_phase = phase_aliases.get(
                        selected_phase,
                        selected_phase
                    )

                    for hormone in [
                        "fsh",
                        "lh",
                        "prolactin",
                        "estradiol",
                        "progesterone",
                    ]:

                        hormone_phase = (
                            "" if hormone == "prolactin"
                            else selected_phase
                        )

            # --------------------------------------
            # MALARIA PARASITE
            # --------------------------------------
            elif "malaria" in test_name:

                ot.malaria_result = getattr(
                    ot,
                    "malaria_parasite",
                    None
                )

            # --------------------------------------
            # URINALYSIS
            # --------------------------------------
            elif "urinalysis" in test_name:

                ot.urinalysis_result = getattr(
                    ot,
                    "urinalysis",
                    None
                )

            # --------------------------------------
            # MCS
            # --------------------------------------
            elif "mcs" in test_name:

                excluded_microscopy = [
                    "urethral swab",
                    "ear swab",
                    "blood culture",
                ]

                if not any(
                    item in test_name
                    for item in excluded_microscopy
                ):

                    ot.microscopy = getattr(
                        ot,
                        "microscopy",
                        None
                    )

                if any(
                    item in test_name
                    for item in ["urine", "semen"]
                ):

                    ot.macroscopy = getattr(
                        ot,
                        "macroscopy",
                        None
                    )

                ot.culture = getattr(
                    ot,
                    "culture",
                    None
                )

            # --------------------------------------
            # WIDAL
            # --------------------------------------
            elif "widal" in test_name:

                ot.widal_result = getattr(
                    ot,
                    "widal_result",
                    None
                )

        # ==========================================
        # CENTRALIZED ANTIBIOTIC LIST
        # ==========================================
        antibiotics_list = [
            "Ciprofloxacin",
            "Ampicillin",
            "Gentamicin",
            "Nitrofurantoin",
            "Ceftriaxone",
            "Ofloxacin",
            "Levofloxacin",
            "Amoxicillin",
            "Ceftazidime",
            "Cefuroxime",
            "Streptomycin",
            "Erythromycin",
            "Azithromycin",
            "Cotrimoxazole",
        ]

        # ==========================================
        # INDIVIDUAL TEST APPROVAL ACTION
        # ==========================================
        if request.method == "POST":

            order_test_id = request.POST.get("approve_test")

            report_type = request.POST.get(
                "report_type",
                "normal"
            ).strip()

            remark = request.POST.get(
                "remark",
                ""
            ).strip()

            # --------------------------------------
            # VALIDATE APPROVAL DATA
            # --------------------------------------
            if not order_test_id:

                messages.error(
                    request,
                    "Please select a test to approve."
                )

                return redirect(
                    "approve_results",
                    order_id=order.id
                )

            if report_type not in ["normal", "separate"]:

                messages.error(
                    request,
                    "Invalid report type selected."
                )

                return redirect(
                    "approve_results",
                    order_id=order.id
                )

            # ======================================
            # TRANSACTIONAL APPROVAL
            # ======================================
            with transaction.atomic():

                locked_order = (
                    TestOrder.objects
                    .select_for_update()
                    .get(pk=order.id)
                )

                order_test = get_object_or_404(
                    OrderTest.objects.select_for_update(),
                    pk=order_test_id,
                    order=locked_order,
                    test__test_type="single"
                )

                # ----------------------------------
                # CHECK IF ALREADY APPROVED
                # ----------------------------------
                if order_test.is_approved:

                    messages.warning(
                        request,
                        f"{order_test.test.name} has already been approved."
                    )

                    return redirect(
                        "approve_results",
                        order_id=locked_order.id
                    )

                # ==================================
                # NEW: AUTOMATIC INVENTORY DEDUCTION
                # ==================================

                # Check whether stock has already been
                # deducted for this individual test.
                if order_test.inventory_deducted_at:

                    messages.error(
                        request,
                        "Inventory has already been deducted for this test."
                    )

                    return redirect(
                        "approve_results",
                        order_id=locked_order.id
                    )

                # Get inventory requirements assigned
                # to this individual test.
                requirements = list(
                    order_test.test.inventory_requirements
                    .select_related("inventory_item")
                    .order_by("inventory_item_id")
                )

                # ----------------------------------
                # CHECK AVAILABLE STOCK FIRST
                # ----------------------------------
                for requirement in requirements:

                    inventory_item = (
                        InventoryItem.objects
                        .select_for_update()
                        .get(pk=requirement.inventory_item_id)
                    )

                    if (
                        inventory_item.quantity
                        < requirement.quantity_required
                    ):

                        raise ValidationError(
                            f"Insufficient stock for "
                            f"{inventory_item.name}. "
                            f"Available: {inventory_item.quantity} "
                            f"{inventory_item.unit}; "
                            f"Required: {requirement.quantity_required} "
                            f"{inventory_item.unit}."
                        )

                # ----------------------------------
                # DEDUCT INVENTORY
                # ----------------------------------
                for requirement in requirements:

                    InventoryTransaction.objects.create(

                        item_id=requirement.inventory_item_id,

                        transaction_type="out",

                        quantity=requirement.quantity_required,

                        performed_by=request.user,

                        order_test=order_test,

                    )

                # ----------------------------------
                # RECORD INVENTORY DEDUCTION TIME
                # ----------------------------------
                # NEW: Mark processing complete even
                # when the test has no stock requirements.
                order_test.inventory_deducted_at = timezone.now()

                order_test.save(
                    update_fields=["inventory_deducted_at"]
                )

                # ==================================
                # SAVE INDIVIDUAL TEST APPROVAL
                # ==================================
                order_test.is_approved = True
                order_test.approved_by = request.user
                order_test.approved_at = timezone.now()

                order_test.report_type = report_type

                order_test.save(
                    update_fields=[
                        "is_approved",
                        "approved_by",
                        "approved_at",
                        "report_type",
                    ]
                )

                # ----------------------------------
                # UPDATE ORDER REMARK
                # ----------------------------------
                if remark:

                    locked_order.remark = remark

                    locked_order.save(
                        update_fields=["remark"]
                    )

                # ----------------------------------
                # UPDATE OVERALL ORDER STATUS
                # ----------------------------------
                update_order_approval_status(
                    locked_order,
                    approved_by=request.user
                )

            # ======================================
            # SUCCESS MESSAGE
            # ======================================
            if report_type == "separate":

                messages.success(
                    request,
                    f"{order_test.test.name} approved successfully. "
                    "Inventory has been updated. "
                    "It has been marked for a separate supplementary report."
                )

            else:

                messages.success(
                    request,
                    f"{order_test.test.name} approved successfully. "
                    "Inventory has been updated for this test."
                )

            return redirect(
                "approve_results",
                order_id=order.id
            )

        # ==========================================
        # DISPLAY APPROVAL PAGE
        # ==========================================
        return render(
            request,
            "scientist/approve_results.html",
            {
                "order": order,
                "order_tests": order_tests,
                "antibiotics_list": antibiotics_list,
            }
        )

    # ==========================================
    # NEW: HANDLE INSUFFICIENT STOCK
    # ==========================================
    except ValidationError as e:

        logger.warning(
            "Inventory validation error during approval: %s",
            str(e)
        )

        messages.error(
            request,
            str(e)
        )

        return redirect(
            "approve_results",
            order_id=order_id
        )

    except Exception:

        logger.exception(
            "Error approving results for order ID %s",
            order_id
        )

        messages.error(
            request,
            "Unable to approve results. "
            "Check the server terminal for details."
        )

        return redirect("dashboard")


# def update_order_approval_status(order):
#     """
#     Mark the order approved only when every test is approved.
#     An order with outstanding approvals remains awaiting approval.
#     """
#     order_tests = OrderTest.objects.filter(order=order)

#     if not order_tests.exists():
#         return

#     if order_tests.filter(is_approved=False).exists():
#         order.status = "awaiting_approval"
#         order.approved_by = None
#         order.approved_at = None
#     else:
#         order.status = "approved"
#         order.approved_at = timezone.now()

#     order.save(update_fields=[
#         "status",
#         "approved_by",
#         "approved_at",
#     ])


# @login_required
# def approve_results(request, order_id):

#     # ==========================================
#     # ACCESS CONTROL
#     # ==========================================
#     if request.user.role != "scientist":
#         messages.error(
#             request,
#             "You do not have permission to approve laboratory results."
#         )
#         return redirect("dashboard")

#     try:
#         order = get_object_or_404(
#             TestOrder,
#             pk=order_id
#         )

#         # ==========================================
#         # VALIDATE ORDER STATUS
#         # ==========================================
#         if order.status != "awaiting_approval":
#             messages.warning(
#                 request,
#                 "This order is not awaiting approval."
#             )
#             return redirect("dashboard")

#         # ==========================================
#         # FETCH RESULT-ENTRY TESTS
#         # ==========================================
#         # Exclude panel billing rows. Include standalone tests
#         # and the individual components belonging to panels.
#         order_tests = list(
#             order.order_tests
#             .filter(test__test_type="single")
#             .select_related(
#                 "test",
#                 "parent_panel",
#             )
#             .prefetch_related(
#                 "culture__antibiotics",
#             )
#             .order_by("id")
#         )

#         if not order_tests:
#             messages.error(
#                 request,
#                 "No laboratory results are available for approval."
#             )
#             return redirect("dashboard")

#         # ==========================================
#         # ATTACH RELATED RESULT OBJECTS
#         # ==========================================
#         for ot in order_tests:
#             test_name = ot.test.name.lower().strip()

#             # Initialize all result attributes.
#             ot.microscopy = None
#             ot.macroscopy = None
#             ot.culture = None
#             ot.widal_result = None
#             ot.semen_analysis = None

#             # --------------------------------------
#             # SEMEN ANALYSIS
#             # --------------------------------------
#             if "semen analysis" in test_name:
#                 ot.semen_analysis = getattr(
#                     ot,
#                     "semen_analysis",
#                     None
#                 )

#             # --------------------------------------
#             # MCS
#             # --------------------------------------
#             elif "mcs" in test_name:

#                 # Microscopy is excluded for these specimen types.
#                 excluded_microscopy = [
#                     "urethral swab",
#                     "ear swab",
#                     "blood culture",
#                 ]

#                 if not any(
#                     item in test_name
#                     for item in excluded_microscopy
#                 ):
#                     ot.microscopy = getattr(
#                         ot,
#                         "microscopy",
#                         None
#                     )

#                 # Macroscopy is shown for urine and semen MCS.
#                 if any(
#                     item in test_name
#                     for item in ["urine", "semen"]
#                 ):
#                     ot.macroscopy = getattr(
#                         ot,
#                         "macroscopy",
#                         None
#                     )

#                 ot.culture = getattr(
#                     ot,
#                     "culture",
#                     None
#                 )

#             # --------------------------------------
#             # WIDAL
#             # --------------------------------------
#             elif "widal" in test_name:
#                 ot.widal_result = getattr(
#                     ot,
#                     "widal_result",
#                     None
#                 )

#             # --------------------------------------
#             # ROUTINE TESTS
#             # --------------------------------------
#             # Routine results are stored directly on OrderTest.
#             # The initialized related result attributes remain None.

#         # ==========================================
#         # CENTRALIZED ANTIBIOTIC LIST
#         # ==========================================
#         antibiotics_list = [
#             "Ciprofloxacin",
#             "Ampicillin",
#             "Gentamicin",
#             "Nitrofurantoin",
#             "Ceftriaxone",
#             "Ofloxacin",
#             "Levofloxacin",
#             "Amoxicillin",
#             "Ceftazidime",
#             "Cefuroxime",
#             "Streptomycin",
#             "Erythromycin",
#             "Azithromycin",
#             "Cotrimoxazole",
#         ]

#         # ==========================================
#         # APPROVAL ACTION
#         # ==========================================
#         if request.method == "POST":

#             remark = request.POST.get(
#                 "remark",
#                 ""
#             ).strip()

#             with transaction.atomic():

#                 # Lock and recheck the order to prevent
#                 # concurrent or duplicate approval.
#                 locked_order = (
#                     TestOrder.objects
#                     .select_for_update()
#                     .get(pk=order.pk)
#                 )

#                 if locked_order.status != "awaiting_approval":
#                     messages.warning(
#                         request,
#                         "This order has already been processed "
#                         "or is no longer awaiting approval."
#                     )
#                     return redirect("dashboard")

#                 # ======================================
#                 # SAVE APPROVAL
#                 # ======================================
#                 locked_order.remark = remark
#                 locked_order.status = "approved"
#                 locked_order.approved_by = request.user
#                 locked_order.approved_at = timezone.now()

#                 locked_order.save(
#                     update_fields=[
#                         "remark",
#                         "status",
#                         "approved_by",
#                         "approved_at",
#                     ]
#                 )

#             messages.success(
#                 request,
#                 "Laboratory results approved successfully."
#             )

#             return redirect("dashboard")

#         # ==========================================
#         # DISPLAY APPROVAL PAGE
#         # ==========================================
#         return render(
#             request,
#             "scientist/approve_results.html",
#             {
#                 "order": order,
#                 "order_tests": order_tests,
#                 "antibiotics_list": antibiotics_list,
#             }
#         )

#     except Exception:
#         logger.exception(
#             "Error approving results for order ID %s",
#             order_id
#         )

#         messages.error(
#             request,
#             "Unable to approve results. "
#             "Check the server terminal for details."
#         )

#         return redirect("dashboard")



@login_required
def download_result_pdf(request, order_id):
    import os
    import re
    import html
    import logging
    from collections import defaultdict

    from django.conf import settings
    from django.contrib import messages
    from django.http import HttpResponse
    from django.shortcuts import get_object_or_404, redirect
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        HRFlowable,
        Image,
        KeepTogether,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    logger = logging.getLogger(__name__)


    from reportlab.pdfgen import canvas
        
    class NumberedCanvas(canvas.Canvas):
    
        def __init__(self, *args, **kwargs):
            canvas.Canvas.__init__(self, *args, **kwargs)
            self._saved_page_states = []
    
        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()
    
        def save(self):
            total_pages = len(self._saved_page_states)
    
            for page_num, page_state in enumerate(
                self._saved_page_states,
                start=1
            ):
                self.__dict__.update(page_state)
    
                # Signature ONLY on the final page
                if page_num == total_pages:
                    self.saveState()
    
                    block_width = 2 * inch
                    x = A4[0] - 150 - block_width
                    y = 10
    
                    self.setFont("Helvetica", 8)
                    self.drawCentredString(
                        x + block_width / 2,
                        y + 50,
                        "Signature"
                    )
    
                    self.line(
                        x,
                        y + 20,
                        x + block_width,
                        y + 20
                    )
    
                    self.setFont("Helvetica", 10)
                    self.drawCentredString(
                        x + block_width / 2,
                        y + 5,
                        "Medical Laboratory Scientist"
                    )
    
                    self.restoreState()
    
                canvas.Canvas.showPage(self)
    
            canvas.Canvas.save(self)

    # =====================================================
    # HTML CLEANER
    # Preserve basic formatting while removing unsupported tags.
    # =====================================================
    def clean_html_for_pdf(value):
        if value is None or value == "":
            return "-"

        text = str(value)

        text = re.sub(
            r"<\s*strong\b[^>]*>",
            "<b>",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"</\s*strong\s*>",
            "</b>",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"<\s*em\b[^>]*>",
            "<i>",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"</\s*em\s*>",
            "</i>",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(
            r"<\s*br\s*/?\s*>",
            "<br/>",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(
            r"</\s*(p|div)\s*>",
            "<br/>",
            text,
            flags=re.IGNORECASE,
        )

        # Remove unsupported tags and their attributes.
        text = re.sub(
            r"<(?!/?(?:b|i|br)\b)[^>]*>",
            "",
            text,
            flags=re.IGNORECASE,
        )

        # Remove attributes from permitted formatting tags.
        text = re.sub(
            r"<\s*(b|i)\b[^>]*>",
            lambda match: f"<{match.group(1).lower()}>",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(
            r"<\s*/\s*(b|i)\s*>",
            lambda match: f"</{match.group(1).lower()}>",
            text,
            flags=re.IGNORECASE,
        )

        text = html.escape(text, quote=False)

        # Restore only the permitted formatting tags.
        text = re.sub(r"&lt;(b|i)&gt;", r"<\1>", text)
        text = re.sub(r"&lt;/(b|i)&gt;", r"</\1>", text)
        text = text.replace("&lt;br/&gt;", "<br/>")

        text = html.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()

        return text or "-"

    def safe_paragraph(value, style):
        return Paragraph(clean_html_for_pdf(value), style)

    # =====================================================
    # FETCH APPROVED ORDER
    # =====================================================
    # =====================================================
    # FETCH ORDER AND APPROVED RESULTS
    # =====================================================
    try:
        order = get_object_or_404(
            TestOrder.objects.select_related(
                "patient",
                "approved_by",
            ),
            pk=order_id,
        )

        patient = order.patient

        # Determine the requested report type.
        report_type = request.GET.get(
            "report_type",
            "normal"
        ).strip().lower()

        if report_type not in ["normal", "separate"]:
            messages.error(request, "Invalid report type.")
            return redirect("result_report_list")

        # Fetch approved result-bearing tests only.
        # Panel billing records are excluded.
        approved_tests = (
            order.order_tests.filter(
                test__test_type="single",
                is_approved=True,
            )
            .select_related(
                "test",
                "parent_panel",
                "microscopy",
                "macroscopy",
                "culture",
                "widal_result",
                "semen_analysis",
                "hormonal_profile",
                "malaria_parasite",
                "urinalysis",
            )
            .prefetch_related(
                "culture__antibiotics"
            )
            .order_by("id")
        )

        # -------------------------------------------------
        # NORMAL LABORATORY REPORT
        # -------------------------------------------------
        if report_type == "normal":

            order_tests = list(
                approved_tests.filter(
                    report_type="normal"
                )
            )

            report_title = "NORMAL LABORATORY REPORT"
            report_status = "Normal Laboratory Report"
            file_suffix = "Normal_Report"

        # -------------------------------------------------
        # SEPARATE SUPPLEMENTARY REPORT
        # -------------------------------------------------
        else:

            order_test_id = request.GET.get("order_test_id")

            if not order_test_id:
                messages.error(
                    request,
                    "Please select a supplementary result."
                )
                return redirect("result_report_list")

            order_tests = list(
                approved_tests.filter(
                    id=order_test_id,
                    report_type="separate",
                )
            )

            if not order_tests:
                messages.error(
                    request,
                    "This supplementary result is not approved or does not exist."
                )
                return redirect("result_report_list")

            report_title = "SUPPLEMENTARY LABORATORY REPORT"
            report_status = "Supplementary Report"

            file_suffix = (
                f"Supplementary_{order_tests[0].id}"
            )

        # Do not generate an empty report.
        if not order_tests:
            messages.warning(
                request,
                "There are no approved results available for this report."
            )
            return redirect("result_report_list")

        # Date for the selected report.
        approved_at = max(
            (
                ot.approved_at
                for ot in order_tests
                if ot.approved_at
            ),
            default=order.approved_at,
        )
    # try:
    #     order = get_object_or_404(
    #         TestOrder.objects.select_related(
    #             "patient",
    #             "approved_by",
    #         ),
    #         pk=order_id,
    #         status="approved",
    #     )

    #     patient = order.patient

    #     # Fetch result-bearing tests only.
    #     # Panel billing records are not individual laboratory results.
    #     order_tests = list(
    #         order.order_tests.filter(
    #             test__test_type="single"
    #         )
    #         .select_related(
    #             "test",
    #             "parent_panel",
    #             "microscopy",
    #             "macroscopy",
    #             "culture",
    #             "widal_result",
    #             "semen_analysis",
    #         )
    #         .prefetch_related(
    #             "culture__antibiotics"
    #         )
    #         .order_by("id")
    #     )

        # =====================================================
        # RESPONSE AND FILE NAME
        # =====================================================
        patient_full_name = re.sub(
            r"[^A-Za-z0-9_-]+",
            "_",
            f"{patient.first_name}_{patient.last_name}",
        ).strip("_")

        # file_name = f"{patient_full_name}_Lab_Report_{order.pk}.pdf"
        file_name = (
            f"{patient_full_name}_{file_suffix}_"
            f"Order_{order.pk}.pdf"
        )

        response = HttpResponse(content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="{file_name}"'
        )

        # =====================================================
        # PDF DOCUMENT
        # =====================================================
        doc = SimpleDocTemplate(
            response,
            pagesize=A4,
            rightMargin=35,
            leftMargin=35,
            topMargin=10,
            bottomMargin=40,
            # title=f"Laboratory Report - Order {order.pk}",
            title=f"{report_title} - Order {order.pk}",
            author="SOLUTION LIS",
        )

        elements = []
        styles = getSampleStyleSheet()

        # =====================================================
        # STYLES
        # =====================================================
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Heading1"],
            fontSize=18,
            leading=22,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0F5132"),
            spaceAfter=3,
        )

        subtitle_style = ParagraphStyle(
            "ReportSubtitle",
            parent=styles["Normal"],
            fontSize=8,
            leading=11,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#66736B"),
        )

        section_style = ParagraphStyle(
            "ReportSection",
            parent=styles["Heading2"],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#0F5132"),
            spaceBefore=10,
            spaceAfter=6,
            keepWithNext=True,
            
        )

        label_style = ParagraphStyle(
            "ReportLabel",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#333333"),
        )

        value_style = ParagraphStyle(
            "ReportValue",
            parent=styles["Normal"],
            fontSize=8,
            leading=10,
            wordWrap="CJK",
        )

        normal_style = ParagraphStyle(
            "ResultNormal",
            parent=value_style,
        )

        abnormal_style = ParagraphStyle(
            "ResultAbnormal",
            parent=value_style,
            textColor=colors.red,
        )

        table_header_style = ParagraphStyle(
            "TableHeader",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        )

        # =====================================================
        # HEADER
        # =====================================================
        logo_path = os.path.join(
            settings.BASE_DIR,
            "static",
            "images",
            "logo.png",
        )

        logo = ""

        if os.path.exists(logo_path):
            logo = Image(
                logo_path,
                width=0.75 * inch,
                height=0.75 * inch,
            )
            logo.hAlign = "CENTER"

        # hospital_name = Paragraph(
        #     "MEDICAL LABORATORY REPORT",
        #     title_style,
        # )

        hospital_name = Paragraph(
            report_title,
            title_style,
        )

        hospital_subtitle = Paragraph(
            "Professional Diagnostic Laboratory Services<br/>"
            "Accurate | Reliable | Timely",
            subtitle_style,
        )

        header_table = Table(
            [
                [logo, hospital_name],
                ["", hospital_subtitle],
            ],
            colWidths=[0.9 * inch, 5.9 * inch],
        )

        header_table.setStyle(
            TableStyle([
                ("SPAN", (1, 0), (1, 1)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ])
        )

        elements.extend([
            header_table,
            Spacer(1, 12),
            HRFlowable(
                width="100%",
                thickness=1,
                color=colors.HexColor("#0F5132"),
            ),
            Spacer(1, 4),
        ])

        # =====================================================
        # PATIENT INFORMATION
        # =====================================================
        elements.append(
            Paragraph("PATIENT INFORMATION", section_style)
        )

        full_name = " ".join(
            part for part in [
                patient.first_name,
                getattr(patient, "middle_name", ""),
                patient.last_name,
            ]
            if part
        )

        # approved_at = getattr(order, "approved_at", None)
        # approved_date = (
        #     approved_at.strftime("%d %b %Y, %H:%M")
        #     if approved_at
        #     else "-"
        # )

        approved_date = (
            approved_at.strftime("%d %b %Y, %H:%M")
            if approved_at
            else "-"
        )

        gender = (
            patient.get_gender_display()
            if hasattr(patient, "get_gender_display")
            else "-"
        )

        age = getattr(patient, "age", None)
        age_text = f"{age} years" if age is not None else "-"

        patient_data = [
            [
                Paragraph("Patient Name", label_style),
                safe_paragraph(full_name, value_style),
                Paragraph("Order ID", label_style),
                safe_paragraph(f"#{order.pk}", value_style),
            ],
            [
                Paragraph("Patient ID", label_style),
                safe_paragraph(
                    getattr(patient, "patient_id", "-"),
                    value_style,
                ),
                Paragraph("Date Approved", label_style),
                safe_paragraph(approved_date, value_style),
            ],
            [
                Paragraph("Age / Gender", label_style),
                safe_paragraph(f"{age_text} / {gender}", value_style),
                Paragraph("Report Status", label_style),
                safe_paragraph("Final Report", value_style),
            ],
            [
                Paragraph("Phone", label_style),
                safe_paragraph(
                    getattr(patient, "phone", None) or "-",
                    value_style,
                ),
                Paragraph("Address", label_style),
                safe_paragraph(
                    getattr(patient, "address", None) or "-",
                    value_style,
                ),
            ],
        ]

        patient_table = Table(
            patient_data,
            colWidths=[
                1.15 * inch,
                2.2 * inch,
                1.15 * inch,
                2.2 * inch,
            ],
            hAlign="LEFT",
        )

        patient_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, -1), (-1, -1), 0.5,
                 colors.HexColor("#E2E8E4")),
            ])
        )

        lab_results_style = ParagraphStyle(
            'LabResultsStyle',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=11,
            alignment=TA_CENTER,
        )

        elements.extend([
            patient_table,
            Spacer(1, 4),
            Paragraph("LABORATORY RESULTS", lab_results_style),
            # Paragraph("LABORATORY RESULTS", section_style),
        ])

        
        # =====================================================
        # HORMONAL PROFILE
        # =====================================================
        for ot in order_tests:

            test_name_lower = ot.test.name.lower().strip()

            if "hormonal profile" not in test_name_lower:
                continue

            hormonal = getattr(ot, "hormonal_profile", None)

            elements.append(
                Paragraph(
                    f"{clean_html_for_pdf(ot.test.name.upper())} RESULTS",
                    section_style
                )
            )

            elements.append(Spacer(1, 4))

            if not hormonal:
                elements.append(
                    Paragraph(
                        "No Hormonal Profile result entered.",
                        value_style
                    )
                )
                elements.append(Spacer(1, 8))
                continue

            # -------------------------------------------------
            # HORMONAL PARAMETERS
            # No reference-range fields are stored in the model.
            # -------------------------------------------------
            hormonal_parameters = [
                ("FOLLICLE STIMULATING HORMONE (FSH)", hormonal.fsh, "mIU/mL"),
                ("LUTEINIZING HORMONE (LH)", hormonal.lh, "mIU/mL"),
                ("PROLACTIN", hormonal.prolactin, "ng/mL"),
                ("ESTRADIOL (E2)", hormonal.estradiol, "pg/mL"),
                ("PROGESTERONE (PROG)", hormonal.progesterone, "ng/mL"),
            ]

            hormonal_data = [[
                Paragraph("<b>PARAMETER</b>", table_header_style),
                Paragraph("<b>RESULT</b>", table_header_style),
                Paragraph("<b>UNIT</b>", table_header_style),
            ]]

            for parameter_name, result, unit in hormonal_parameters:

                if result not in [None, ""]:

                    hormonal_data.append([
                        safe_paragraph(parameter_name, value_style),
                        safe_paragraph(
                            f"<b>{result}</b>",
                            value_style
                        ),
                        safe_paragraph(unit, value_style),
                    ])

            # -------------------------------------------------
            # CYCLE INFORMATION
            # -------------------------------------------------
            cycle_information = []

            if hormonal.day_3:
                cycle_information.append("Day 3")

            if hormonal.day_21:
                cycle_information.append("Day 21")

            if hormonal.cycle_phase:
                cycle_information.append(
                    hormonal.cycle_phase.title()
                )

            if cycle_information:
                hormonal_data.append([
                    Paragraph("<b>CYCLE INFORMATION</b>", value_style),
                    safe_paragraph(
                        ", ".join(cycle_information),
                        value_style
                    ),
                    "",
                ])

            # -------------------------------------------------
            # COMMENT
            # -------------------------------------------------
            if hormonal.comment:
                hormonal_data.append([
                    Paragraph("<b>COMMENT</b>", value_style),
                    safe_paragraph(hormonal.comment, value_style),
                    "",
                ])

            if len(hormonal_data) == 1:
                hormonal_data.append([
                    Paragraph("No hormonal results recorded.", value_style),
                    "",
                    "",
                ])

            hormonal_table = Table(
                hormonal_data,
                colWidths=[
                    3.0 * inch,
                    2.0 * inch,
                    1.7 * inch,
                ],
                repeatRows=1,
                hAlign="LEFT",
            )

            hormonal_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F5132")),

                    ("GRID", (0, 0), (-1, -1), 0.35,
                     colors.HexColor("#D5DDD8")),

                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white,
                        colors.HexColor("#FAFCFA"),
                    ]),

                    ("VALIGN", (0, 0), (-1, -1), "TOP"),

                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ])
            )

            elements.extend([
                hormonal_table,
                Spacer(1, 8),
            ])


        # =====================================================
        # MALARIA PARASITE
        # =====================================================
        for ot in order_tests:

            test_name_lower = ot.test.name.lower().strip()

            if "malaria" not in test_name_lower:
                continue

            malaria = getattr(ot, "malaria_parasite", None)

            elements.append(
                Paragraph(
                    f"{clean_html_for_pdf(ot.test.name.upper())} RESULT",
                    section_style
                )
            )

            if not malaria:
                elements.append(
                    Paragraph(
                        "No Malaria Parasite result entered.",
                        value_style
                    )
                )
                elements.append(Spacer(1, 8))
                continue

            malaria_data = [
                [
                    Paragraph("<b>TEST</b>", table_header_style),
                    Paragraph("<b>RESULT</b>", table_header_style),
                ],
                [
                    Paragraph("Malaria Parasite", value_style),
                    safe_paragraph(malaria.result, value_style),
                ],
            ]

            malaria_table = Table(
                malaria_data,
                colWidths=[3.0 * inch, 3.7 * inch],
                repeatRows=1,
                hAlign="LEFT",
            )

            malaria_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F5132")),
                    ("GRID", (0, 0), (-1, -1), 0.35,
                     colors.HexColor("#D5DDD8")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ])
            )

            elements.extend([
                malaria_table,
                Spacer(1, 8),
            ])


        # =====================================================
        # URINALYSIS
        # =====================================================
        for ot in order_tests:

            test_name_lower = ot.test.name.lower().strip()

            if "urinalysis" not in test_name_lower:
                continue

            urinalysis = getattr(ot, "urinalysis", None)

            elements.append(
                Paragraph(
                    f"{clean_html_for_pdf(ot.test.name.upper())} RESULTS",
                    section_style
                )
            )

            if not urinalysis:
                elements.append(
                    Paragraph(
                        "No Urinalysis result entered.",
                        value_style
                    )
                )
                elements.append(Spacer(1, 8))
                continue

            urinalysis_data = [[
                Paragraph("<b>PARAMETER</b>", table_header_style),
                Paragraph("<b>RESULT</b>", table_header_style),
            ]]

            # Physical examination
            physical_fields = [
                ("Colour", urinalysis.colour),
                ("Appearance", urinalysis.appearance),
                ("Specific Gravity", urinalysis.specific_gravity),
                ("pH", urinalysis.ph),
            ]

            physical_rows_added = False

            for label, result in physical_fields:

                if result not in [None, ""]:

                    if not physical_rows_added:
                        urinalysis_data.append([
                            Paragraph(
                                "<b>PHYSICAL EXAMINATION</b>",
                                value_style
                            ),
                            "",
                        ])
                        physical_rows_added = True

                    urinalysis_data.append([
                        safe_paragraph(label, value_style),
                        safe_paragraph(result, value_style),
                    ])

            # Chemical examination
            chemical_fields = [
                ("Protein", urinalysis.protein),
                ("Glucose", urinalysis.glucose),
                ("Ketones", urinalysis.ketones),
                ("Bilirubin", urinalysis.bilirubin),
                ("Urobilinogen", urinalysis.urobilinogen),
                ("Blood", urinalysis.blood),
                ("Nitrite", urinalysis.nitrite),
                ("Leukocyte Esterase", urinalysis.leukocyte_esterase),
            ]

            chemical_rows_added = False

            for label, result in chemical_fields:

                if result not in [None, ""]:

                    if not chemical_rows_added:
                        urinalysis_data.append([
                            Paragraph(
                                "<b>CHEMICAL EXAMINATION</b>",
                                value_style
                            ),
                            "",
                        ])
                        chemical_rows_added = True

                    urinalysis_data.append([
                        safe_paragraph(label, value_style),
                        safe_paragraph(result, value_style),
                    ])

            if len(urinalysis_data) == 1:
                urinalysis_data.append([
                    Paragraph("No urinalysis results recorded.", value_style),
                    "",
                ])

            urinalysis_table = Table(
                urinalysis_data,
                colWidths=[3.0 * inch, 3.7 * inch],
                repeatRows=1,
                hAlign="LEFT",
            )

            urinalysis_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F5132")),

                    ("GRID", (0, 0), (-1, -1), 0.35,
                     colors.HexColor("#D5DDD8")),

                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white,
                        colors.HexColor("#FAFCFA"),
                    ]),

                    ("VALIGN", (0, 0), (-1, -1), "TOP"),

                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ])
            )

            # Give physical and chemical subsection headings a
            # subtle background.
            for row_index, row in enumerate(urinalysis_data[1:], start=1):

                if (
                    isinstance(row[0], Paragraph)
                    and row[1] == ""
                ):
                    urinalysis_table.setStyle(
                        TableStyle([
                            ("SPAN", (0, row_index), (-1, row_index)),
                            ("BACKGROUND", (0, row_index), (-1, row_index),
                             colors.HexColor("#EAF3ED")),
                        ])
                    )

            elements.extend([
                urinalysis_table,
                Spacer(1, 8),
            ])


        # =====================================================
        # GENERAL RESULTS
        # Group components beneath their panel, without showing
        # the panel's separate billing record as a result.
        # =====================================================
        result_data = [[
            Paragraph("TEST", table_header_style),
            Paragraph("RESULT", table_header_style),
            Paragraph("UNIT", table_header_style),
            Paragraph("REFERENCE RANGE", table_header_style),
        ]]

        panel_groups = defaultdict(list)
        standalone_tests = []

        for ot in order_tests:
            test_name = ot.test.name.lower().strip()

            # These have their own detailed sections below.
            if (
                "semen analysis" in test_name
                or "widal" in test_name
                or "mcs" in test_name
                or "hormonal profile" in test_name
                or "malaria" in test_name
                or "urinalysis" in test_name
            ):
                continue

            if ot.parent_panel_id:
                panel_groups[ot.parent_panel_id].append(ot)
            else:
                standalone_tests.append(ot)

        # Map component groups to panel names.
        panel_names = {
            ot.parent_panel_id: ot.parent_panel.name
            for ot in order_tests
            if ot.parent_panel_id and ot.parent_panel
        }

        # Track the last row of each test or panel group.
        group_end_rows = []

        # Display each panel and its components once.
        for panel_id, components in panel_groups.items():
            panel_name = panel_names.get(panel_id, "Panel")

            result_data.append([
                Paragraph(
                    f"<b>{clean_html_for_pdf(panel_name)}</b>",
                    value_style,
                ),
                "",
                "",
                "",
            ])

            for ot in components:
                result_style = (
                    abnormal_style if ot.is_abnormal else normal_style
                )

                result_data.append([
                    safe_paragraph(ot.test.name, value_style),
                    safe_paragraph(
                        f"<b>{ot.result or '-'}</b>",
                        result_style,
                    ),
                    safe_paragraph(ot.unit or "-", value_style),
                    safe_paragraph(
                        ot.reference_range or "-",
                        value_style,
                    ),
                ])

            # Record the last component row of this panel.
            group_end_rows.append(len(result_data) - 1)

        # Display standalone tests separately.
        for ot in standalone_tests:
            result_style = (
                abnormal_style if ot.is_abnormal else normal_style
            )

            result_data.append([
                safe_paragraph(ot.test.name, value_style),
                safe_paragraph(
                    f"<b>{ot.result or '-'}</b>",
                    result_style,
                ),
                safe_paragraph(ot.unit or "-", value_style),
                safe_paragraph(
                    ot.reference_range or "-",
                    value_style,
                ),
            ])

            # Each standalone test gets its own bottom border.
            group_end_rows.append(len(result_data) - 1)

        # =====================================================
        # GENERATE GENERAL RESULTS TABLE ONLY WHEN RESULTS EXIST
        # =====================================================

        if len(result_data) > 1:

            result_table = Table(
                result_data,
                colWidths=[
                    2.35 * inch,
                    1.55 * inch,
                    0.8 * inch,
                    1.95 * inch,
                ],
                repeatRows=1,
                hAlign="LEFT",
            )

            result_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                    colors.HexColor("#0F5132")),

                    ("GRID", (0, 0), (-1, -1), 0.35,
                    colors.HexColor("#D5DDD8")),

                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white,
                        colors.HexColor("#FAFCFA"),
                    ]),

                    ("VALIGN", (0, 0), (-1, -1), "TOP"),

                    ("FONTSIZE", (0, 0), (-1, -1), 8),

                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),

                    # Visible border after each test or panel group.
                    *[
                        ("LINEBELOW", (0, row), (-1, row),
                        2.5, colors.HexColor("#0F5132"))
                        for row in group_end_rows
                    ],
                ])
            )

            # Use a separate, safer panel header styling rule.
            for row_index, row in enumerate(result_data[1:], start=1):

                if (
                    isinstance(row[0], Paragraph)
                    and row[1] == ""
                    and row[2] == ""
                    and row[3] == ""
                ):

                    result_table.setStyle(
                        TableStyle([
                            ("SPAN", (0, row_index), (-1, row_index)),
                            ("BACKGROUND", (0, row_index), (-1, row_index),
                            colors.HexColor("#EAF3ED")),
                            ("FONTNAME", (0, row_index), (-1, row_index),
                            "Helvetica-Bold"),
                        ])
                    )

            elements.extend([
                result_table,
                Spacer(1, 8),
            ])

        # if len(result_data) == 1:
        #     result_data.append([
        #         Paragraph("No general results recorded.", value_style),
        #         "",
        #         "",
        #         "",
        #     ])

        # result_table = Table(
        #     result_data,
        #     colWidths=[
        #         2.35 * inch,
        #         1.55 * inch,
        #         0.8 * inch,
        #         1.95 * inch,
        #     ],
        #     repeatRows=1,
        #     hAlign="LEFT",
        # )

        # result_table.setStyle(
        #     TableStyle([
        #         ("BACKGROUND", (0, 0), (-1, 0),
        #          colors.HexColor("#0F5132")),

        #         ("GRID", (0, 0), (-1, -1), 0.35,
        #          colors.HexColor("#D5DDD8")),

        #         ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
        #             colors.white,
        #             colors.HexColor("#FAFCFA"),
        #         ]),

        #         ("VALIGN", (0, 0), (-1, -1), "TOP"),

        #         ("FONTSIZE", (0, 0), (-1, -1), 8),

        #         ("LEFTPADDING", (0, 0), (-1, -1), 5),
        #         ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        #         ("TOPPADDING", (0, 0), (-1, -1), 5),
        #         ("BOTTOMPADDING", (0, 0), (-1, -1), 5),

        #         # Visible border after each test or panel group.
        #         *[
        #             ("LINEBELOW", (0, row), (-1, row),
        #              2.5, colors.HexColor("#0F5132"))
        #             for row in group_end_rows
        #         ],
        #     ])
        # )

        # # Use a separate, safer panel header styling rule.
        # for row_index, row in enumerate(result_data[1:], start=1):
        #     if (
        #         isinstance(row[0], Paragraph)
        #         and row[1] == ""
        #         and row[2] == ""
        #         and row[3] == ""
        #     ):
        #         result_table.setStyle(
        #             TableStyle([
        #                 ("SPAN", (0, row_index), (-1, row_index)),
        #                 ("BACKGROUND", (0, row_index), (-1, row_index),
        #                  colors.HexColor("#EAF3ED")),
        #                 ("FONTNAME", (0, row_index), (-1, row_index),
        #                  "Helvetica-Bold"),
        #             ])
        #         )

        # elements.extend([
        #     result_table,
        #     Spacer(1, 8),
        # ])

        # =====================================================
        # MCS DETAILS
        # =====================================================
        for ot in order_tests:
            test_name = ot.test.name.lower()

            if "mcs" not in test_name:
                continue

            display_name = re.sub(
                r"\bmcs\b",
                "",
                ot.test.name,
                flags=re.IGNORECASE,
            )
            display_name = re.sub(r"\s+", " ", display_name).strip()

            elements.append(
                Paragraph(
                    f"{clean_html_for_pdf(display_name.upper())} RESULT",
                    section_style,
                )
            )

            mcs_data = [[
                Paragraph("TEST TYPE", table_header_style),
                Paragraph("DETAILS", table_header_style),
            ]]

            microscopy = getattr(ot, "microscopy", None)
            macroscopy = getattr(ot, "macroscopy", None)
            culture = getattr(ot, "culture", None)

            # Microscopy
            if microscopy:
                micro_lines = []

                for label, field in [
                    ("Pus Cells", "pus_cells"),
                    ("RBC", "rbc"),
                    ("Epithelial Cells", "epithelial_cells"),
                    ("Bacteria", "bacteria"),
                ]:
                    value = getattr(microscopy, field, None)
                    if value:
                        micro_lines.append(
                            f"<b>{label}:</b> {clean_html_for_pdf(value)}"
                        )

                if micro_lines:
                    mcs_data.append([
                        Paragraph("<b>Microscopy</b>", value_style),
                        Paragraph("<br/>".join(micro_lines), value_style),
                    ])

            # Macroscopy, where recorded
            if macroscopy:
                macro_lines = []

                for field, label in [
                    ("colour", "Colour"),
                    ("appearance", "Appearance"),
                    ("consistency", "Consistency"),
                ]:
                    value = getattr(macroscopy, field, None)
                    if value:
                        macro_lines.append(
                            f"<b>{label}:</b> {clean_html_for_pdf(value)}"
                        )

                if macro_lines:
                    mcs_data.append([
                        Paragraph("<b>Macroscopy</b>", value_style),
                        Paragraph("<br/>".join(macro_lines), value_style),
                    ])

            # Culture — independent of whether microscopy exists
            if culture:
                culture_lines = [
                    f"<b>Organism:</b> "
                    f"{clean_html_for_pdf(culture.organism)}",
                    f"<b>Growth:</b> "
                    f"{clean_html_for_pdf(culture.growth)}",
                ]

                mcs_data.append([
                    Paragraph("<b>Culture</b>", value_style),
                    Paragraph("<br/>".join(culture_lines), value_style),
                ])

                antibiotics = list(culture.antibiotics.all())

                if antibiotics:
                    mcs_data.append([
                        Paragraph("<b>Antibiotic Sensitivity</b>", value_style),
                        "",
                    ])

                    for antibiotic in antibiotics:
                        sensitivity = (
                            antibiotic.get_result_display()
                            if hasattr(antibiotic, "get_result_display")
                            else getattr(antibiotic, "result", "-")
                        )

                        mcs_data.append([
                            safe_paragraph(
                                getattr(antibiotic, "antibiotic", "-"),
                                value_style,
                            ),
                            safe_paragraph(sensitivity, value_style),
                        ])

            if len(mcs_data) == 1:
                mcs_data.append([
                    Paragraph("Result", value_style),
                    Paragraph("No detailed results recorded.", value_style),
                ])

            mcs_table = Table(
                mcs_data,
                colWidths=[2.0 * inch, 4.7 * inch],
                repeatRows=1,
                hAlign="LEFT",
            )

            mcs_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F5132")),
                    ("GRID", (0, 0), (-1, -1), 0.35,
                     colors.HexColor("#D5DDD8")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white,
                        colors.HexColor("#FAFCFA"),
                    ]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ])
            )

            elements.extend([
                mcs_table,
                Spacer(1, 8),
            ])

        # =====================================================
        # WIDAL DETAILS
        # =====================================================
        for ot in order_tests:
            if "widal" not in ot.test.name.lower():
                continue

            widal = getattr(ot, "widal_result", None)
            if not widal:
                continue

            elements.append(
                Paragraph(
                    f"{clean_html_for_pdf(ot.test.name.upper())} RESULT",
                    section_style,
                )
            )

            widal_data = [
                [
                    Paragraph("ORGANISM", table_header_style),
                    Paragraph("O", table_header_style),
                    Paragraph("H", table_header_style),
                ],
                [
                    "Salmonella Typhi",
                    widal.s_typhi_o or "-",
                    widal.s_typhi_h or "-",
                ],
                [
                    "Salmonella Paratyphi A",
                    widal.s_paratyphi_a_o or "-",
                    widal.s_paratyphi_a_h or "-",
                ],
                [
                    "Salmonella Paratyphi B",
                    widal.s_paratyphi_b_o or "-",
                    widal.s_paratyphi_b_h or "-",
                ],
                [
                    "Salmonella Paratyphi C",
                    widal.s_paratyphi_c_o or "-",
                    widal.s_paratyphi_c_h or "-",
                ],
            ]

            if widal.comment:
                widal_data.append([
                    Paragraph("<b>Comment</b>", value_style),
                    Paragraph(
                        clean_html_for_pdf(widal.comment),
                        value_style,
                    ),
                    "",
                ])

            widal_table = Table(
                widal_data,
                colWidths=[3.2 * inch, 1.5 * inch, 1.5 * inch],
                repeatRows=1,
                hAlign="LEFT",
            )

            widal_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F5132")),
                    ("GRID", (0, 0), (-1, -1), 0.35,
                     colors.HexColor("#D5DDD8")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white,
                        colors.HexColor("#FAFCFA"),
                    ]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ])
            )

            elements.extend([
                widal_table,
                Spacer(1, 8),
            ])

        # =====================================================
        # SEMEN ANALYSIS
        # =====================================================
        for ot in order_tests:
            if "semen analysis" not in ot.test.name.lower():
                continue

            semen = getattr(ot, "semen_analysis", None)
            if not semen:
                continue

            elements.append(
                Paragraph(
                    f"{clean_html_for_pdf(ot.test.name.upper())} DETAILS",
                    section_style,
                )
            )

            semen_fields = [
                ("Days of Abstinence", "days_of_abstinence"),
                ("Method of Production", "method_of_production"),
                ("Time of Production", "time_of_production"),
                ("Time Received", "time_received"),
                ("Time Processed", "time_processed"),
                ("Volume", "volume"),
                ("Colour", "colour"),
                ("pH", "ph"),
                ("Viscosity", "viscosity"),
                ("Liquefaction Time", "liquefaction_time"),
                ("Pus Cells", "pus_cells"),
                ("Yeast Cells", "yeast_cells"),
                ("Bacteria", "bacteria"),
                ("Epithelial Cells", "epithelial_cells"),
                ("RBC", "rbc"),
                ("Sperm Cell Concentration", "sperm_cell_concentration"),
                ("Total Sperm Cell Count", "total_sperm_cell_count"),
                ("Active Motility", "motility_active"),
                ("Sluggish Motility", "motility_sluggish"),
                ("Non-Motile", "motility_non_motile"),
                ("Normal Morphology", "morphology_normal"),
            ]

            semen_data = [[
                Paragraph("PARAMETER", table_header_style),
                Paragraph("RESULT", table_header_style),
            ]]

            for label, field in semen_fields:
                value = getattr(semen, field, None)
                semen_data.append([
                    safe_paragraph(label, value_style),
                    safe_paragraph(value or "-", value_style),
                ])

            if semen.comment:
                semen_data.append([
                    Paragraph("<b>Comment</b>", value_style),
                    safe_paragraph(semen.comment, value_style),
                ])

            semen_table = Table(
                semen_data,
                colWidths=[3.0 * inch, 3.7 * inch],
                repeatRows=1,
                hAlign="LEFT",
            )

            semen_table.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F5132")),
                    ("GRID", (0, 0), (-1, -1), 0.35,
                     colors.HexColor("#D5DDD8")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white,
                        colors.HexColor("#FAFCFA"),
                    ]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ])
            )

            elements.extend([
                semen_table,
                Spacer(1, 8),
            ])

        

        # =====================================================
        # OVERALL REMARK
        # =====================================================
        if order.remark:
            elements.append(
                Paragraph("OVERALL REMARK", section_style)
            )
            elements.append(
                safe_paragraph(order.remark, value_style)
            )
            elements.append(Spacer(1, 12))

        # =====================================================
        # SIGNATURE
        # =====================================================
        # signature_path = os.path.join(
        #     settings.BASE_DIR,
        #     "static",
        #     "images",
        #     "default_signature1.png",
        # )

        # if os.path.exists(signature_path):
        #     signature = Image(
        #         signature_path,
        #         width=1.5 * inch,
        #         height=0.6 * inch,
        #     )
        # else:
        #     signature = Paragraph("", value_style)

        # signature_line = HRFlowable(
        #     width=1.8 * inch,
        #     thickness=0.8,
        #     color=colors.black,
        # )

        # signature_table = Table(
        #     [
        #         ["", signature],
        #         ["", Paragraph("Authorized Signature", normal_style)],
        #         ["", signature_line],
        #         [
        #             "",
        #             Paragraph("Medical Laboratory Scientist", normal_style),
        #         ],
        #     ],
        #     colWidths=[4.7 * inch, 1.8 * inch],
        #     hAlign="LEFT",
        # )

        # signature_table.setStyle(
        #     TableStyle([
        #         ("ALIGN", (1, 0), (1, -1), "CENTER"),
        #         ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        #         ("LEFTPADDING", (0, 0), (-1, -1), 0),
        #         ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        #         ("TOPPADDING", (0, 0), (-1, -1), 2),
        #         ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        #     ])
        # )

        # elements.extend([
        #     Spacer(1, 12),
        #     KeepTogether([signature_table]),
        # ])

        # =====================================================
        # WATERMARK
        # =====================================================
        def add_watermark(canvas, document):
            canvas.saveState()

            # A subtle diagonal watermark behind the report content.
            canvas.setFillColor(colors.HexColor("#0F5132"))
            try:
                canvas.setFillAlpha(0.055)
            except (AttributeError, TypeError):
                pass

            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.setFont("Helvetica-Bold", 34)
            canvas.drawCentredString(0, 0, "SOLUTION LIS")

            canvas.restoreState()

        # =====================================================
        # BUILD PDF
        # =====================================================
        doc.build(
            elements,
            onFirstPage=add_watermark,
            onLaterPages=add_watermark,
            canvasmaker=NumberedCanvas,
        )

        return response

    except Exception:
        logger.exception(
            "Error generating laboratory report for order %s",
            order_id,
        )

        messages.error(
            request,
            "Unable to generate the laboratory report. Please try again.",
        )

        return redirect("result_report_list")

  # Patient Details


@login_required
def export_monthly_pdf(request):
    if request.user.role not in ['reception', 'admin']:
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

    # ==========================================
    # ACCESS CONTROL
    # ==========================================
    if request.user.role not in ["admin", "accountant"]:
        messages.error(
            request,
            "You do not have permission to access inventory."
        )
        return redirect("dashboard")

    try:

        # ==========================================
        # INVENTORY ITEMS
        # ==========================================
        items = InventoryItem.objects.all().order_by("name")

        # ==========================================
        # FORMS
        # ==========================================
        form = InventoryForm()
        transaction_form = InventoryTransactionForm()

        # ==========================================
        # HANDLE POST REQUESTS
        # ==========================================
        if request.method == "POST":

            action = request.POST.get("action")

            # --------------------------------------
            # REGISTER NEW INVENTORY ITEM
            # --------------------------------------
            if action == "add_item":

                form = InventoryForm(request.POST)

                if form.is_valid():

                    form.save()

                    messages.success(
                        request,
                        "Inventory item registered successfully."
                    )

                    return redirect("inventory_dashboard")

                messages.error(
                    request,
                    "Please correct the errors in the inventory item form."
                )

            # --------------------------------------
            # RECORD STOCK IN
            # --------------------------------------
            elif action == "stock_in":

                transaction_form = InventoryTransactionForm(request.POST)

                if transaction_form.is_valid():

                    stock_transaction = transaction_form.save(commit=False)

                    # SECURITY: Only Stock In is allowed here.
                    if stock_transaction.transaction_type != "in":

                        transaction_form.add_error(
                            "transaction_type",
                            "Only Stock In transactions are permitted here."
                        )

                    else:

                        stock_transaction.performed_by = request.user

                        # Stock In is not linked to a test order.
                        stock_transaction.order_test = None

                        try:

                            # The InventoryTransaction model's save()
                            # method must update the inventory quantity.
                            stock_transaction.save()

                            messages.success(
                                request,
                                (
                                    f"Stock added successfully: "
                                    f"{stock_transaction.item.name} — "
                                    f"{stock_transaction.quantity} "
                                    f"{stock_transaction.item.unit} received."
                                )
                            )

                            return redirect("inventory_dashboard")

                        except ValidationError as e:

                            transaction_form.add_error(None, str(e))

                            messages.error(
                                request,
                                "Stock In could not be completed. Please review the error."
                            )

                else:

                    messages.error(
                        request,
                        "Please correct the errors in the Stock In form."
                    )

            else:

                messages.error(
                    request,
                    "Invalid inventory request. Please try again."
                )

        # ==========================================
        # LOW STOCK ITEMS
        # ==========================================
        low_stock_items = items.filter(
            quantity__lte=F("minimum_threshold")
        )
        # ==========================================
        # CHECK EXISTING LOW STOCK ITEMS
        # ==========================================

        from .signals import check_inventory_stock

        for item in low_stock_items:
            check_inventory_stock(item)

        # ==========================================
        # STOCK SUMMARY
        # ==========================================
        total_items = items.count()

        low_stock_count = low_stock_items.count()

        # Count inventory types with a positive quantity.
        in_stock_count = items.filter(quantity__gt=0).count()

        out_of_stock_count = items.filter(quantity__lte=0).count()

        # ==========================================
        # INVENTORY TRANSACTION HISTORY
        # ==========================================
        transactions = (
            InventoryTransaction.objects
            .select_related("item", "performed_by")
            .order_by("-created_at")[:50]
        )
        # ==========================================
        # INVENTORY NOTIFICATIONS
        # ==========================================

        inventory_notifications = (
            InventoryNotification.objects
            .filter(
                recipient=request.user,
                is_read=False
            )
            .select_related("item")
            .order_by("-created_at")[:10]
        )

        unread_notification_count = (
            InventoryNotification.objects
            .filter(
                recipient=request.user,
                is_read=False
            )
            .count()
        )

        # ==========================================
        # CONTEXT
        # ==========================================
        context = {
            "items": items,
            "form": form,
            "transaction_form": transaction_form,
            "low_stock_items": low_stock_items,
            "low_stock_count": low_stock_count,
            "total_items": total_items,
            "in_stock_count": in_stock_count,
            "out_of_stock_count": out_of_stock_count,
            "transactions": transactions,
            "inventory_notifications": inventory_notifications,
            "unread_notification_count": unread_notification_count,
        }

        return render(
            request,
            "manager/inventory.html",
            context
        )

    except ValidationError as e:

        logger.warning(
            "Inventory validation error: %s",
            str(e)
        )

        messages.error(request, str(e))

        return redirect("inventory_dashboard")

    except Exception:

        logger.exception(
            "Unable to load inventory dashboard."
        )

        messages.error(
            request,
            "Unable to load inventory dashboard. Please try again."
        )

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


@login_required
def test_inventory_config(request):

    if request.user.role != "admin":
        messages.error(
            request,
            "You do not have permission to configure test inventory."
        )
        return redirect("dashboard")

    tests = (
        Test.objects
        .filter(test_type="single")
        .annotate(
            requirement_count=Count("inventory_requirements")
        )
        .order_by("name")
    )

    context = {
        "tests": tests,
    }

    return render(
        request,
        "manager/test_inventory_config.html",
        context
    )

@login_required
def configure_test_inventory(request, test_id):

    if request.user.role != "admin":
        messages.error(
            request,
            "You do not have permission to configure test inventory."
        )
        return redirect("dashboard")

    test = get_object_or_404(
        Test,
        id=test_id,
        test_type="single"
    )

    formset = TestInventoryRequirementFormSet(
        request.POST or None,
        instance=test
    )

    if request.method == "POST":

        if formset.is_valid():

            formset.save()

            messages.success(
                request,
                f"Inventory requirements for {test.name} "
                "have been saved successfully."
            )

            return redirect(
                "configure_test_inventory",
                test_id=test.id
            )

        messages.error(
            request,
            "Please correct the errors in the inventory requirements."
        )

    context = {
        "test": test,
        "formset": formset,
    }

    return render(
        request,
        "manager/configure_test_inventory.html",
        context
    )


@login_required
def inventory_notifications(request):

    # ==========================================
    # ACCESS CONTROL
    # ==========================================
    if request.user.role not in ["admin", "accountant"]:
        messages.error(
            request,
            "You do not have permission to access inventory notifications."
        )
        return redirect("dashboard")

    # ==========================================
    # MARK ALL USER NOTIFICATIONS AS READ
    # ==========================================
    InventoryNotification.objects.filter(
        recipient=request.user,
        is_read=False
    ).update(is_read=True)

    # ==========================================
    # FETCH NOTIFICATION HISTORY
    # ==========================================
    notifications = (
        InventoryNotification.objects
        .filter(recipient=request.user)
        .select_related("item")
        .order_by("-created_at")
    )

    # ==========================================
    # PAGE CONTEXT
    # ==========================================
    context = {
        "notifications": notifications,
    }

    return render(
        request,
        "manager/inventory_notifications.html",
        context
    )
