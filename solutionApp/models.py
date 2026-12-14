from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from datetime import date
from decimal import Decimal
from django.db.models import Sum
from django.core.exceptions import ValidationError
# Create your models here.
# =====================================================
# USER MODEL (ROLE-BASED AUTH)
# =====================================================

class User(AbstractUser):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('reception', 'Receptionist'),
        ('scientist', 'Lab Scientist'),
        ('accountant', 'Accountant'),
    )

    role = models.CharField(max_length=20, choices=ROLE_CHOICES)

    def __str__(self):
        return f"{self.username} ({self.role})"
    


# =====================================================
# PATIENT MODEL
# =====================================================

class Patient(models.Model):

    # ================= BASIC INFO =================

    GENDER_CHOICES = (
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    )

    MARITAL_STATUS = (
        ('single', 'Single'),
        ('married', 'Married'),
        ('divorced', 'Divorced'),
    )

    RELIGION_CHOICES = (
        ('christian', 'Christian'),
        ('muslim', 'Muslim'),
        ('traditional', 'Traditional'),
        ('other', 'Other'),
    )

    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(
        max_length=100,
        blank=True,
        default=""
    )
    last_name = models.CharField(max_length=100)

    email = models.EmailField(
        blank=True,
        default=""
    )

    date_of_birth = models.DateField(blank=True, null=True)

    gender = models.CharField(
        max_length=10,
        choices=GENDER_CHOICES
    )

    marital_status = models.CharField(
        max_length=20,
        choices=MARITAL_STATUS,
        blank=True,
        default=""
    )

    nationality = models.CharField(
        max_length=100,
        blank=True,
        default=""
    )

    state = models.CharField(
        max_length=100,
        blank=True,
        default=""
    )

    lga = models.CharField(
        max_length=100,
        blank=True,
        default=""
    )

    religion = models.CharField(
        max_length=20,
        choices=RELIGION_CHOICES,
        blank=True,
        default=""
    )

    phone = models.CharField(max_length=20,blank=True,default="")
    address = models.TextField(blank=True)

    patient_id = models.CharField(
        max_length=30,
        unique=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)



    # ================= PATIENT ID GENERATOR =================

    def save(self, *args, **kwargs):

        if not self.patient_id:

            prefix = "SMD"
            current_year = timezone.now().year

            last_patient = Patient.objects.filter(
                patient_id__startswith=f"{prefix}-{current_year}"
            ).order_by('-patient_id').first()

            if last_patient and "-" in last_patient.patient_id:
                last_number = int(
                    last_patient.patient_id.split('-')[-1]
                )
                new_number = last_number + 1
            else:
                new_number = 1

            self.patient_id = f"{prefix}-{current_year}-{new_number:05d}"

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.patient_id} - {self.first_name} {self.last_name}"
    
    @property
    def age(self):
        if not self.date_of_birth:
            return "-"

        today = date.today()

        return (
            today.year - self.date_of_birth.year -
            ((today.month, today.day) <
            (self.date_of_birth.month, self.date_of_birth.day))
        )

# =====================================================
# TEST CATEGORY
# =====================================================

class TestCategory(models.Model):
    name = models.CharField(max_length=100)

    class Meta:
        verbose_name_plural = "Test Categories"

    def __str__(self):
        return self.name


# =====================================================
# TEST MASTER MODEL
# =====================================================

