from django.contrib import admin

# Register your models here.
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Patient


# =====================================================
# CUSTOM USER ADMIN
# =====================================================

@admin.register(User)
class UserAdmin(BaseUserAdmin):

    list_display = ('username', 'email', 'role', 'is_staff', 'is_active')
    list_filter = ('role', 'is_staff', 'is_active')

    search_fields = ('username', 'email')

    ordering = ('username',)

    fieldsets = BaseUserAdmin.fieldsets + (
        ('Role Information', {'fields': ('role',)}),
    )

    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Role Information', {'fields': ('role',)}),
    )


# =====================================================
# PATIENT ADMIN
# =====================================================

@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):

    # ================= DISPLAY =================
    list_display = (
        'patient_id',
        'first_name',
        'last_name',
        'gender',
        'age',
        'phone',
        'created_at'
    )

    # ================= FILTER =================
    list_filter = (
        'gender',
        'marital_status',
        'religion',
        'created_at'
    )

    # ================= SEARCH =================
    search_fields = (
        'patient_id',
        'first_name',
        'last_name',
        'phone',
        'email'
    )

    # ================= ORDER =================
    ordering = ('-created_at',)

    # ================= READONLY =================
    readonly_fields = ('patient_id', 'created_at', 'age')

    # ================= FIELD ORGANIZATION =================
    fieldsets = (
        ('Basic Information', {
            'fields': (
                'first_name',
                'middle_name',
                'last_name',
                'date_of_birth',
                'age',
                'gender',
            )
        }),
        ('Contact Information', {
            'fields': (
                'phone',
                'email',
                'address',
            )
        }),
        ('Demographics', {
            'fields': (
                'marital_status',
                'religion',
                'nationality',
                'state',
                'lga',
            )
        }),
        ('System Info', {
            'fields': (
                'patient_id',
                'created_at',
            )
        }),
    )