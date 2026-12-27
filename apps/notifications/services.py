import logging
import threading

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.mail import send_mail
from django.db import transaction

from .models import Notification
from .serializers import NotificationSerializer


logger = logging.getLogger(__name__)


def send_email_notification(notification):
    """
    Send email notification asynchronously.

    Must be called after ``transaction.on_commit`` has fired (or after the
    transaction is known to be committed).  If the user has no e‑mail address
    (no ``CitizenProfile`` or empty ``email``) the function returns immediately
    without raising.

    On any exception the error is logged but the failure does **not** propagate
    – the caller (and thus the HTTP request) is unaffected.
    """
    user = notification.user
    try:
        profile = user.citizen_profile
    except Exception:
        # User does not have a CitizenProfile – nothing to do.
        logger.info(
            'No citizen profile for user_id=%s, skipping email', user.pk,
        )
        return

    email = profile.email
    if not email:
        logger.info(
            'No email for user_id=%s, skipping email', user.pk,
        )
        return

    def _send():
        try:
            ticket = notification.ticket
            ticket_number = ticket.number if ticket else 'inconnu'
            service_name = (
                ticket.institution.name if ticket and ticket.institution else 'inconnu'
            )

            # Determine the short situation string from the notification kind.
            kind = notification.kind
            if kind == Notification.Kind.TURN:
                situation = "C'est votre tour"
            elif kind == Notification.Kind.ONE_BEFORE:
                situation = "Il reste une personne avant vous"
            else:
                situation = notification.message

            subject = 'SmartQueue: Notification'
            message = (
                f"{situation} à {service_name}. "
                f"Votre numéro de ticket est {ticket_number}."
            )

            send_mail(
                subject=subject,
                message=message,
                from_email=None,  # uses DEFAULT_FROM_EMAIL from settings
                recipient_list=[email],
                fail_silently=False,
            )
            logger.info('Email sent to user_id=%s', user.pk)
        except Exception as exc:
            # Never raise – the WebSocket broadcast and the queue must remain
            # functional even if the e‑mail cannot be sent.
            logger.error(
                'Failed to send email to user_id=%s: %s',
                user.pk,
                str(exc),
            )

    # Fire-and-forget thread – does not block the transaction or the WebSocket.
    thread = threading.Thread(target=_send, daemon=True)
    thread.start()


def broadcast_notification(notification):
    """Send a persisted notification to the user's active WebSocket sessions."""
    payload = NotificationSerializer(notification).data
    group_name = f'notifications_user_{notification.user_id}'

    def send():
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            group_name, {'type': 'notification.message', 'notification': payload},
        )
        logger.info(
            'WebSocket notification broadcast: user_id=%s notification_id=%s kind=%s',
            notification.user_id,
            notification.pk,
            notification.kind,
        )
        # Asynchronously send the e‑mail after the WebSocket message has been
        # queued.  The transaction.on_commit guarantee ensures the notification
        # record exists before we try to read its fields.
        send_email_notification(notification)

    transaction.on_commit(send)