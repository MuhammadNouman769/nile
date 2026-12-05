import logging
from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from .models import Subscriber
from .services import send_confirmation

log = logging.getLogger(__name__)


def subscribe(request):
    if request.method == "POST":
        try:
            email = forms.EmailField().clean(request.POST.get("email", "")).lower()
        except forms.ValidationError:
            messages.error(request, "Enter a valid email address.")
            return redirect("subscribers:subscribe")
        sub, _ = Subscriber.objects.get_or_create(email=email)
        if not sub.confirmed or sub.unsubscribed:
            try:
                send_confirmation(sub)
            except Exception:
                log.exception("Confirmation email failed")
                messages.error(request, "We could not send the email. Please try later.")
                return redirect("subscribers:subscribe")
        # Same answer for new and existing addresses.
        messages.success(request, "Please check your email to confirm your subscription.")
        return redirect("subscribers:subscribe")
    return render(request, "subscribers/subscribe.html")


def _toggle(request, token, subscribe_flag):
    sub = get_object_or_404(Subscriber, token=token)
    done = False
    if request.method == "POST":  # a GET (e.g. an email link scanner) changes nothing
        if subscribe_flag:
            sub.confirmed, sub.unsubscribed = True, False
        else:
            sub.unsubscribed = True
        sub.save(update_fields=["confirmed", "unsubscribed"])
        done = True
    return render(request, "subscribers/action.html", {"confirming": subscribe_flag, "done": done})


def confirm(request, token):
    return _toggle(request, token, True)


def unsubscribe(request, token):
    return _toggle(request, token, False)
