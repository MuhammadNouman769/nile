import logging
from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse
from .models import Campaign, Subscriber

log = logging.getLogger(__name__)


def send_confirmation(sub):
    link = settings.SITE_URL + reverse("subscribers:confirm", args=[sub.token])
    send_mail("Confirm your Nile Beverages & Foods subscription",
              f"Open this link and press Confirm to get new deals and products:\n{link}\n\nIf this was not you, ignore this email.",
              None, [sub.email])


def send_campaign(subject, body):
    """Sends one email per person so addresses stay private. Move to a task queue for large lists."""
    sent = failed = 0
    for sub in Subscriber.objects.filter(confirmed=True, unsubscribed=False):
        link = settings.SITE_URL + reverse("subscribers:unsubscribe", args=[sub.token])
        try:
            send_mail(subject, f"{body}\n\nUnsubscribe: {link}", None, [sub.email])
            sent += 1
        except Exception:
            log.exception("Newsletter send failed for subscriber %s", sub.pk)
            failed += 1
    return Campaign.objects.create(subject=subject, body=body, sent_count=sent, failed_count=failed)