class Test(models.Model):

    SAMPLE_TYPES = (
        ('blood', 'Blood'),
        ('urine', 'Urine'),
        ('stool', 'Stool'),
        ('swab', 'Swab'),
        ('skin', 'Skin'),
        ('saliva', 'Saliva'),
        ('csf', 'Csf'),
        ('hair', 'Hair')


    )

    TEST_TYPE_CHOICES = (
        ('single', 'Single Test'),
        ('panel', 'Panel Test'),
    )

    category = models.ForeignKey(
        TestCategory,
        on_delete=models.CASCADE,
        related_name="tests"
    )

    name = models.CharField(max_length=150)

    test_type = models.CharField(
        max_length=10,
        choices=TEST_TYPE_CHOICES,
        default='single'
    )

    parent_panel = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,   # ✅ safer
        null=True,
        blank=True,
        related_name='components'
    )

    price = models.DecimalField(max_digits=10, decimal_places=2,  blank=True, null=True)

    unit = models.CharField(max_length=50, blank=True, null=True)
    reference_range = models.CharField(max_length=100, blank=True, null=True)
    sample_type = models.CharField(
        max_length=20,
        choices=SAMPLE_TYPES,
        default='blood'
    )

    turnaround_time = models.IntegerField(
        help_text="In hours",
        default=24
    )

    is_active = models.BooleanField(default=True)

    def clean(self):
        from django.core.exceptions import ValidationError

        # 🚫 Prevent selecting itself as parent
        if self.parent_panel and self.parent_panel == self:
            raise ValidationError("A test cannot be its own parent.")

        # 🚫 Prevent panel inside panel
        if self.parent_panel and self.parent_panel.test_type != "panel":
            raise ValidationError("Parent must be a panel test.")

        # 🚫 If this is a panel, it cannot have a parent
        if self.test_type == "panel" and self.parent_panel:
            raise ValidationError("A panel test cannot have a parent.")

    def save(self, *args, **kwargs):
        self.full_clean()  # ensures clean() runs
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} - ₦{self.price}"

# =====================================================
# TEST ORDER (BOOKING)
# =====================================================


class TestOrder(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('collected', 'Sample Collected'),
        ('processing', 'Processing'),
        ('awaiting_approval', 'Awaiting Approval'),
        ('approved', 'Approved'),
        ('completed', 'Completed'),
    )

    patient = models.ForeignKey(
        'Patient',
        on_delete=models.CASCADE,
        related_name="orders"
    )

    ordered_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="orders_created"
    )

    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_orders"
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='collected'
    )

    # Total amount before discount
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )

    # Discount amount
    discount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00')
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    remark = models.TextField(
        blank=True,
        null=True
    )

    class Meta:
        ordering = ['-created_at']

    # =========================
    # CALCULATE TOTAL
    # =========================

    def calculate_total(self):
        total = self.order_tests.filter(
            is_billable=True
        ).aggregate(
            total=Sum("price")
        )["total"] or Decimal("0.00")

        self.total_amount = total

        self.save(update_fields=["total_amount"])


    # =========================
    # FINAL AMOUNT AFTER DISCOUNT
    # =========================
    @property
    def discounted_total(self):
        return (
            self.total_amount or Decimal('0.00')
        ) - (
            self.discount or Decimal('0.00')
        )

    # =========================
    # TOTAL PAID
    # =========================
    @property
    def total_paid(self):
        return self.payments.aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')

    # =========================
    # REMAINING BALANCE
    # =========================
    @property
    def balance(self):
        return self.discounted_total - self.total_paid

    # =========================
    # PAYMENT STATUS
    # =========================
    @property
    def payment_status(self):
        if (
            self.balance <= Decimal('0.00')
            and self.discounted_total > Decimal('0.00')
        ):
            return "Paid"

        elif self.total_paid > Decimal('0.00'):
            return "Partially Paid"

        return "Unpaid"

    def __str__(self):
        return f"Order #{self.id} - {self.patient.patient_id}"
    


# =====================================================
# ORDER TEST (LINE ITEMS)
# =====================================================
# class OrderTest(models.Model):

#     order = models.ForeignKey(
#         TestOrder,
#         on_delete=models.CASCADE,
#         related_name="order_tests"
#     )

#     test = models.ForeignKey(Test, on_delete=models.CASCADE)

#     # 🔥 Panel reference for grouping ONLY
#     # We do NOT store panel as a test
#     parent_panel = models.ForeignKey(
#         Test,
#         on_delete=models.SET_NULL,
#         null=True,
#         blank=True,
#         related_name="panel_results"
#     )

