from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render
from apps.catalog import reviews as review_stats
from apps.catalog.filters import store_products
from apps.catalog.models import Product, Review
from apps.orders.forms import clean_phone
from .models import BulkQuote, FiltrationStage, QualityTest


class BulkQuoteForm(forms.ModelForm):
    product = forms.ModelChoiceField(label="Bottle size", queryset=Product.objects.filter(brand="water", is_active=True))
    bottles = forms.IntegerField(label="Number of bottles", min_value=1, max_value=100000, initial=50)

    class Meta:
        model = BulkQuote
        fields = ["customer_type", "product", "bottles", "frequency", "name", "city", "phone"]
        labels = {"customer_type": "Order for"}

    def clean_phone(self):
        return clean_phone(self.cleaned_data["phone"])

    def save(self, commit=True):
        quote = super().save(commit=False)
        quote.litres = int(quote.product.litres * quote.bottles)
        quote.save()
        return quote


def store(request):
    form = BulkQuoteForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Quote request received. Our team will contact you.")
        return redirect("water:store")
    builder = Product.objects.filter(brand="water", is_active=True).prefetch_related("images", "bundles").order_by("-litres", "sort_order")
    return render(request, "water/store.html", {
        "brand": "water", "quote_form": form, "builder": builder, **store_products(request, "water"),
        "review_block": review_stats.block(Review.objects.visible().filter(product__brand="water"))})


def plant(request):
    return render(request, "water/plant.html", {"brand": "water", "stages": FiltrationStage.objects.all(), "tests": QualityTest.objects.all()})
