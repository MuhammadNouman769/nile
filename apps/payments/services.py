from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from apps.orders.models import Order
from .models import Expense, Payment


@transaction.atomic
def record_payment(order_id, amount, method, kind, user=None, reference="", paid_on=None):
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == "cancelled":
        raise ValidationError("A cancelled order cannot take payments.")
    if amount <= 0:
        raise ValidationError("Amount must be more than zero.")
    if amount > order.balance:
        raise ValidationError(f"Amount is more than the pending balance (Rs {order.balance:,.0f}).")
    if kind == "reversal":
        raise ValidationError("Use the reverse button for reversals.")
    return Payment.objects.create(order=order, amount=amount, method=method, kind=kind, recorded_by=user,
                                  reference=reference, paid_on=paid_on or timezone.localdate())


@transaction.atomic
def reverse_payment(payment_id, user=None):
    p = Payment.objects.select_for_update().get(pk=payment_id)
    if p.reverses_id or Payment.objects.filter(reverses=p).exists():
        raise ValidationError("This entry cannot be reversed again.")
    return Payment.objects.create(order=p.order, amount=-p.amount, method=p.method, kind="reversal",
                                  reverses=p, recorded_by=user, reference=f"Reversal of #{p.pk}")


@transaction.atomic
def reverse_expense(expense_id, user=None):
    e = Expense.objects.select_for_update().get(pk=expense_id)
    if e.reverses_id or Expense.objects.filter(reverses=e).exists():
        raise ValidationError("This entry cannot be reversed again.")
    return Expense.objects.create(category=e.category, brand=e.brand, vendor=e.vendor, amount=-e.amount,
                                  method=e.method, note=f"Reversal of #{e.pk}", reverses=e, recorded_by=user)