#     price = models.DecimalField(max_digits=10, decimal_places=2)
#     unit = models.CharField(max_length=50, blank=True, null=True)
#     reference_range = models.CharField(max_length=100, blank=True, null=True)

#     result = models.CharField(max_length=100, blank=True, null=True)
#     is_abnormal = models.BooleanField(default=False)
#     is_approved = models.BooleanField(default=False)

#     def __str__(self):
#         return f"{self.test.name} - Order #{self.order.id}"

#     # 🔥 UPDATED Factory Method
#     @classmethod
#     def create_from_test(cls, order, test):

#         # ✅ If panel → Create ONLY its components
#         if test.test_type == "panel":

#             for sub in test.components.all():

#                 cls.objects.create(
#                     order=order,
#                     test=sub,
#                     parent_panel=test,  # 🔥 Important for grouping
#                     price=sub.price,
#                     unit=sub.unit,
#                     reference_range=sub.reference_range
#                 )

#         else:
#             # ✅ Single test
#             cls.objects.create(
#                 order=order,
#                 test=test,
#                 parent_panel=test.parent_panel,  # If assigned to panel
#                 price=test.price,
#                 unit=test.unit,
#                 reference_range=test.reference_range
#             )



class OrderTest(models.Model):

    REPORT_TYPE_CHOICES = (
        ('normal', 'Normal Laboratory Report'),
        ('separate', 'Separate Supplementary Report'),
    )

    order = models.ForeignKey(
        TestOrder,
        on_delete=models.CASCADE,
        related_name="order_tests"
    )

    test = models.ForeignKey(
        Test,
        on_delete=models.CASCADE
    )

    # Used to group component results under their panel.
    parent_panel = models.ForeignKey(
        Test,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="panel_results"
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    # True = contributes to the patient's bill.
    # False = component record only; no additional charge.
    is_billable = models.BooleanField(default=True)

    unit = models.CharField(
        max_length=50,
        blank=True,
        null=True
    )

    reference_range = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    result = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    is_abnormal = models.BooleanField(default=False)



    inventory_deducted_at = models.DateTimeField(
        null=True,
        blank=True
    )


    # ==========================================
    # INDIVIDUAL RESULT APPROVAL
    # ==========================================

    is_approved = models.BooleanField(default=False)

    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_test_results"
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True
    )

    # ==========================================
    # PDF REPORT DESTINATION
    # ==========================================

    report_type = models.CharField(
        max_length=20,
        choices=REPORT_TYPE_CHOICES,
        default='normal'
    )

    def __str__(self):
        return f"{self.test.name} - Order #{self.order.id}"

    @classmethod
    def create_from_test(cls, order, test):
        """
        Create order records using the correct billing rules.

        Panel:
            One billable panel record at the panel price.
            Non-billable records for each component.

        Single test:
            One billable record at the individual test price.

        Missing prices are stored as 0.00.
        """

        if test.test_type == "panel":

            # Create the billable panel record.
            cls.objects.create(
                order=order,
                test=test,
                parent_panel=None,
                price=(
                    test.price
                    if test.price is not None
                    else Decimal("0.00")
                ),
                unit=test.unit,
                reference_range=test.reference_range,
                is_billable=True,
            )

            # Create non-billable records for panel components.
            for component in test.components.all():

                cls.objects.create(
                    order=order,
                    test=component,
                    parent_panel=test,
                    price=(
                        component.price
                        if component.price is not None
                        else Decimal("0.00")
                    ),
                    unit=component.unit,
                    reference_range=component.reference_range,
                    is_billable=False,
                )

        else:

            # Create a billable record for a standalone test.
            cls.objects.create(
                order=order,
                test=test,
                parent_panel=test.parent_panel,
                price=(
                    test.price
                    if test.price is not None
                    else Decimal("0.00")
                ),
                unit=test.unit,
                reference_range=test.reference_range,
                is_billable=True,
            )




