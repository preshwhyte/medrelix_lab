
# ==========================================
# DJANGO IMPORTS
# ==========================================
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model
import datetime
from django.db.models import Q


from .models import (
    InventoryItem,
    InventoryTransaction,
    Patient,
    Payment,
    Test,
    TestCategory,
    User,
   
)


from django.forms import inlineformset_factory

from .models import TestInventoryRequirement

User = get_user_model()
# ==========================================
# AUTH FORMS
# ==========================================
class LoginForm(forms.Form):
    username = forms.CharField()
    password = forms.CharField(widget=forms.PasswordInput)


class StaffRegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ['username', 'email', 'role', 'password1', 'password2']


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['username', 'email']

# ==========================================
# ADMIN FORMS
# ==========================================
class AdminUserEditForm(forms.ModelForm):

    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput,
        help_text="Leave blank to keep current password."
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "is_active",
            "password"
        ]

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")

        if password:
            user.set_password(password)

        if commit:
            user.save()

        return user


class AdminResetPasswordForm(forms.Form):
    new_password = forms.CharField(
        widget=forms.PasswordInput,
        label="New Password"
    )

    confirm_password = forms.CharField(
        widget=forms.PasswordInput,
        label="Confirm Password"
    )

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("new_password")
        password2 = cleaned_data.get("confirm_password")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords do not match.")

        return cleaned_data


# ==========================================
# PATIENT & TEST FORMS
# ==========================================
class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = [
            'first_name',
            'middle_name',
            'last_name',
            'email',
            'date_of_birth',
            'gender',
            'marital_status',
            'nationality',
            'state',
            'lga',
            'religion',
            'phone',
            'address'
        ]

        widgets = {
            'date_of_birth': forms.DateInput(
                attrs={
                    'type': 'date',
                    'class': 'form-control'
                }
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['date_of_birth'].widget.attrs['max'] = datetime.date.today()
        self.fields['date_of_birth'].required = False


class TestCategoryForm(forms.ModelForm):
    class Meta:
        model = TestCategory
        fields = ['name']


# class TestForm(forms.ModelForm):

#     class Meta:
#         model = Test
#         fields = [
#             'category',
#             'name',
#             'test_type',
#             'parent_panel',
#             'price',
#             'unit',
#             'reference_range',
#             'sample_type',
#             'turnaround_time',
#             'is_active'
#         ]

#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)

#         self.fields['parent_panel'].queryset = Test.objects.filter(
#             test_type='panel'
#         )

#         self.fields['parent_panel'].required = False

#         if self.data.get('test_type') == 'panel':
#             self.fields['parent_panel'].widget.attrs['style'] = 'display:none;'

#         elif self.instance.pk and self.instance.test_type == 'panel':
#             self.fields['parent_panel'].widget.attrs['style'] = 'display:none;'

#     def clean(self):
#         cleaned_data = super().clean()
#         test_type = cleaned_data.get("test_type")
#         parent_panel = cleaned_data.get("parent_panel")

#         if test_type == "panel":
#             cleaned_data["parent_panel"] = None

#         if parent_panel:
#             cleaned_data["test_type"] = "single"

#         return cleaned_data

from django import forms
from django.db.models import Q
from .models import Test


class TestForm(forms.ModelForm):

    components = forms.ModelMultipleChoiceField(
        queryset=Test.objects.none(),
        required=False,
        widget=forms.SelectMultiple(attrs={
            "class": "form-select",
            "id": "id_components",
            "size": "7",
        }),
        help_text=(
            "Select the individual tests that belong to this panel. "
            "The panel price will be charged once."
        ),
        label="Tests Inside This Panel",
    )

    class Meta:
        model = Test
        fields = [
            "category",
            "name",
            "test_type",
            "parent_panel",
            "price",
            "unit",
            "reference_range",
            "sample_type",
            "turnaround_time",
            "is_active",
        ]
        widgets = {
            "category": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter test or panel name",
            }),
            "test_type": forms.Select(attrs={
                "class": "form-select",
                "id": "id_test_type",
            }),
            "parent_panel": forms.Select(attrs={"class": "form-select"}),
            "price": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
                "placeholder": "Optional",
            }),
            "unit": forms.TextInput(attrs={"class": "form-control"}),
            "reference_range": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "sample_type": forms.Select(attrs={"class": "form-select"}),
            "turnaround_time": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

        
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # =========================
        # AVAILABLE PANEL COMPONENTS
        # =========================
        if self.instance.pk:
            # Editing an existing test: allow unassigned tests
            # and components already assigned to this panel.
            available_components = Test.objects.filter(
                test_type="single"
            ).filter(
                Q(parent_panel__isnull=True) |
                Q(parent_panel=self.instance)
            )
        else:
            # Creating a new test: only show unassigned components.
            # Never filter by an unsaved model instance.
            available_components = Test.objects.filter(
                test_type="single",
                parent_panel__isnull=True
            )

        self.fields["components"].queryset = (
            available_components.order_by("name")
        )

        # =========================
        # EXISTING PANEL COMPONENTS
        # =========================
        if self.instance.pk and self.instance.test_type == "panel":
            self.fields["components"].initial = (
                self.instance.components.all()
            )

        # =========================
        # PARENT PANEL FIELD
        # =========================
        panels = Test.objects.filter(test_type="panel")

        if self.instance.pk:
            panels = panels.exclude(pk=self.instance.pk)

        self.fields["parent_panel"].queryset = panels
        self.fields["parent_panel"].required = False
        self.fields["price"].required = False


    def clean(self):
        cleaned_data = super().clean()

        test_type = cleaned_data.get("test_type")
        parent_panel = cleaned_data.get("parent_panel")
        components = cleaned_data.get("components")

        if test_type == "panel":
            cleaned_data["parent_panel"] = None

        elif parent_panel:
            # A component is a single test, not another panel.
            if parent_panel.test_type != "panel":
                self.add_error(
                    "parent_panel",
                    "The parent must be a panel test."
                )

        if test_type == "single" and components:
            self.add_error(
                "components",
                "Components can only be selected when creating a panel."
            )

        return cleaned_data




