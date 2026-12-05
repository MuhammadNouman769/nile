"""Read-only numbers for the dashboard. Cancelled orders never count as sales."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from apps.catalog.models import Product, ProductView
from apps.orders.models import Order, OrderItem
from apps.payments.models import METHODS, Expense, Payment

ZERO = Decimal("0")
REVENUE = ExpressionWrapper(F("quantity") * F("unit_price"), output_field=DecimalField(max_digits=14, decimal_places=2))


def _sum(qs, field="amount"):
    return qs.aggregate(t=Sum(field))["t"] or ZERO


def _items(f, orders):
    valid = orders.exclude(status="cancelled").values("pk")
    return OrderItem.objects.filter(order_id__in=valid, **f.item_q())


def _bars(pairs):
    top = max((v for _, v in pairs), default=0) or 1
    return [{"label": k, "value": v, "pct": max(0, round(float(v) / float(top) * 100, 1))} for k, v in pairs]


def kpis(f):
    orders = f.orders()
    valid = orders.exclude(status="cancelled")
    sales = _sum(_items(f, orders).annotate(r=REVENUE), "r") if f.item_level else _sum(valid, "total")
    paid = sum((o.paid_total for o in valid), ZERO)
    pending = sum((max(o.due, ZERO) for o in valid), ZERO)
    open_ids = valid.exclude(status="delivered").values("pk")
    advance = _sum(Payment.objects.filter(order_id__in=open_ids, kind="advance")
                   .exclude(reversal__isnull=False))
    expenses_qs = Expense.objects.filter(date__range=(f.start, f.end))
    if f.data.get("brand"):
        expenses_qs = expenses_qs.filter(brand=f.data["brand"])
    cash_in = _sum(Payment.objects.filter(paid_on__range=(f.start, f.end)))
    cash_out = _sum(Expense.objects.filter(date__range=(f.start, f.end)))
    return {"sales": sales, "orders": valid.count(), "paid": paid, "pending": pending, "advance": advance,
            "expenses": _sum(expenses_qs), "cash_in": cash_in, "cash_out": cash_out, "net_cash": cash_in - cash_out}


def brand_split(f):
    rows = dict(_items(f, f.orders()).values_list("product__brand").annotate(r=Sum(REVENUE)))
    return {"water": rows.get("water", ZERO), "honey": rows.get("honey", ZERO)}


def trend(f):
    """Daily revenue per brand as SVG polyline points (weekly buckets for long ranges)."""
    rows = (_items(f, f.orders()).annotate(day=TruncDate("order__placed_at"))
            .values_list("day", "product__brand").annotate(r=Sum(REVENUE)))
    days = (f.end - f.start).days + 1
    step = 1 if days <= 45 else (7 if days <= 400 else 30)
    size = (days + step - 1) // step
    series = {"water": [0.0] * size, "honey": [0.0] * size}
    for day, brand, revenue in rows:
        series[brand][(day - f.start).days // step] += float(revenue)
    top = max(series["water"] + series["honey"] + [1])

    def points(values):
        gap = 560 / max(size - 1, 1)
        return " ".join(f"{30 + i * gap:.1f},{190 - v / top * 165:.1f}" for i, v in enumerate(values))
    return {"water": points(series["water"]), "honey": points(series["honey"]), "max": round(top),
            "unit": {1: "day", 7: "week", 30: "30 days"}[step], "start": f.start, "end": f.end}


def city_sales(f):
    if f.item_level:
        rows = _items(f, f.orders()).values_list("order__city__name").annotate(r=Sum(REVENUE))
    else:
        rows = f.orders().exclude(status="cancelled").order_by().values_list("city__name").annotate(r=Sum("total"))
    return _bars(sorted(rows, key=lambda r: -r[1]))


def top_products(f, days=None):
    orders = f.orders()
    if days:
        orders = orders.filter(placed_at__date__gt=f.end - timedelta(days=days))
    rows = (_items(f, orders).values("product__name", "product__brand")
            .annotate(units=Sum("quantity"), revenue=Sum(REVENUE)).order_by("-units"))
    return list(rows[:6])


def city_product_matrix(f, day):
    orders = f.orders(dated=False).filter(placed_at__date=day)
    rows = _items(f, orders).values_list("product__name", "order__city__name").annotate(u=Sum("quantity"))
    cells, cities = defaultdict(dict), set()
    for product, city, units in rows:
        cells[product][city] = units
        cities.add(city)
    cities = sorted(cities)
    table = [{"product": p, "cells": [c.get(city, 0) for city in cities], "total": sum(c.values())} for p, c in sorted(cells.items())]
    return {"cities": cities, "rows": table}


def status_breakdown(f):
    colors = {"pending": "#b45309", "completed": "#38bdf8", "delivered": "#166534", "cancelled": "#94a3b8"}
    statuses = list(f.orders().values_list("status", flat=True))
    total, start, stops, legend = len(statuses) or 1, 0, [], []
    for key, label in Order.Status.choices:
        count = statuses.count(key)
        end = start + count / total * 100
        stops.append(f"{colors[key]} {start:.2f}% {end:.2f}%")
        legend.append({"label": label, "count": count, "color": colors[key]})
        start = end
    return {"gradient": ", ".join(stops) if statuses else "#e2e8f0 0% 100%", "legend": legend}


def money_in_by_method(f):
    rows = dict(Payment.objects.filter(paid_on__range=(f.start, f.end)).order_by().values_list("method").annotate(t=Sum("amount")))
    return _bars([(label, rows.get(key, ZERO)) for key, label in METHODS])


def money_out_by_category(f):
    rows = Expense.objects.filter(date__range=(f.start, f.end)).order_by().values_list("category").annotate(t=Sum("amount"))
    names = dict(Expense.CATEGORIES)
    return _bars(sorted(((names[k], v) for k, v in rows), key=lambda r: -r[1]))


def dues(orders):
    today = timezone.localdate()
    result = []
    for o in orders.exclude(status="cancelled").filter(due__gt=0).select_related("customer", "city").order_by("placed_at"):
        o.age = (today - timezone.localtime(o.placed_at).date()).days
        result.append(o)
    return result


def low_stock():
    return Product.objects.filter(is_active=True, stock__lte=F("reorder_level")).order_by("stock")


def analytics(f):
    """Sales, margin, views and customer mix for the chosen period and filters."""
    items = list(_items(f, f.orders()).select_related("product", "order__customer"))
    sales = sum((i.line_total for i in items), ZERO)
    cost = sum((i.unit_cost * i.quantity for i in items), ZERO)
    count = len({i.order_id for i in items})

    def blank(product):
        return {"product": product, "units": 0, "sales": ZERO, "margin": ZERO, "orders": set(), "views": 0}
    per, types, months, repeat = {}, defaultdict(lambda: ZERO), defaultdict(lambda: ZERO), defaultdict(set)
    for i in items:
        revenue = i.line_total
        row = per.setdefault(i.product_id, blank(i.product))
        row["units"] += i.quantity
        row["sales"] += revenue
        row["margin"] += revenue - i.unit_cost * i.quantity
        row["orders"].add(i.order_id)
        types[i.order.customer.get_customer_type_display()] += revenue
        months[timezone.localtime(i.order.placed_at).date().replace(day=1)] += revenue
        repeat[i.order.customer_id].add(i.order_id)
    views = ProductView.objects.filter(day__range=(f.start, f.end), **f.item_q())
    seen = dict(views.order_by().values_list("product").annotate(n=Sum("count")))
    for p in Product.objects.filter(pk__in=set(seen) - set(per)):
        per[p.pk] = blank(p)
    for pk, row in per.items():
        row["views"], row["orders"] = seen.get(pk, 0), len(row["orders"])
    expenses = Expense.objects.filter(date__range=(f.start, f.end))
    return {
        "sales": sales, "cost": cost, "margin": sales - cost, "margin_pct": round((sales - cost) / sales * 100, 1) if sales else 0,
        "order_count": count, "average": sales / count if count else 0, "views": sum(seen.values()),
        "customers": len(repeat), "repeat": sum(1 for v in repeat.values() if len(v) > 1),
        "units": sum(i.quantity for i in items), "litres": sum((i.product.litres * i.quantity for i in items), ZERO),
        "rows": sorted(per.values(), key=lambda r: (-r["sales"], -r["views"])),
        "by_type": _bars(sorted(types.items(), key=lambda r: -r[1])),
        "by_month": _bars([(m.strftime("%b %Y"), v) for m, v in sorted(months.items())]),
        "by_views": _bars(sorted(((r["product"].name, r["views"]) for r in per.values()), key=lambda r: -r[1])[:8]),
        "expenses": _sum(expenses), "expense_bars": money_out_by_category(f),
        "cash_in": _sum(Payment.objects.filter(paid_on__range=(f.start, f.end))),
    }