# =====================================================
# PAYMENT MODEL (ACCOUNTANT)
# =====================================================

class Payment(models.Model):
    PAYMENT_METHODS = (
        ('cash', 'Cash'),
        ('transfer', 'Bank Transfer'),
        ('pos', 'POS'),
    )

    order = models.ForeignKey(
        TestOrder,
        on_delete=models.CASCADE,
        related_name='payments'
    )

 

    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS)

    received_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="payments_received"
    )

    date_paid = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-date_paid']

    def __str__(self):
        return f"Order #{self.order.id} - {self.amount}"




class InventoryItem(models.Model):

    name = models.CharField(max_length=200)

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=0
    )

    unit = models.CharField(max_length=50)

    minimum_threshold = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=5
    )

    low_stock_alert_active = models.BooleanField(default=False)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    @property
    def is_low_stock(self):
        return self.quantity <= self.minimum_threshold





class TestInventoryRequirement(models.Model):

    test = models.ForeignKey(
        Test,
        on_delete=models.CASCADE,
        related_name="inventory_requirements"
    )

    inventory_item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="test_requirements"
    )

    quantity_required = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        help_text="Quantity of this inventory item consumed per test."
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["test", "inventory_item"],
                name="unique_inventory_requirement_per_test"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_required__gt=0),
                name="test_inventory_quantity_positive"
            )
        ]

        ordering = ["test__name", "inventory_item__name"]

    def clean(self):

        if self.quantity_required is not None:
            if self.quantity_required <= 0:
                raise ValidationError({
                    "quantity_required":
                    "Required quantity must be greater than zero."
                })

        if self.test_id and self.test.test_type == "panel":
            raise ValidationError(
                "Inventory requirements should be assigned "
                "to individual tests, not panel tests."
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.test.name} - "
            f"{self.inventory_item.name} "
            f"({self.quantity_required} "
            f"{self.inventory_item.unit})"
        )



class InventoryTransaction(models.Model):

    TRANSACTION_TYPES = (
        ("in", "Stock In"),
        ("out", "Stock Out"),
    )

    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="transactions"
    )

    transaction_type = models.CharField(
        max_length=10,
        choices=TRANSACTION_TYPES
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3
    )

    performed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    order_test = models.ForeignKey(
        "OrderTest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_transactions"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):

        from django.db import transaction

        # Prevent editing an existing transaction.
        if self.pk:
            raise ValidationError(
                "Existing inventory transactions cannot be edited. "
                "Create a new transaction instead."
            )

        # Validate quantity.
        if self.quantity is None or self.quantity <= Decimal("0.000"):
            raise ValidationError(
                "Transaction quantity must be greater than zero."
            )

        if self.transaction_type not in ("in", "out"):
            raise ValidationError("Invalid inventory transaction type.")

        with transaction.atomic():

            # Lock the inventory item to prevent simultaneous stock updates.
            item = InventoryItem.objects.select_for_update().get(
                pk=self.item_id
            )

            if self.transaction_type == "in":

                item.quantity += self.quantity

            elif self.transaction_type == "out":

                if item.quantity < self.quantity:
                    raise ValidationError(
                        f"Insufficient stock for {item.name}. "
                        f"Available: {item.quantity}, "
                        f"Required: {self.quantity}."
                    )

                item.quantity -= self.quantity

            item.save(update_fields=["quantity", "updated_at"])

            super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.item.name} - "
            f"{self.transaction_type} - "
            f"{self.quantity}"
        )


class InventoryNotification(models.Model):

    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="inventory_notifications"
    )

    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.CASCADE,
        related_name="notifications"
    )

    title = models.CharField(max_length=200)

    message = models.TextField()

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} - {self.recipient.username}"

    class Meta:
        ordering = ["-created_at"]



