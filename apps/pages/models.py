from django.core.validators import MinValueValidator, RegexValidator
from django.db import models


class SiteSettings(models.Model):
    company_name = models.CharField(max_length=80, default="Nile Beverages & Foods")
    tagline = models.CharField(max_length=120, default="Industry leaders in taste & quality")
    logo = models.ImageField(upload_to="branding/", blank=True, help_text="Empty = the supplied company logo")
    city = models.CharField(max_length=60, blank=True)
    hours = models.CharField("Opening hours", max_length=100, blank=True)
    tax_number = models.CharField("NTN / tax number (printed on bills)", max_length=40, blank=True)
    invoice_note = models.CharField("Note at the bottom of bills", max_length=200, blank=True, default="Thank you for your order.")
    min_order_amount = models.DecimalField("Minimum website order (Rs, before delivery)", max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    min_water_bottles = models.PositiveIntegerField("Minimum water bottles per website order", default=0, help_text="0 = no minimum. Applies when the cart has water.")
    free_delivery_over = models.DecimalField("Free delivery from (Rs)", max_digits=10, decimal_places=2, default=0, help_text="0 = never free", validators=[MinValueValidator(0)])
    linkedin_url = models.URLField("LinkedIn link", blank=True)
    x_url = models.URLField("X (Twitter) link", blank=True)
    meta_description = models.CharField("SEO description", max_length=160, blank=True, default="Order AquaNile drinking water bottles and Natural Honey from Nile Beverages & Foods. Home, office and event delivery.")
    meta_keywords = models.CharField("SEO keywords", max_length=250, blank=True, default="drinking water delivery, water bottles, office water, natural honey, Nile Beverages")
    google_verification = models.CharField("Google Search Console code", max_length=100, blank=True)
    analytics_id = models.CharField("Google Analytics ID", max_length=30, blank=True, validators=[RegexValidator(r"^G-[A-Z0-9]+$", "Looks like G-XXXXXXXXXX")])
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=250, blank=True)
    whatsapp = models.CharField(max_length=20, blank=True, help_text="Digits with country code, e.g. 923001234567")
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)
    map_url = models.URLField(blank=True, help_text="Google Maps link")
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    opening_cash = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        verbose_name_plural = "site settings"

    def delivery_for(self, subtotal):
        return 0 if self.free_delivery_over and subtotal >= self.free_delivery_over else self.delivery_fee

    @property
    def social_links(self):
        pairs = [("Facebook", self.facebook_url), ("Instagram", self.instagram_url), ("YouTube", self.youtube_url),
                 ("TikTok", self.tiktok_url), ("LinkedIn", self.linkedin_url), ("X", self.x_url),
                 ("WhatsApp", f"https://wa.me/{self.whatsapp}" if self.whatsapp else "")]
        return [(n, u) for n, u in pairs if u]

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class FAQ(models.Model):
    topic = models.CharField(max_length=20, choices=[(x, x.title()) for x in ("water", "honey", "payments", "delivery")])
    question = models.CharField(max_length=200)
    answer = models.TextField()
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "FAQ"

    def __str__(self):
        return self.question


class PolicyPage(models.Model):
    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=100)
    body = models.TextField(help_text="Blank line between paragraphs")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class ContactMessage(models.Model):
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)
    message = models.TextField(max_length=1500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
