from decimal import Decimal
from django.db.models import Sum
from apps.pages.models import SiteSettings
from .models import Expense, Payment


def _total(qs):
    return qs.aggregate(t=Sum("amount"))["t"] or Decimal("0")


def build_ledger(start, end):
    """Cash book (all methods). Built from payments and expenses, never typed by hand."""
    opening = (SiteSettings.load().opening_cash
               + _total(Payment.objects.filter(paid_on__lt=start))
               - _total(Expense.objects.filter(date__lt=start)))
    rows = []
    for p in Payment.objects.filter(paid_on__range=(start, end)).select_related("order__customer"):
        detail = f"{p.order.number} · {p.order.customer.name} · {p.get_kind_display()}"
        rows.append((p.paid_on, 0, p.pk, detail, p.get_method_display(), p.amount))
    for e in Expense.objects.filter(date__range=(start, end)):
        detail = f"{e.get_category_display()} · {e.vendor}" + (f" · {e.note}" if e.reverses_id else "")
        rows.append((e.date, 1, e.pk, detail, e.get_method_display(), -e.amount))
    rows.sort(key=lambda r: r[:3])
    balance, entries, total_in, total_out = opening, [], Decimal("0"), Decimal("0")
    for date, is_expense, _, detail, method, signed in rows:
        balance += signed
        cash_in = None if is_expense else signed
        cash_out = -signed if is_expense else None
        total_in += cash_in or 0
        total_out += cash_out or 0
        entries.append({"date": date, "detail": detail, "method": method,
                        "cash_in": cash_in, "cash_out": cash_out, "balance": balance})
    return {"opening": opening, "entries": entries, "total_in": total_in,
            "total_out": total_out, "closing": balance}