# ================================
# MICROBIOLOGY MODELS (NEW)
# ================================
class MacroscopyResult(models.Model):
    order_test = models.OneToOneField(OrderTest, on_delete=models.CASCADE,related_name='macroscopy')
    appearance = models.CharField(max_length=100, blank=True, null=True)
    color = models.CharField(max_length=100, blank=True, null=True)
    turbidity = models.CharField(max_length=100, blank=True, null=True)

class MicroscopyResult(models.Model):
    order_test = models.OneToOneField(
        'OrderTest',
        on_delete=models.CASCADE,
        related_name='microscopy'
    )
    pus_cells = models.CharField(max_length=50, blank=True)
    rbc = models.CharField(max_length=50, blank=True)
    epithelial_cells = models.CharField(max_length=50, blank=True)
    casts = models.CharField(max_length=50, blank=True)
    crystals = models.CharField(max_length=50, blank=True)
    yeast_cells= models.CharField(max_length=50, blank=True)
    bacteria = models.CharField(max_length=50, blank=True)
    gram_reaction = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"Microscopy - OrderTest {self.order_test.id}"


class CultureResult(models.Model):
    order_test = models.OneToOneField(
        'OrderTest',
        on_delete=models.CASCADE,
        related_name='culture'
    )
    organism = models.CharField(max_length=255, blank=True)
    growth = models.CharField(max_length=700, blank=True)

    def __str__(self):
        return f"Culture - OrderTest {self.order_test.id}"


class AntibioticResult(models.Model):
    culture = models.ForeignKey(
        CultureResult,
        on_delete=models.CASCADE,
        related_name='antibiotics'
    )
    antibiotic = models.CharField(max_length=100)

    RESULT_CHOICES = [
        ('+', '+'),
        ('++', '++'),
        ('+++', '+++'),
        ('R', 'R'),
        
    ]
    result = models.CharField(max_length=4, choices=RESULT_CHOICES)

    def __str__(self):
        return f"{self.antibiotic} - {self.result}"

class WidalResult(models.Model):
    order_test = models.OneToOneField(
        OrderTest,
        on_delete=models.CASCADE,
        related_name="widal_result"
    )

    # ============================
    # TITERS
    # ============================
    s_typhi_o = models.CharField(max_length=20, blank=True, null=True)
    s_typhi_h = models.CharField(max_length=20, blank=True, null=True)

    s_paratyphi_a_o = models.CharField(max_length=20, blank=True, null=True)
    s_paratyphi_a_h = models.CharField(max_length=20, blank=True, null=True)

    s_paratyphi_b_o = models.CharField(max_length=20, blank=True, null=True)
    s_paratyphi_b_h = models.CharField(max_length=20, blank=True, null=True)

    s_paratyphi_c_o = models.CharField(max_length=20, blank=True, null=True)
    s_paratyphi_c_h = models.CharField(max_length=20, blank=True, null=True)

    # ============================
    # INTERPRETATION / COMMENT
    # ============================
    comment = models.TextField(blank=True, null=True)


    # ============================
    # TIMESTAMP (GOOD PRACTICE)
    # ============================
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Widal Result for {self.order_test}"


