from urllib.parse import urlencode

from .models import Product

SORTS = {"popular": ("sort_order", "Popular"), "low": ("price", "Price: low to high"),
         "high": ("-price", "Price: high to low"), "views": ("-views", "Most viewed")}


def store_products(request, brand):
    base = Product.objects.filter(brand=brand, is_active=True).prefetch_related("images", "bundles")
    everything = list(base.order_by("sort_order", "id"))
    sizes = list(dict.fromkeys(p.size for p in everything))
    tags = sorted({t for p in everything for t in p.tag_list})
    size = request.GET.get("size", "")
    size = size if size in sizes else ""
    tag = request.GET.get("tag", "")
    tag = tag if tag in tags else ""
    max_price = request.GET.get("max", "")
    max_price = max_price if max_price.isdecimal() and len(max_price) < 9 else ""
    stock = "1" if request.GET.get("stock") == "1" else ""
    sort = request.GET.get("sort", "popular")
    sort = sort if sort in SORTS else "popular"

    qs = base
    if size:
        qs = qs.filter(size=size)
    if max_price:
        qs = qs.filter(price__lte=int(max_price))
    if stock:
        qs = qs.filter(stock__gt=0)
    products = list(qs.order_by(SORTS[sort][0], "id"))
    if tag:
        products = [p for p in products if tag in p.tag_list]

    chosen = {k: v for k, v in (("size", size), ("tag", tag), ("max", max_price), ("stock", stock),
                                ("sort", "" if sort == "popular" else sort)) if v}

    def link(**change):
        q = {**chosen, **change}
        return "?" + urlencode({k: v for k, v in q.items() if v}) + "#products"

    labels = {"size": size, "tag": tag, "max": f"Up to Rs {max_price}", "stock": "In stock only"}
    return {
        "products": products, "total_products": len(everything), "size": size, "tag": tag, "sort": sort,
        "max_price": max_price, "stock_only": stock, "sorts": [(k, v[1]) for k, v in SORTS.items()],
        "active_filters": [{"label": labels[k], "remove": link(**{k: ""})} for k in labels if k in chosen],
        "size_links": [{"label": "All sizes", "url": link(size=""), "on": not size}] + [
            {"label": s, "url": link(size=s), "on": s == size} for s in sizes],
        "tag_links": [{"label": t, "url": link(tag="" if t == tag else t), "on": t == tag} for t in tags],
    }
