from .models import InventoryNotification


def inventory_notification_count(request):

    # Only authenticated administrators and accountants
    if (
        request.user.is_authenticated
        and request.user.role in ["admin", "accountant"]
    ):

        unread_count = InventoryNotification.objects.filter(
            recipient=request.user,
            is_read=False
        ).count()

    else:
        unread_count = 0

    return {
        "unread_notification_count": unread_count
    }