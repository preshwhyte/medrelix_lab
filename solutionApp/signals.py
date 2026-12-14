
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import (
    InventoryItem,
    InventoryTransaction,
    InventoryNotification,
)

User = get_user_model()


def check_inventory_stock(item, using="default"):

    """
    Checks stock levels and generates alerts
    when inventory reaches its minimum threshold.
    """

    item.refresh_from_db(using=using)

    # ==========================================
    # STOCK IS ABOVE MINIMUM THRESHOLD
    # ==========================================
    if item.quantity > item.minimum_threshold:

        if item.low_stock_alert_active:

            InventoryItem.objects.using(using).filter(
                pk=item.pk
            ).update(
                low_stock_alert_active=False
            )

        return

    # ==========================================
    # PREVENT DUPLICATE ALERTS
    # ==========================================
    if item.low_stock_alert_active:
        return

    # ==========================================
    # ACTIVATE LOW STOCK ALERT
    # ==========================================
    InventoryItem.objects.using(using).filter(
        pk=item.pk
    ).update(
        low_stock_alert_active=True
    )

    # ==========================================
    # GET ADMINISTRATORS AND ACCOUNTANTS
    # ==========================================
    recipients = User.objects.filter(
        role__in=["admin", "accountant"],
        is_active=True
    )

    # ==========================================
    # CUSTOM NOTIFICATION
    # ==========================================
    title = f"Low Stock Alert: {item.name}"

    message = (
        f"URGENT INVENTORY ALERT\n\n"
        f"Inventory Item: {item.name}\n"
        f"Available Quantity: {item.quantity} {item.unit}\n"
        f"Minimum Stock Threshold: "
        f"{item.minimum_threshold} {item.unit}\n\n"
        f"This item has reached or fallen below its "
        f"minimum stock threshold.\n"
        f"Please arrange for stock replenishment."
    )

    for user in recipients:

        InventoryNotification.objects.using(using).create(
            recipient=user,
            item=item,
            title=title,
            message=message
        )

    # ==========================================
    # EMAIL NOTIFICATION
    # ==========================================
    email_list = list(
        recipients.exclude(
            email__isnull=True
        ).exclude(
            email=""
        ).values_list(
            "email",
            flat=True
        ).distinct()
    )

    if email_list:

        subject = f"LOW STOCK ALERT - {item.name}"

        email_message = f"""
Dear Administrator / Accountant,

The inventory monitoring system at SOLUTION MEDICAL DIAGNOSTICS
has detected a low-stock item.

INVENTORY DETAILS

Item: {item.name}
Available Quantity: {item.quantity} {item.unit}
Minimum Threshold: {item.minimum_threshold} {item.unit}

ACTION REQUIRED:

Please arrange for replenishment of this item
to prevent interruption of laboratory services.

This notification was generated automatically
by the SOLUTION MEDICAL DIAGNOSTICS
Inventory Management System.

Regards,
SOLUTION MEDICAL DIAGNOSTICS
        """

        def send_inventory_email():

            send_mail(
                subject=subject,
                message=email_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=email_list,
                fail_silently=True
            )

        transaction.on_commit(send_inventory_email, using=using)


# ==========================================
# MONITOR INVENTORY ITEM CHANGES
# ==========================================
@receiver(post_save, sender=InventoryItem)
def inventory_item_stock_alert(sender, instance, using, **kwargs):

    check_inventory_stock(
        instance,
        using=using
    )


# ==========================================
# MONITOR STOCK TRANSACTIONS
# ==========================================
@receiver(post_save, sender=InventoryTransaction)
def inventory_transaction_stock_alert(sender, instance, using, **kwargs):

    check_inventory_stock(
        instance.item,
        using=using
    )
