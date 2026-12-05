from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from apps.banners.models import Banner
from apps.catalog import reviews as review_stats
from apps.catalog.models import Product, Review
from apps.orders.forms import clean_phone
from .models import FAQ, ContactMessage, PolicyPage


class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ["name", "phone", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean_phone(self):
        return clean_phone(self.cleaned_data["phone"])


def _home_reviews():
    """Totals cover everything; the cards show both brands equally."""
    visible = Review.objects.visible()
    items = [r for brand in ("water", "honey") for r in visible.filter(product__brand=brand)[:3]]
    return {**review_stats.summary(visible), "items": items}


def home(request):
    live = list(Banner.objects.live())
    return render(request, "home.html", {
        "banners": [b for b in live if not b.is_deal_of_day],
        "deal": next((b for b in live if b.is_deal_of_day), None),
        "featured": Product.objects.filter(is_active=True, is_featured=True).prefetch_related("images", "bundles")[:8],
        "review_block": _home_reviews(),
    })


def deals(request):
    return render(request, "pages/deals.html", {"banners": Banner.objects.live()})


def about(request):
    return render(request, "pages/about.html")


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Message received.")
        return redirect("pages:contact")
    return render(request, "pages/contact.html", {"form": form})


def help_center(request):
    return render(request, "pages/help.html", {"faqs": FAQ.objects.all(), "policies": PolicyPage.objects.all()})


def policy(request, slug):
    return render(request, "pages/policy.html", {"page": get_object_or_404(PolicyPage, slug=slug)})
