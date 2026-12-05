from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from apps.catalog.models import Bundle, Product, StockMovement
from apps.pages.models import SiteSettings
from .models import Customer, Order, OrderItem

NEXT_STATUS = {
    "pending": ["completed", "cancelled"],
    "completed": ["delivered", "cancelled"],
    "delivered": [],
    "cancelled": [],
}


def price_lines(quantities, bundles):
    """quantities = {product_id: units}, bundles = {bundle_id: how many bundles}."""
    quantities = {int(k): int(v) for k, v in (quantities or {}).items() if int(v) > 0}
    bundles = {int(k): int(v) for k, v in (bundles or {}).items() if int(v) > 0}
    products = Product.objects.in_bulk(quantities)
    packs = Bundle.objects.select_related("product").in_bulk(bundles)
    if (any(pk not in products or not products[pk].is_active for pk in quantities)
            or any(pk not in packs or not packs[pk].is_active or not packs[pk].product.is_active for pk in bundles)):
        raise ValidationError("A product in your cart is no longer available.")
    lines = [{"product": products[pk], "bundle": None, "units": n, "total": products[pk].price * n,
              "unit_price": products[pk].price} for pk, n in quantities.items()]
    for pk, count in bundles.items():
        b = packs[pk]
        lines.append({"product": b.product, "bundle": b, "units": b.bottles * count, "total": b.price * count,
                      "unit_price": (b.price / b.bottles).quantize(Decimal("0.000001"))})
    return lines


def cart_problems(lines):
    """Website order rules; lines need product, bundle, units and total. Returns messages."""
    site = SiteSettings.load()
    units, products = {}, {}
    for line in lines:
        p = line["product"]
        products[p.pk] = p
        units[p.pk] = units.get(p.pk, 0) + line["units"]
    problems = [e for pk, n in units.items() if (e := products[pk].qty_error(n))]
    problems += [f"{l['product'].name} is sold in bundles only." for l in lines
                 if not l["bundle"] and not l["product"].sell_single]
    water = sum(n for pk, n in units.items() if products[pk].brand == "water")
    if site.min_water_bottles and 0 < water < site.min_water_bottles:
        problems.append(f"Minimum water order is {site.min_water_bottles} bottles. You have {water}.")
    subtotal = sum(l["total"] for l in lines)
    if lines and site.min_order_amount and subtotal < site.min_order_amount:
        problems.append(f"Minimum order is Rs {site.min_order_amount:,.0f} before delivery. Your items are Rs {subtotal:,.0f}.")
    return problems


@transaction.atomic
def create_order(*, name, phone, city, address, quantities=None, bundles=None, email="", method="cash",
                 notes="", customer_type=None, delivery_fee=None, placed_at=None,
                 enforce_limits=False, schedule="once", user=None):
    """Stock is reduced atomically."""
    lines = price_lines(quantities, bundles)
    if not lines:
        raise ValidationError("The order has no items.")
    if enforce_limits:  # website rules; staff phone orders may differ
        problems = cart_problems(lines)
        if problems:
            raise ValidationError(problems)
    customer, _ = Customer.objects.get_or_create(
        phone=phone, defaults={"name": name, "city": city, "address": address, "email": email,
                               "customer_type": customer_type or "retail"})
    # An existing customer is not overwritten by a public form; the order keeps its own delivery details.
    subtotal = sum(l["total"] for l in lines)
    fee = SiteSettings.load().delivery_for(subtotal) if delivery_fee is None else Decimal(delivery_fee)
    order = Order.objects.create(customer=customer, ship_name=name, city=city, address=address,
                                 preferred_method=method, notes=notes, delivery_fee=fee,
                                 delivery_schedule=schedule, placed_at=placed_at or timezone.now())
    total = fee
    for line in lines:
        product, units, bundle = line["product"], line["units"], line["bundle"]
        if not Product.objects.filter(pk=product.pk, stock__gte=units).update(stock=F("stock") - units):
            raise ValidationError(f"Not enough stock for {product.name}.")
        item = OrderItem.objects.create(order=order, product=product, quantity=units, unit_price=line["unit_price"],
                                        unit_cost=product.cost_price, bundle_name=bundle.name if bundle else "",
                                        pack_size=bundle.bottles if bundle else 0)
        StockMovement.log(product.pk, -units, "sale", order.number, user, at=order.placed_at)
        total += item.line_total
    order.total = total
    order.save(update_fields=["total"])
    return order


@transaction.atomic
def change_status(order_id, new_status):
    order = Order.objects.select_for_update().get(pk=order_id)
    if new_status not in NEXT_STATUS[order.status]:
        raise ValidationError(f"An order that is {order.status} cannot become {new_status}.")
    if new_status == "cancelled":
        if order.paid != 0:
            raise ValidationError("Reverse or refund the payments before cancelling this order.")
        for item in order.items.all():
            Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)
            StockMovement.log(item.product_id, item.quantity, "cancel", order.number)
    order.status = new_status
    order.save(update_fields=["status"])
    return order
