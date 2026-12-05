import csv
from urllib.parse import quote
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Max, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST
from apps.accounts.permissions import finance_required, is_finance, staff_required
from apps.banners.models import Banner
from apps.catalog.models import Bundle, Product, ProductImage, Review, StockMovement
from apps.orders.models import Customer, Order
from apps.orders.services import NEXT_STATUS, change_status, create_order
from apps.pages.models import ContactMessage, SiteSettings
from apps.payments.ledger import build_ledger
from apps.payments.models import Expense, Payment
from apps.payments.services import record_payment, reverse_expense, reverse_payment
from apps.subscribers.models import Campaign, Subscriber
from apps.subscribers.services import send_campaign
from apps.water.models import BulkQuote
from . import services
from .filters import Filters
from .forms import (BannerForm, BundleForm, CampaignForm, ExpenseForm, ManualOrderForm,
                    PaymentForm, ProductForm, SettingsForm, StockForm)


def _page(request, qs, per=25):
    return Paginator(qs, per).get_page(request.GET.get("page"))


def _query(request):
    q = request.GET.copy()
    q.pop("page", None)
    return q.urlencode()


def _render(request, template, ctx):
    return render(request, f"dashboard/{template}", {"finance": is_finance(request.user), "query": _query(request), **ctx})


def _csv(filename, header, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        # Stop spreadsheet programs from running typed text as a formula.
        writer.writerow([("'" + v) if isinstance(v, str) and v[:1] in "=+-@\t\r" else v for v in row])
    return response


@staff_required
def overview(request):
    f = Filters(request)
    try:
        day = parse_date(request.GET.get("day", "")) or f.end
    except ValueError:  # a well-formed but impossible date
        day = f.end
    ctx = {"f": f, "trend": services.trend(f), "split": services.brand_split(f), "cities": services.city_sales(f),
           "top_today": services.top_products(f, 1), "top_week": services.top_products(f, 7),
           "matrix": services.city_product_matrix(f, day), "day": day,
           "status": services.status_breakdown(f), "low": services.low_stock(),
           "new_quotes": BulkQuote.objects.filter(handled=False).count()}
    if is_finance(request.user):
        due_orders = services.dues(f.orders(dated=False))
        ctx.update(k=services.kpis(f), money_in=services.money_in_by_method(f),
                   money_out=services.money_out_by_category(f), dues=due_orders[:6],
                   dues_total=sum(o.due for o in due_orders))
    else:
        ctx["order_count"] = f.orders().count()
    return _render(request, "overview.html", ctx)


@staff_required
def orders(request):
    f = Filters(request)
    qs = f.orders().select_related("customer", "city")
    if request.GET.get("export") == "csv":
        money = is_finance(request.user)
        header = ["Order", "Date", "Customer", "Phone", "City", "Status", "Total"] + (["Paid", "Due"] if money else [])
        return _csv("orders.csv", header,
                    ([o.number, timezone.localtime(o.placed_at).date(), o.customer.name, o.customer.phone, o.city.name,
                      o.status, o.total] + ([o.paid_total, 0 if o.status == "cancelled" else o.due] if money else [])
                     for o in qs))
    return _render(request, "orders/list.html", {"f": f, "page": _page(request, qs)})


@staff_required
def order_new(request):
    form = ManualOrderForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            order = create_order(name=d["name"], phone=d["phone"], city=d["city"], address=d["address"],
                                 customer_type=d["customer_type"], notes=d["notes"], quantities=form.quantities(), bundles=form.bundles(),
                                 schedule=d["schedule"] or "once", user=request.user)
        except ValidationError as e:
            form.add_error(None, e)
        else:
            messages.success(request, f"{order.number} created.")
            return redirect("dashboard:order", order.pk)
    return _render(request, "form.html", {"form": form, "title": "New phone / walk-in order", "button": "Create order"})


@staff_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.select_related("customer", "city"), pk=pk)
    payments = list(order.payments.select_related("reversal"))
    return _render(request, "orders/detail.html", {
        "order": order, "payments": payments, "next_status": NEXT_STATUS[order.status],
        "payment_form": PaymentForm(initial={"amount": max(order.balance, 0), "method": order.preferred_method})})


