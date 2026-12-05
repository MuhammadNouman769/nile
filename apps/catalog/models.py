from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone


class Brand(models.TextChoices):
    WATER = "water", "AquaNile Water"
    HONEY = "honey", "Natural Honey"


class Product(models.Model):
    brand = models.CharField(max_length=10, choices=Brand.choices)
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    size = models.CharField(max_length=20)
    tagline = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(1)])
    stock = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=10)
    default_art = models.CharField(max_length=80, blank=True, help_text="Static path used until photos are uploaded")
    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    cost_price = models.DecimalField("Cost per unit", max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    litres = models.DecimalField("Litres per bottle", max_digits=6, decimal_places=2, default=0, validators=[MinValueValidator(0)], help_text="Water only. 0 for other products.")
    min_qty = models.PositiveIntegerField("Minimum order (units)", default=1, validators=[MinValueValidator(1)])
    max_qty = models.PositiveIntegerField("Maximum per order (units)", default=0, help_text="0 = no limit")
    sell_single = models.BooleanField("Also sell one by one", default=True, help_text="Off = customers can only buy this product in bundles")
    tags = models.CharField(max_length=200, blank=True, help_text="Comma separated, e.g. Office, Family, Best seller")
    views = models.PositiveIntegerField(default=0, editable=False)
    meta_description = models.CharField("SEO description", max_length=160, blank=True)

    class Meta:
        ordering = ["brand", "sort_order", "name"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.max_qty and self.max_qty < (self.min_qty or 1):
            raise ValidationError({"max_qty": "Maximum cannot be lower than the minimum."})

    @property
    def tag_list(self):
        return [t.strip() for t in self.tags.split(",") if t.strip()]

    @property
    def unit_word(self):
        return "bottle" if self.brand == Brand.WATER else "jar"

    @property
    def active_bundles(self):
        return sorted((b for b in self.bundles.all() if b.is_active), key=lambda b: (b.sort_order, b.bottles, b.pk))

    @property
    def from_price(self):
        """Smallest amount a customer pays for this product."""
        if self.sell_single or not self.active_bundles:
            return self.price
        return min(b.price for b in self.active_bundles)

    @property
    def order_limit(self):
        """Most units one order may take right now (stock and the dashboard maximum)."""
        return min(self.stock, self.max_qty or self.stock, 9999)

    @property
    def orderable(self):
        if self.sell_single:
            return self.order_limit >= self.min_qty
        return any(b.bottles <= self.order_limit for b in self.active_bundles)

    def qty_error(self, qty):
        if qty < self.min_qty:
            return f"{self.name}: minimum order is {self.min_qty} {self.unit_word}(s)."
        if self.max_qty and qty > self.max_qty:
            return f"{self.name}: maximum per order is {self.max_qty} {self.unit_word}(s)."
        if qty > self.stock:
            return f"Not enough stock for {self.name}. {self.stock} available."
        return ""

    def get_absolute_url(self):
        return reverse("catalog:detail", args=[self.slug])

    @property
    def image_url(self):
        photos = [i for i in self.images.all() if not i.is_360]
        if photos:
            return photos[0].image.url
        fallback = "images/honey/1kg.svg" if self.brand == Brand.HONEY else "images/water/1l.svg"
        return static(self.default_art or fallback)


class Bundle(models.Model):
    """A fixed pack of one product sold at its own price, e.g. 12 bottles of 1.5 Litre."""
    product = models.ForeignKey(Product, related_name="bundles", on_delete=models.CASCADE)
    name = models.CharField("Bundle name", max_length=80)
    bottles = models.PositiveIntegerField("Bottles / jars in the bundle", validators=[MinValueValidator(2)])
    price = models.DecimalField("Bundle price (Rs)", max_digits=10, decimal_places=2, validators=[MinValueValidator(1)])
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["product", "sort_order", "bottles"]

    def __str__(self):
        return f"{self.product} · {self.name}"

    @property
    def per_unit(self):
        return self.price / self.bottles

    @property
    def saving(self):
        return max(self.product.price * self.bottles - self.price, 0)


class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name="images", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="products/")
    is_360 = models.BooleanField("360° frame", default=False)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


class ReviewQuerySet(models.QuerySet):
    def visible(self):
        """What the public may see. Sample reviews never show when DEBUG is off."""
        qs = self.filter(approved=True, product__is_active=True)
        if not settings.SHOW_SAMPLE_REVIEWS:
            qs = qs.filter(is_demo=False)
        return qs.select_related("product")


class Review(models.Model):
    product = models.ForeignKey(Product, related_name="reviews", on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=800)
    approved = models.BooleanField(default=False)
    is_featured = models.BooleanField("Show first", default=False)
    is_demo = models.BooleanField("Sample (not from a real customer)", default=False)
    reply = models.CharField("Our reply", max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        ordering = ["-is_featured", "-created_at", "-id"]

    def __str__(self):
        return f"{self.name} · {self.product} ({self.rating}/5)"


class StockMovement(models.Model):
    """History of every stock change. Written by the system, never edited."""
    REASONS = [("sale", "Sale"), ("cancel", "Order cancelled"), ("purchase", "Stock received"),
               ("damage", "Damaged / wasted"), ("adjust", "Count correction"), ("opening", "Opening stock")]
    product = models.ForeignKey(Product, related_name="movements", on_delete=models.CASCADE)
    change = models.IntegerField()
    balance = models.IntegerField()
    reason = models.CharField(max_length=10, choices=REASONS)
    note = models.CharField(max_length=150, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @classmethod
    def log(cls, product_id, change, reason, note="", user=None, at=None):
        balance = Product.objects.values_list("stock", flat=True).get(pk=product_id)
        return cls.objects.create(product_id=product_id, change=change, balance=balance, reason=reason,
                                  note=note[:150], user=user, created_at=at or timezone.now())


class ProductView(models.Model):
    """Visits per product per day, for the analytics page. No personal data."""
    product = models.ForeignKey(Product, related_name="daily_views", on_delete=models.CASCADE)
    day = models.DateField(db_index=True)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["product", "day"], name="one_view_row_per_day")]

    @classmethod
    def record(cls, product):
        row, _ = cls.objects.get_or_create(product=product, day=timezone.localdate())
        cls.objects.filter(pk=row.pk).update(count=models.F("count") + 1)
        Product.objects.filter(pk=product.pk).update(views=models.F("views") + 1)
