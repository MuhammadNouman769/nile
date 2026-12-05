from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from apps.catalog.models import Bundle, Product
from apps.pages.models import SiteSettings
from .cart import Cart
from .forms import CheckoutForm
from .models import Order
from .services import cart_problems, create_order


def _int(value, default=1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _totals(lines):
    site = SiteSettings.load()
    subtotal = sum(l["total"] for l in lines)
    fee = site.delivery_for(subtotal) if lines else 0
    return {"lines": lines, "subtotal": subtotal, "fee": fee, "total": subtotal + fee,
            "units": sum(l["units"] for l in lines), "litres": sum(l["litres"] for l in lines),
            "saved": sum(l["saved"] for l in lines), "problems": cart_problems(lines)}


def cart_view(request):
    return render(request, "orders/cart.html", _totals(Cart(request).lines()))


def _next(request):
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return "orders:cart"


@require_POST
def cart_add(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    cart = Cart(request)
    if not product.sell_single:
        messages.error(request, f"{product.name} is sold in bundles. Choose a bundle.")
        return redirect(product)
    added = max(1, _int(request.POST.get("qty")))
    in_packs = cart.units_of(product.pk) - cart.qty(product.pk)
    # the first add is raised to the product minimum
    wanted = max(cart.qty(pk) + added, product.min_qty - in_packs)
    error = product.qty_error(wanted + in_packs)
    if error:
        messages.error(request, error)
    else:
        cart.set(product.pk, wanted)
        messages.success(request, f"{product.name} added. {wanted} in your cart.")
    return redirect(_next(request))


@require_POST
def bundle_add(request, pk):
    bundle = get_object_or_404(Bundle.objects.select_related("product"), pk=pk, is_active=True, product__is_active=True)
    cart = Cart(request)
    count = max(1, min(_int(request.POST.get("qty")), 999))
    total = cart.units_of(bundle.product_id) + bundle.bottles * count
    error = bundle.product.qty_error(max(total, bundle.product.min_qty))
    if error:
        messages.error(request, error)
    else:
        cart.set(f"b{bundle.pk}", cart.qty(f"b{bundle.pk}") + count)
        messages.success(request, f"{bundle.product.name}, {bundle.name} added to your cart.")
    return redirect(_next(request))


@require_POST
def bulk_add(request):
    """Water order builder. qty_<product id> = single bottles, bundle_<bundle id> = bundles."""
    chosen, units, products = {}, {}, {}
    for product in Product.objects.filter(is_active=True, brand="water").prefetch_related("bundles"):
        rows = [(f"b{b.pk}", max(0, _int(request.POST.get(f"bundle_{b.pk}"), 0)), b.bottles) for b in product.active_bundles]
        if product.sell_single:
            rows.append((str(product.pk), max(0, _int(request.POST.get(f"qty_{product.pk}"), 0)), 1))
        for key, count, size in rows:
            if count:
                chosen[key] = count
                units[product.pk] = units.get(product.pk, 0) + count * size
                products[product.pk] = product
    errors = [e for pk, n in units.items() if (e := products[pk].qty_error(n))]
    if not chosen:
        errors.append("Choose how many bundles or bottles you need.")
    if errors:  # all or nothing
        for error in errors:
            messages.error(request, error)
        return redirect(_next(request))
    cart = Cart(request)
    for pk, product in products.items():  # the builder states the amount wanted for these products
        cart.set(pk, 0)
        for b in product.bundles.all():
            cart.set(f"b{b.pk}", 0)
    for key, count in chosen.items():
        cart.set(key, count)
    schedule = request.POST.get("schedule", "once")
    request.session["schedule"] = schedule if schedule in ("once", "daily", "weekly", "monthly") else "once"
    messages.success(request, f"{sum(units.values())} bottles are in your cart.")
    return redirect("orders:cart")


@require_POST
def cart_update(request, key):
    qty = _int(request.POST.get("qty"), 0)
    cart = Cart(request)
    if qty > 0:
        if key.startswith("b"):
            bundle = get_object_or_404(Bundle.objects.select_related("product"), pk=key[1:], is_active=True, product__is_active=True)
            product, size = bundle.product, bundle.bottles
        else:
            product, size = get_object_or_404(Product, pk=key, is_active=True, sell_single=True), 1
        others = cart.units_of(product.pk) - cart.qty(key) * size
        error = product.qty_error(others + qty * size)
        if error:
            messages.error(request, error)
            return redirect("orders:cart")
    cart.set(key, qty)
    return redirect("orders:cart")


def checkout(request):
    cart = Cart(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, "Your cart is empty.")
        return redirect("orders:cart")
    totals = _totals(lines)
    if totals["problems"] and request.method != "POST":
        return redirect("orders:cart")
    form = CheckoutForm(request.POST or None, initial={"schedule": request.session.get("schedule", "once")})
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        data["schedule"] = data["schedule"] or "once"
        try:
            order = create_order(**data, quantities=cart.singles(), bundles=cart.bundles(), enforce_limits=True)
        except ValidationError as e:
            form.add_error(None, e)
        else:
            cart.clear()
            request.session.pop("schedule", None)
            request.session["last_order"] = order.pk
            return redirect("orders:success")
    return render(request, "checkout/checkout.html", {"form": form, **totals})


def _my_order(request):
    # Only the visitor who placed the order can see it.
    return get_object_or_404(Order.objects.select_related("customer", "city"), pk=request.session.get("last_order"))


def success(request):
    return render(request, "checkout/success.html", {"order": _my_order(request)})


def bill(request):
    return render(request, "dashboard/orders/invoice.html", {
        "order": _my_order(request), "thermal": request.GET.get("size") == "80", "public": True})
