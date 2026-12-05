from decimal import Decimal
from django.db import models
from django.utils import timezone
from apps.catalog.models import Product


class City(models.Model):
    name = models.CharField(max_length=60, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "cities"

    def __str__(self):
        return self.name


class Customer(models.Model):
    TYPES = [("retail", "Retail"), ("bulk", "Bulk / business")]
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20, unique=True)
    email = models.EmailField(blank=True)
    city = models.ForeignKey(City, on_delete=models.PROTECT)
    address = models.CharField(max_length=250, blank=True)
    customer_type = models.CharField(max_length=10, choices=TYPES, default="retail")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed (packed)"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    customer = models.ForeignKey(Customer, related_name="orders", on_delete=models.PROTECT)
    ship_name = models.CharField(max_length=80)
    city = models.ForeignKey(City, on_delete=models.PROTECT)
    address = models.CharField(max_length=250)
    preferred_method = models.CharField(max_length=10, choices=[("cash", "Cash"), ("bank", "Bank transfer"), ("online", "Online")], default="cash")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    assigned_to = models.CharField(max_length=80, blank=True)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notes = models.CharField(max_length=300, blank=True)
    placed_at = models.DateTimeField(default=timezone.now, db_index=True)
    reminded_at = models.DateTimeField(null=True, blank=True)
    delivery_schedule = models.CharField("Delivery", max_length=10, default="once", choices=[
        ("once", "One time"), ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")])

    class Meta:
        ordering = ["-placed_at", "-id"]

    def __str__(self):
        return self.number

    @property
    def subtotal(self):
        return sum((i.line_total for i in self.items.all()), Decimal("0"))

    @property
    def total_units(self):
        return sum(i.quantity for i in self.items.all())

    @property
    def total_litres(self):
        return sum((i.product.litres * i.quantity for i in self.items.all()), Decimal("0"))

    @property
    def number(self):
        return f"NBF-{self.pk:05d}"

    @property
    def paid(self):
        return sum((p.amount for p in self.payments.all()), Decimal("0"))

    @property
    def balance(self):
        if self.status == self.Status.CANCELLED:
            return Decimal("0")
        return self.total - self.paid

    @property
    def payment_state(self):
        if self.balance <= 0:
            return "paid"
        return "partial" if self.paid > 0 else "unpaid"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=14, decimal_places=6)  # per bottle/jar at time of sale
    bundle_name = models.CharField(max_length=80, blank=True)
    pack_size = models.PositiveIntegerField(default=0)  # 0 = sold one by one
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)  # cost at time of sale

    @property
    def line_total(self):
        return (self.unit_price * self.quantity).quantize(Decimal("0.01"))

    @property
    def packs(self):
        return self.quantity // self.pack_size if self.pack_size else 0

    @property
    def label(self):
        return f"{self.product.name}, {self.bundle_name} × {self.packs}" if self.pack_size else self.product.name
