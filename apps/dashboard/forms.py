from django import forms
from apps.banners.models import Banner
from apps.catalog.models import Bundle, Product
from apps.orders.forms import clean_phone
from apps.orders.models import City, Customer
from apps.pages.models import SiteSettings
from apps.payments.models import METHODS, Expense

MAX_UPLOAD = 5 * 1024 * 1024


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        cleaned = [super(MultipleImageField, self).clean(f, initial) for f in files]
        if any(f.size > MAX_UPLOAD for f in cleaned):
            raise forms.ValidationError("Each image must be 5 MB or smaller.")
        return cleaned


class ProductForm(forms.ModelForm):
    photos = MultipleImageField(required=False, label="Add photos (select many)")
    frames_360 = MultipleImageField(required=False, label="Add 360° frames (in rotation order)")
    notify = forms.BooleanField(required=False, label="Email subscribers about this product")

    OPTIONAL = ("litres", "cost_price", "min_qty", "max_qty", )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.OPTIONAL:
            self.fields[name].required = False

    def clean(self):
        data = super().clean()
        for name in self.OPTIONAL:
            if name not in self.errors and data.get(name) in (None, ""):
                data[name] = 1 if name == "min_qty" else 0
        return data

    class Meta:
        model = Product
        fields = ["brand", "name", "slug", "size", "litres", "tagline", "description", "tags", "price", "cost_price",
                  "stock", "reorder_level", "min_qty", "max_qty", "sell_single",
                  "meta_description", "sort_order", "is_featured", "is_active"]


class BundleForm(forms.ModelForm):
    class Meta:
        model = Bundle
        fields = ["product", "name", "bottles", "price", "sort_order", "is_active"]


class BannerForm(forms.ModelForm):
    notify = forms.BooleanField(required=False, label="Email subscribers about this deal")

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and image.size > MAX_UPLOAD:
            raise forms.ValidationError("The image must be 5 MB or smaller.")
        return image

    class Meta:
        model = Banner
        fields = ["title", "subtitle", "brand", "image", "button_text", "link", "starts_at", "ends_at", "sort_order", "is_deal_of_day", "is_active"]
        widgets = {k: forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M") for k in ("starts_at", "ends_at")}


class ExpenseForm(forms.ModelForm):
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2)

    class Meta:
        model = Expense
        fields = ["date", "category", "brand", "vendor", "amount", "method", "note", "receipt"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}


class PaymentForm(forms.Form):
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2)
    method = forms.ChoiceField(choices=METHODS)
    kind = forms.ChoiceField(label="Type", choices=[("advance", "Advance"), ("partial", "Instalment"), ("full", "Full / final")])
    reference = forms.CharField(required=False, max_length=100)


class ManualOrderForm(forms.Form):
    name = forms.CharField(max_length=80)
    phone = forms.CharField(max_length=20)
    city = forms.ModelChoiceField(queryset=City.objects.filter(is_active=True))
    address = forms.CharField(max_length=250)
    customer_type = forms.ChoiceField(choices=Customer.TYPES)
    notes = forms.CharField(required=False, max_length=300)
    schedule = forms.ChoiceField(label="Delivery", required=False, choices=[("once", "One time"), ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.products = list(Product.objects.filter(is_active=True))
        self.packs = list(Bundle.objects.filter(is_active=True, product__is_active=True).select_related("product"))
        for b in self.packs:
            self.fields[f"bundle_{b.pk}"] = forms.IntegerField(label=f"Bundles: {b.product.name}, {b.name}", min_value=0, max_value=999, initial=0, required=False)
        for p in self.products:
            self.fields[f"qty_{p.pk}"] = forms.IntegerField(label=f"{p.name} (stock {p.stock})", min_value=0, max_value=999, initial=0, required=False)

    def clean_phone(self):
        return clean_phone(self.cleaned_data["phone"])

    def bundles(self):
        return {b.pk: self.cleaned_data.get(f"bundle_{b.pk}") or 0 for b in self.packs}

    def quantities(self):
        return {p.pk: self.cleaned_data.get(f"qty_{p.pk}") or 0 for p in self.products}


class SettingsForm(forms.ModelForm):
    GROUPS = [
        ("Business and logo", ["company_name", "tagline", "logo", "tax_number", "invoice_note"]),
        ("Address and contact", ["address", "city", "phone", "email", "whatsapp", "hours", "map_url"]),
        ("Social media accounts", ["facebook_url", "instagram_url", "youtube_url", "tiktok_url", "linkedin_url", "x_url"]),
        ("Ordering rules and money", ["min_order_amount", "min_water_bottles", "delivery_fee", "free_delivery_over", "opening_cash"]),
        ("Search engines (SEO)", ["meta_description", "meta_keywords", "google_verification", "analytics_id"]),
    ]

    class Meta:
        model = SiteSettings
        fields = "__all__"
        labels = {"whatsapp": "WhatsApp number", "facebook_url": "Facebook link", "instagram_url": "Instagram link",
                  "youtube_url": "YouTube link", "tiktok_url": "TikTok link", "map_url": "Google Maps link"}

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and logo.size > MAX_UPLOAD:
            raise forms.ValidationError("The logo must be 5 MB or smaller.")
        return logo

    def clean_whatsapp(self):
        value = "".join(c for c in self.cleaned_data["whatsapp"] if c.isdigit())
        return "92" + value[1:] if value.startswith("03") else value

    def groups(self):
        return [(title, [self[name] for name in names]) for title, names in self.GROUPS]


class StockForm(forms.Form):
    product = forms.ModelChoiceField(queryset=Product.objects.all())
    reason = forms.ChoiceField(label="What happened", choices=[("purchase", "Stock received (+)"), ("damage", "Damaged / wasted (−)"), ("adjust", "Count correction (set exact stock)")])
    quantity = forms.IntegerField(min_value=0, max_value=1000000)
    note = forms.CharField(required=False, max_length=150)


class CampaignForm(forms.Form):
    subject = forms.CharField(max_length=150)
    body = forms.CharField(label="Message", widget=forms.Textarea(attrs={"rows": 6}))
