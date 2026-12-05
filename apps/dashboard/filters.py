from datetime import timedelta
from django import forms
from django.db.models import DecimalField, Exists, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from apps.accounts.permissions import is_finance
from apps.catalog.models import Brand, Product
from apps.orders.models import City, Customer, Order
from apps.payments.models import METHODS, Payment

ANY = [("", "All")]


class FilterForm(forms.Form):
    start = forms.DateField(label="From", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(label="To", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    brand = forms.ChoiceField(required=False, choices=ANY + list(Brand.choices))
    product = forms.ModelChoiceField(required=False, queryset=Product.objects.all(), empty_label="All")
    size = forms.ChoiceField(required=False)
    city = forms.ModelChoiceField(required=False, queryset=City.objects.all(), empty_label="All")
    customer_type = forms.ChoiceField(label="Customer type", required=False, choices=ANY + Customer.TYPES)
    status = forms.ChoiceField(label="Order status", required=False, choices=ANY + list(Order.Status.choices))
    payment_state = forms.ChoiceField(label="Payment status", required=False, choices=ANY + [("paid", "Paid"), ("partial", "Partly paid"), ("unpaid", "Unpaid")])
    method = forms.ChoiceField(label="Payment method", required=False, choices=ANY + METHODS)
    rider = forms.CharField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sizes = Product.objects.order_by("size").values_list("size", flat=True).distinct()
        self.fields["size"].choices = ANY + [(s, s) for s in sizes]


class Filters:
    def __init__(self, request):
        today = timezone.localdate()
        self.form = FilterForm(request.GET or None)
        user = getattr(request, "user", None)
        if user is not None and not is_finance(user):
            for name in ("payment_state", "method"):
                del self.form.fields[name]
        data = self.form.cleaned_data if self.form.is_bound and self.form.is_valid() else {}
        self.data = data
        self.end = data.get("end") or today
        self.start = data.get("start") or self.end - timedelta(days=29)
        if self.start > self.end:
            self.start, self.end = self.end, self.start
        if not self.form.is_bound:
            self.form.initial = {"start": self.start, "end": self.end}

    def tags(self):
        """Applied filters as removable tags."""
        if not self.data:
            return []
        out = []
        for name, field in self.form.fields.items():
            value = self.data.get(name)
            if not value:
                continue
            if hasattr(value, "strftime"):
                text = value.strftime("%d %b %Y")
            elif isinstance(value, str) and hasattr(field, "choices"):
                text = dict(field.choices).get(value, value)
            else:
                text = str(value)
            query = self.form.data.copy()
            query.pop(name, None)
            query.pop("page", None)
            out.append({"label": f"{field.label or name.title()}: {text}", "remove": "?" + query.urlencode()})
        return out

    @property
    def item_level(self):
        return any(self.data.get(k) for k in ("brand", "product", "size"))

    def item_q(self, prefix=""):
        q = {}
        if self.data.get("brand"):
            q[prefix + "product__brand"] = self.data["brand"]
        if self.data.get("product"):
            q[prefix + "product"] = self.data["product"]
        if self.data.get("size"):
            q[prefix + "product__size"] = self.data["size"]
        return q

    def orders(self, dated=True):
        """Orders matching the filters, annotated with paid_total and due."""
        money = DecimalField(max_digits=12, decimal_places=2)
        paid = Payment.objects.filter(order=OuterRef("pk")).order_by().values("order").annotate(t=Sum("amount")).values("t")
        qs = Order.objects.annotate(paid_total=Coalesce(Subquery(paid, output_field=money), Value(0, output_field=money))
                                    ).annotate(due=F("total") - F("paid_total"))
        if dated:
            qs = qs.filter(placed_at__date__range=(self.start, self.end))
        d = self.data
        if self.item_level:
            from apps.orders.models import OrderItem
            qs = qs.filter(Exists(OrderItem.objects.filter(order=OuterRef("pk"), **self.item_q())))
        if d.get("city"):
            qs = qs.filter(city=d["city"])
        if d.get("customer_type"):
            qs = qs.filter(customer__customer_type=d["customer_type"])
        if d.get("status"):
            qs = qs.filter(status=d["status"])
        state = d.get("payment_state")
        if state == "paid":
            qs = qs.filter(due__lte=0)
        elif state == "partial":
            qs = qs.filter(due__gt=0, paid_total__gt=0)
        elif state == "unpaid":
            qs = qs.filter(paid_total__lte=0)
        if d.get("method"):
            qs = qs.filter(Exists(Payment.objects.filter(order=OuterRef("pk"), method=d["method"], amount__gt=0)))
        if d.get("rider"):
            qs = qs.filter(assigned_to__icontains=d["rider"])
        return qs
