from django.conf import settings
from django.db import models
from django.utils import timezone
from apps.orders.models import Order

METHODS = [("cash", "Cash"), ("bank", "Bank transfer"), ("online", "Online")]


class Payment(models.Model):
    """Money received. Never edited or deleted: mistakes get a negative reversal entry."""
    KINDS = [("advance", "Advance"), ("partial", "Instalment"), ("full", "Full / final"), ("reversal", "Reversal")]
    order = models.ForeignKey(Order, related_name="payments", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS)
    kind = models.CharField(max_length=10, choices=KINDS)
    paid_on = models.DateField(default=timezone.localdate, db_index=True)
    reference = models.CharField(max_length=100, blank=True)
    reverses = models.OneToOneField("self", null=True, blank=True, related_name="reversal", on_delete=models.PROTECT)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_on", "-id"]


class Expense(models.Model):
    """Money paid out. Corrected by reversal, like Payment."""
    CATEGORIES = [("packaging", "Bottles & packaging"), ("salaries", "Salaries"), ("electricity", "Electricity"),
                  ("delivery", "Delivery & fuel"), ("maintenance", "Filters & maintenance"),
                  ("honey_stock", "Honey purchase"), ("marketing", "Marketing"), ("other", "Other")]
    SCOPES = [("water", "Water"), ("honey", "Honey"), ("shared", "Shared")]
    date = models.DateField(default=timezone.localdate, db_index=True)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    brand = models.CharField(max_length=10, choices=SCOPES, default="shared")
    vendor = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS)
    note = models.CharField(max_length=200, blank=True)
    receipt = models.ImageField(upload_to="uploads/receipts/", blank=True)
    reverses = models.OneToOneField("self", null=True, blank=True, related_name="reversal", on_delete=models.PROTECT)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-date", "-id"]
