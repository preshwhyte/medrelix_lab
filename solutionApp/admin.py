
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    User,
    Patient,
    InventoryItem,
    InventoryTransaction,
    TestInventoryRequirement,
)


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

    list_display = (
        'patient_id',
        'first_name',
        'last_name',
        'gender',
        'age',
        'phone',
        'created_at'
    )

    list_filter = (
        'gender',
        'marital_status',
        'religion',
        'created_at'
    )

    search_fields = (
        'patient_id',
        'first_name',
        'last_name',
        'phone',
        'email'
    )

    ordering = ('-created_at',)

    readonly_fields = ('patient_id', 'created_at', 'age')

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


# =====================================================
# INVENTORY ITEM ADMIN
# =====================================================

@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'quantity',
        'unit',
        'minimum_threshold',
        'stock_status',
        'updated_at',
    )

    search_fields = ('name',)

    list_filter = ('unit',)

    readonly_fields = ('updated_at',)

    ordering = ('name',)

    def stock_status(self, obj):
        return 'LOW STOCK' if obj.is_low_stock else 'AVAILABLE'

    stock_status.short_description = 'Stock Status'


# =====================================================
# TEST INVENTORY REQUIREMENT ADMIN
# =====================================================

@admin.register(TestInventoryRequirement)
class TestInventoryRequirementAdmin(admin.ModelAdmin):

    list_display = (
        'test',
        'inventory_item',
        'quantity_required',
    )

    list_filter = ('test',)

    search_fields = (
        'test__name',
        'inventory_item__name',
    )

    ordering = ('test__name',)


# =====================================================
# INVENTORY TRANSACTION ADMIN
# =====================================================

@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):

    list_display = (
        'item',
        'transaction_type',
        'quantity',
        'order_test',
        'performed_by',
        'created_at',
    )

    list_filter = (
        'transaction_type',
        'created_at',
    )

    search_fields = (
        'item__name',
        'order_test__test__name',
    )

    readonly_fields = (
        'item',
        'transaction_type',
        'quantity',
        'order_test',
        'performed_by',
        'created_at',
    )

    ordering = ('-created_at',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
