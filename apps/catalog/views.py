from django import forms
from django.conf import settings
from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from apps.pages.context_processors import json_ld
from apps.pages.context_processors import json_ld
from . import reviews as review_stats
from .models import Brand, Product, ProductView, Review


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["name", "rating", "comment"]
        widgets = {"rating": forms.Select(choices=[(i, f"{i} star") for i in range(5, 0, -1)]),
                   "comment": forms.Textarea(attrs={"rows": 3})}


def detail(request, slug):
    product = get_object_or_404(Product.objects.prefetch_related("images", "bundles"), slug=slug, is_active=True)
    form = ReviewForm(request.POST or None)
    agent = request.META.get("HTTP_USER_AGENT", "").lower()
    if request.method == "GET" and not request.user.is_staff and not any(w in agent for w in ("bot", "crawl", "spider")):
        ProductView.record(product)
    if request.method == "POST" and form.is_valid():
        review = form.save(commit=False)
        review.product = product
        review.save()
        messages.success(request, "Thank you. Your review will show after approval.")
        return redirect(product)
    images = list(product.images.all())
    data = {"@context": "https://schema.org", "@type": "Product", "name": product.name,
            "description": product.description or product.tagline,
            "image": settings.SITE_URL + product.image_url, "brand": {"@type": "Brand", "name": product.get_brand_display()},
            "offers": {"@type": "Offer", "priceCurrency": "PKR", "price": str(product.from_price),
                       "url": settings.SITE_URL + product.get_absolute_url(),
                       "availability": "https://schema.org/" + ("InStock" if product.orderable else "OutOfStock")}}
    # Search engines only ever see ratings from real customers, never sample reviews.
    real = review_stats.summary(Review.objects.visible().filter(product=product, is_demo=False))
    if real["total"]:
        data["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": real["average"], "reviewCount": real["total"]}
    data = {"@context": "https://schema.org", "@type": "Product", "name": product.name, "sku": product.slug,
            "description": product.meta_description or product.description, "image": settings.SITE_URL + product.image_url,
            "brand": {"@type": "Brand", "name": product.get_brand_display()},
            "offers": {"@type": "Offer", "price": str(product.price), "priceCurrency": "PKR",
                       "url": settings.SITE_URL + product.get_absolute_url(),
                       "availability": "https://schema.org/" + ("InStock" if product.stock else "OutOfStock")}}
    real = review_stats.summary(Review.objects.visible().filter(product=product, is_demo=False))  # never sample reviews
    if real["total"]:
        data["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": real["average"], "reviewCount": real["total"]}
    return render(request, "products/detail.html", {
        "product": product, "brand": product.brand, "form": form, "product_json": json_ld(data), "product_json": json_ld(data),
        "photos": [i for i in images if not i.is_360],
        "frames": [i.image.url for i in images if i.is_360],
        "review_block": review_stats.block(Review.objects.visible().filter(product=product), 12),
        "related": Product.objects.filter(brand=product.brand, is_active=True).exclude(pk=product.pk).prefetch_related("images", "bundles")[:4],
    })


def review_list(request):
    qs = Review.objects.visible()
    brand = request.GET.get("brand", "")
    if brand not in Brand.values:
        brand = ""
    if brand:
        qs = qs.filter(product__brand=brand)
    stats = review_stats.summary(qs)  # the breakdown ignores the star filter
    stars = request.GET.get("stars", "")
    if stars in {"1", "2", "3", "4", "5"}:
        qs = qs.filter(rating=int(stars))
    else:
        stars = ""
    products = Product.objects.filter(is_active=True)
    if brand:
        products = products.filter(brand=brand)
    return render(request, "reviews/list.html", {
        "brand": brand, "stars": stars, "stats": stats, "products": products,
        "page": Paginator(qs, 9).get_page(request.GET.get("page"))})