@staff_required
@require_POST
def order_update(request, pk):
    order = get_object_or_404(Order, pk=pk)
    try:
        if request.POST.get("action") == "assign":
            order.assigned_to = request.POST.get("assigned_to", "")[:80]
            order.save(update_fields=["assigned_to"])
            messages.success(request, "Rider saved.")
        else:
            change_status(pk, request.POST.get("status"))
            messages.success(request, "Status updated.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("dashboard:order", pk)


@finance_required
@require_POST
def payment_add(request, pk):
    get_object_or_404(Order, pk=pk)
    form = PaymentForm(request.POST)
    if form.is_valid():
        try:
            record_payment(pk, user=request.user, **form.cleaned_data)
            messages.success(request, "Payment recorded.")
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
    else:
        messages.error(request, "Check the payment amount.")
    return redirect("dashboard:order", pk)


@finance_required
@require_POST
def payment_reverse(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    try:
        reverse_payment(pk, request.user)
        messages.success(request, "Reversal entry added.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("dashboard:order", payment.order_id)


@finance_required
def invoice(request, pk):
    order = get_object_or_404(Order.objects.select_related("customer", "city"), pk=pk)
    return render(request, "dashboard/orders/invoice.html", {"order": order, "thermal": request.GET.get("size") == "80"})


@finance_required
def payments(request):
    f = Filters(request)
    due_orders = services.dues(f.orders(dated=False))
    open_ids = f.orders(dated=False).exclude(status__in=["delivered", "cancelled"]).values("pk")
    advances = (Payment.objects.filter(order_id__in=open_ids, kind="advance", reversal__isnull=True)
                .select_related("order__customer"))
    history = Payment.objects.filter(paid_on__range=(f.start, f.end)).select_related("order__customer")
    if f.data.get("method"):
        history = history.filter(method=f.data["method"])
    return _render(request, "payments/list.html", {"f": f, "dues": due_orders, "dues_total": sum(o.due for o in due_orders),
                                                   "advances": advances, "page": _page(request, history)})


@finance_required
@require_POST
def remind(request, pk):
    order = get_object_or_404(Order.objects.select_related("customer"), pk=pk)
    if order.balance <= 0:
        messages.info(request, "Nothing is pending on this order.")
        return redirect("dashboard:payments")
    order.reminded_at = timezone.now()
    order.save(update_fields=["reminded_at"])
    phone = order.customer.phone
    phone = "92" + phone[1:] if phone.startswith("0") else phone
    text = f"Assalam o Alaikum {order.customer.name}, Rs {order.balance:,.0f} is pending on order {order.number}. Thank you."
    return _render(request, "payments/remind.html", {"order": order, "text": text, "link": f"https://wa.me/{phone}?text={quote(text)}"})


@finance_required
def expenses(request):
    form = ExpenseForm(request.POST or None, request.FILES or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)
        expense.recorded_by = request.user
        expense.save()
        messages.success(request, "Expense saved.")
        return redirect("dashboard:expenses")
    f = Filters(request)
    qs = Expense.objects.filter(date__range=(f.start, f.end)).select_related("reversal")
    return _render(request, "expenses/list.html", {"f": f, "form": form, "page": _page(request, qs),
                                                   "total": qs.aggregate(t=Sum("amount"))["t"] or 0})


@finance_required
@require_POST
def expense_reverse(request, pk):
    get_object_or_404(Expense, pk=pk)
    try:
        reverse_expense(pk, request.user)
        messages.success(request, "Reversal entry added.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("dashboard:expenses")


@finance_required
def ledger(request):
    f = Filters(request)
    data = build_ledger(f.start, f.end)
    if request.GET.get("export") == "csv":
        return _csv("ledger.csv", ["Date", "Detail", "Method", "Cash in", "Cash out", "Balance"],
                    ([r["date"], r["detail"], r["method"], r["cash_in"], r["cash_out"], r["balance"]] for r in data["entries"]))
    return _render(request, "ledger/list.html", {"f": f, "ledger": data})


@staff_required
def products(request):
    return _render(request, "products/list.html", {"products": Product.objects.prefetch_related("images")})


@staff_required
def product_edit(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if not is_finance(request.user):
        del form.fields["notify"]  # emailing subscribers is a finance-staff action
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            old = Product.objects.select_for_update().get(pk=pk).stock if pk else 0
            product = form.save()
            if product.stock != old:
                StockMovement.log(product.pk, product.stock - old, "adjust" if pk else "opening", "Product form", request.user)
            for key, is_360 in (("photos", False), ("frames_360", True)):
                start = product.images.aggregate(m=Max("position"))["m"] or 0
                for n, image in enumerate(form.cleaned_data[key], 1):
                    ProductImage.objects.create(product=product, image=image, is_360=is_360, position=start + n)
        if form.cleaned_data.get("notify") and product.is_active:
            c = send_campaign(f"New at {SiteSettings.load().company_name}: {product.name}", f"{product.name} for Rs {product.price:,.0f}.")
            messages.info(request, f"Email sent to {c.sent_count} subscribers, {c.failed_count} failed.")
        messages.success(request, "Product saved.")
        return redirect("dashboard:product_edit", product.pk)
    return _render(request, "products/form.html", {"form": form, "product": product})


@staff_required
@require_POST
def image_delete(request, pk):
    image = get_object_or_404(ProductImage, pk=pk)
    product_id = image.product_id
    image.image.delete(save=False)
    image.delete()
    messages.success(request, "Image removed.")
    return redirect("dashboard:product_edit", product_id)


@staff_required
def customers(request):
    q = request.GET.get("q", "").strip()
    valid = ~Q(orders__status="cancelled")
    qs = Customer.objects.select_related("city").annotate(
        order_count=Count("orders", filter=valid), spent=Sum("orders__total", filter=valid), last=Max("orders__placed_at"))
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    return _render(request, "customers/list.html", {"page": _page(request, qs.order_by("name")), "q": q})


@staff_required
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    return _render(request, "customers/detail.html", {"customer": customer, "orders": customer.orders.prefetch_related("payments")})


@staff_required
def banners(request, pk=None):
    banner = get_object_or_404(Banner, pk=pk) if pk else None
    form = BannerForm(request.POST or None, request.FILES or None, instance=banner)
    if not is_finance(request.user):
        del form.fields["notify"]  # emailing subscribers is a finance-staff action
    if request.method == "POST" and form.is_valid():
        banner = form.save()
        if banner.is_deal_of_day:
            Banner.objects.exclude(pk=banner.pk).update(is_deal_of_day=False)
        if form.cleaned_data.get("notify") and Banner.objects.live().filter(pk=banner.pk).exists():
            c = send_campaign(banner.title, banner.subtitle or banner.title)
            messages.info(request, f"Email sent to {c.sent_count} subscribers, {c.failed_count} failed.")
        messages.success(request, "Banner saved.")
        return redirect("dashboard:banners")
    return _render(request, "banners/list.html", {"form": form, "editing": banner, "banners": Banner.objects.all()})


@staff_required
@require_POST
def banner_action(request, pk):
    banner = get_object_or_404(Banner, pk=pk)
    if request.POST.get("action") == "delete":
        banner.delete()
        messages.success(request, "Banner deleted.")
    else:
        banner.is_active = not banner.is_active
        banner.save(update_fields=["is_active"])
        messages.success(request, "Banner updated.")
    return redirect("dashboard:banners")


@finance_required
def subscribers(request):
    if request.GET.get("export") == "csv":
        return _csv("subscribers.csv", ["Email", "Joined"],
                    ([s.email, s.created_at.date()] for s in Subscriber.objects.filter(confirmed=True, unsubscribed=False)))
    form = CampaignForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        c = send_campaign(**form.cleaned_data)
        messages.success(request, f"Newsletter: {c.sent_count} sent, {c.failed_count} failed.")
        return redirect("dashboard:subscribers")
    return _render(request, "subscribers/list.html", {"form": form, "page": _page(request, Subscriber.objects.all()),
                                                      "campaigns": Campaign.objects.all()[:8],
                                                      "active": Subscriber.objects.filter(confirmed=True, unsubscribed=False).count()})


@staff_required
def reviews(request):
    if request.method == "POST":
        action, pk = request.POST.get("action"), request.POST.get("id", "")
        one = Review.objects.filter(pk=pk) if pk.isdecimal() and len(pk) < 12 else Review.objects.none()
        if action == "delete_samples":
            count = Review.objects.filter(is_demo=True).delete()[0]
            messages.success(request, f"{count} sample reviews deleted.")
        elif action not in ("publish", "hide", "feature", "reply", "delete") or not one.exists():
            messages.error(request, "That review was not found.")
        else:
            if action in ("publish", "hide"):
                one.update(approved=action == "publish")
            elif action == "feature":
                one.update(is_featured=not one.get().is_featured)
            elif action == "reply":
                one.update(reply=request.POST.get("reply", "").strip()[:500])
            elif action == "delete":
                one.delete()
            messages.success(request, "Review updated.")
        return redirect(request.get_full_path())
    qs = Review.objects.select_related("product")
    chosen = {k: request.GET.get(k, "") for k in ("status", "brand", "rating", "source", "q")}
    if chosen["status"] in ("published", "pending"):
        qs = qs.filter(approved=chosen["status"] == "published")
    if chosen["brand"] in ("water", "honey"):
        qs = qs.filter(product__brand=chosen["brand"])
    if chosen["rating"] in ("1", "2", "3", "4", "5"):
        qs = qs.filter(rating=int(chosen["rating"]))
    if chosen["source"] in ("customer", "sample"):
        qs = qs.filter(is_demo=chosen["source"] == "sample")
    if chosen["q"]:
        qs = qs.filter(Q(name__icontains=chosen["q"]) | Q(comment__icontains=chosen["q"]) | Q(product__name__icontains=chosen["q"]))
    real = Review.objects.filter(is_demo=False, approved=True).aggregate(a=Avg("rating"), n=Count("id"))
    return _render(request, "reviews/list.html", {
        "page": _page(request, qs.order_by("approved", "-created_at", "-id"), 15), "chosen": chosen,
        "pending": Review.objects.filter(approved=False).count(), "published": Review.objects.filter(approved=True).count(),
        "samples": Review.objects.filter(is_demo=True).count(), "real": real})


@staff_required
def inbox(request):
    if request.method == "POST":
        kind = request.POST.get("kind")
        pk = request.POST.get("id", "")
        if pk.isdecimal() and kind == "quote":
            BulkQuote.objects.filter(pk=pk).update(handled=True)
        messages.success(request, "Updated.")
        return redirect("dashboard:inbox")
    return _render(request, "inbox.html", {"quotes": BulkQuote.objects.all()[:50], "contacts": ContactMessage.objects.all()[:50]})


@finance_required
def site_settings(request):
    form = SettingsForm(request.POST or None, request.FILES or None, instance=SiteSettings.load())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("dashboard:settings")
    return _render(request, "settings.html", {"form": form})


@staff_required
def inventory(request):
    form = StockForm(request.POST or None, initial={"product": request.GET.get("product")})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            product = Product.objects.select_for_update().get(pk=d["product"].pk)
            change = {"purchase": d["quantity"], "damage": -d["quantity"], "adjust": d["quantity"] - product.stock}[d["reason"]]
            if product.stock + change < 0:
                form.add_error("quantity", f"Only {product.stock} in stock.")
            elif change == 0:
                form.add_error("quantity", "This does not change the stock.")
            else:
                Product.objects.filter(pk=product.pk).update(stock=product.stock + change)
                StockMovement.log(product.pk, change, d["reason"], d["note"], request.user)
                messages.success(request, f"{product.name}: stock is now {product.stock + change}.")
                return redirect("dashboard:inventory")
    products = list(Product.objects.all())
    brand, state = request.GET.get("brand", ""), request.GET.get("state", "")
    if brand in ("water", "honey"):
        products = [p for p in products if p.brand == brand]
    if state == "low":
        products = [p for p in products if p.stock <= p.reorder_level]
    elif state == "out":
        products = [p for p in products if not p.stock]
    money = is_finance(request.user)
    for p in products:
        p.cost_value, p.sale_value = p.cost_price * p.stock, p.price * p.stock
    if request.GET.get("export") == "csv":
        header = ["Product", "Brand", "Size", "Stock", "Reorder level", "Price"] + (["Cost per unit", "Stock value at cost"] if money else [])
        return _csv("inventory.csv", header,
                    ([p.name, p.get_brand_display(), p.size, p.stock, p.reorder_level, p.price] + ([p.cost_price, p.cost_value] if money else []) for p in products))
    movements = StockMovement.objects.select_related("product", "user")
    return _render(request, "inventory.html", {
        "form": form, "products": products, "brand": brand, "state": state, "page": _page(request, movements, 20),
        "units": sum(p.stock for p in products), "cost_value": sum(p.cost_value for p in products),
        "sale_value": sum(p.sale_value for p in products), "low_count": sum(1 for p in products if p.stock <= p.reorder_level)})


@finance_required
def analytics(request):
    f = Filters(request)
    return _render(request, "analytics.html", {"f": f, **services.analytics(f)})


@staff_required
def bundles(request, pk=None):
    bundle = get_object_or_404(Bundle, pk=pk) if pk else None
    if request.method == "POST" and request.POST.get("action") == "delete" and bundle:
        bundle.delete()
        messages.success(request, "Bundle deleted. Past bills keep their details.")
        return redirect("dashboard:bundles")
    form = BundleForm(request.POST or None, instance=bundle)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Bundle saved.")
        return redirect("dashboard:bundles")
    return _render(request, "bundles.html", {"form": form, "editing": bundle, "bundles": Bundle.objects.select_related("product")})