class SemenAnalysis(models.Model):
    order_test = models.OneToOneField(
        'OrderTest',
        on_delete=models.CASCADE,
        related_name='semen_analysis'
    )

    # ============================
    # NEW FIELDS
    # ============================
    days_of_abstinence = models.CharField(max_length=50, blank=True, null=True)
    method_of_production = models.CharField(max_length=100, blank=True, null=True)

    # ============================
    # TIMINGS (NOW CHARFIELD)
    # ============================
    time_of_production = models.CharField(max_length=50, blank=True, null=True)
    time_received = models.CharField(max_length=50, blank=True, null=True)
    time_processed = models.CharField(max_length=50, blank=True, null=True)

    # ============================
    # PHYSICAL EXAMINATION
    # ============================
    volume = models.CharField(max_length=50, blank=True, null=True)  # e.g. "2 ml"
    colour = models.CharField(max_length=50, blank=True, null=True)
    ph = models.CharField(max_length=50, blank=True, null=True)  # e.g. "7.5"
    viscosity = models.CharField(max_length=50, blank=True, null=True)
    liquefaction_time = models.CharField(max_length=50, blank=True, null=True)

    # ============================
    # MICROSCOPY
    # ============================
    pus_cells = models.CharField(max_length=50, blank=True, null=True)
    yeast_cells = models.CharField(max_length=50, blank=True, null=True)
    bacteria= models.CharField(max_length=50, blank=True, null=True)
    epithelial_cells = models.CharField(max_length=50, blank=True, null=True)
    rbc = models.CharField(max_length=50, blank=True, null=True)

    # ============================
    # SPERM ANALYSIS
    # ============================
    sperm_cell_concentration = models.CharField(max_length=50, blank=True, null=True)

    total_sperm_cell_count = models.CharField(max_length=50, blank=True, null=True)  # e.g. "30 million/mL"

    # Motility
    motility_active = models.CharField(max_length=50, blank=True, null=True)      # e.g. "60%"
    motility_sluggish = models.CharField(max_length=50, blank=True, null=True)
    motility_non_motile = models.CharField(max_length=50, blank=True, null=True)

    # Morphology
    morphology_normal = models.CharField(max_length=50, blank=True, null=True)    # e.g. "4%"

    # ============================
    # COMMENT
    # ============================
    comment = models.TextField(blank=True, null=True)

    # ============================
    # TIMESTAMP (DO NOT CHANGE)
    # ============================
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Semen Analysis - OrderTest {self.order_test.id}"



# =====================================================
# HORMONAL PROFILE RESULT
# =====================================================

class HormonalProfileResult(models.Model):

    order_test = models.OneToOneField(
        OrderTest,
        on_delete=models.CASCADE,
        related_name='hormonal_profile'
    )

    # -------------------------------------------------
    # HORMONE RESULTS
    # -------------------------------------------------

    fsh = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    lh = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    prolactin = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    estradiol = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    progesterone = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    # -------------------------------------------------
    # MENSTRUAL CYCLE INFORMATION
    # -------------------------------------------------

    cycle_phase = models.CharField(
        max_length=30,
        blank=True,
        default="",
        help_text="e.g. Follicular, Luteal or Ovulation"
    )

    day_3 = models.BooleanField(default=False)

    day_21 = models.BooleanField(default=False)



    # -------------------------------------------------
    # COMMENT
    # -------------------------------------------------

    comment = models.TextField(
        blank=True,
        default=""
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Hormonal Profile - OrderTest {self.order_test.id}"


# =====================================================
# MALARIA PARASITE RESULT
# =====================================================

class MalariaParasiteResult(models.Model):

    order_test = models.OneToOneField(
        OrderTest,
        on_delete=models.CASCADE,
        related_name='malaria_parasite'
    )

    result = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Malaria Parasite - OrderTest {self.order_test.id}"


# =====================================================
# URINALYSIS RESULT
# =====================================================

class UrinalysisResult(models.Model):

    order_test = models.OneToOneField(
        OrderTest,
        on_delete=models.CASCADE,
        related_name='urinalysis'
    )

    # -------------------------------------------------
    # PHYSICAL EXAMINATION
    # -------------------------------------------------

    colour = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    appearance = models.CharField(
        max_length=100,
        blank=True,
        default=""
    )

    specific_gravity = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    ph = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    # -------------------------------------------------
    # CHEMICAL EXAMINATION
    # -------------------------------------------------

    protein = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    glucose = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    ketones = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    bilirubin = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    urobilinogen = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    blood = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    nitrite = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    leukocyte_esterase = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    def __str__(self):
        return f"Urinalysis - OrderTest {self.order_test.id}"