class TestOrderForm(forms.Form):

    tests = forms.MultipleChoiceField(
        required=True,
        widget=forms.SelectMultiple(
            attrs={
                "class": "form-control searchable-tests",
                "id": "id_tests"
            }
        )
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        grouped_choices = []

        categories = TestCategory.objects.prefetch_related("tests")

        for category in categories:
            tests = category.tests.all()

            if tests.exists():
                grouped_choices.append((
                    category.name,
                    [
                        (
                            str(test.id),  # MUST be string
                            f"{test.name} — ₦{test.price}"
                        )
                        for test in tests
                    ]
                ))

        self.fields["tests"].choices = grouped_choices


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ['amount', 'payment_method']


# ==========================================
# INVENTORY & PAYMENT FORMS
# ==========================================

class InventoryForm(forms.ModelForm):

    class Meta:
        model = InventoryItem

        # MODIFIED: Explicitly specify fields users can enter.
        fields = [
            "name",
            "quantity",
            "unit",
            "minimum_threshold",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter inventory item name"
            }),

            "quantity": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0"
            }),

            "unit": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Bottles, Packs, Litres"
            }),

            "minimum_threshold": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0"
            }),
        }




class InventoryTransactionForm(forms.ModelForm):

    class Meta:
        model = InventoryTransaction

        # MODIFIED: Added item so users can select
        # the existing inventory item receiving stock.
        fields = ["item", "transaction_type", "quantity"]

        widgets = {
            "item": forms.Select(attrs={
                "class": "form-select"
            }),

            "transaction_type": forms.Select(attrs={
                "class": "form-select"
            }),

            "quantity": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0.01",
                "placeholder": "Enter quantity received"
            }),
        }

    # NEW: Restrict this dashboard form to Stock In.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["transaction_type"].choices = [
            ("in", "Stock In")
        ]

        self.fields["transaction_type"].initial = "in"
        self.fields["transaction_type"].widget = forms.HiddenInput()





class TestInventoryRequirementForm(forms.ModelForm):
    class Meta:
        model = TestInventoryRequirement
        fields = ["inventory_item", "quantity_required"]

        widgets = {
            "inventory_item": forms.Select(attrs={
                "class": "form-select"
            }),
            "quantity_required": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.001",
                "min": "0.001",
                "placeholder": "Enter quantity required"
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["inventory_item"].queryset = (
            InventoryItem.objects.all().order_by("name")
        )

        self.fields["inventory_item"].empty_label = "Select inventory item"


TestInventoryRequirementFormSet = inlineformset_factory(
    Test,
    TestInventoryRequirement,
    form=TestInventoryRequirementForm,
    fields=["inventory_item", "quantity_required"],
    extra=1,
    can_delete=True
)


