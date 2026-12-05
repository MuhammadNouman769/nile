from django.shortcuts import render
from apps.catalog import reviews as review_stats
from apps.catalog.filters import store_products
from apps.catalog.models import Review
from .models import HoneyBatch


def store(request):
    return render(request, "honey/store.html", {
        "brand": "honey", **store_products(request, "honey"),
        "review_block": review_stats.block(Review.objects.visible().filter(product__brand="honey"))})


def story(request):
    number = request.GET.get("batch", "").strip()
    batch = HoneyBatch.objects.filter(batch_number__iexact=number).first() if number else None
    return render(request, "honey/story.html", {"brand": "honey", "number": number, "batch": batch})
