from apps.catalog.models import Bundle, Product

MAX_QTY = 9999


class Cart:
    """Session cart. Key "7" = single units of product 7, key "b3" = number of bundles with id 3."""

    def __init__(self, request):
        self.session = request.session
        self.data = dict(self.session.get("cart", {}))
        if self.data:
            self._prune()

    def _prune(self):
        """Forget things that were deleted or switched off, so the cart count stays true."""
        singles = {str(pk) for pk in Product.objects.filter(is_active=True, sell_single=True).values_list("pk", flat=True)}
        packs = {f"b{pk}" for pk in Bundle.objects.filter(is_active=True, product__is_active=True).values_list("pk", flat=True)}
        if set(self.data) - singles - packs:
            self.data = {k: v for k, v in self.data.items() if k in singles or k in packs}
            self._save()

    def _save(self):
        self.session["cart"] = self.data

    def set(self, key, qty):
        qty = max(0, min(int(qty), MAX_QTY))
        if qty:
            self.data[str(key)] = qty
        else:
            self.data.pop(str(key), None)
        self._save()

    def clear(self):
        self.data = {}
        self._save()

    @property
    def count(self):
        return sum(self.data.values())

    def qty(self, key):
        return self.data.get(str(key), 0)

    def singles(self):
        return {int(k): v for k, v in self.data.items() if not k.startswith("b")}

    def bundles(self):
        return {int(k[1:]): v for k, v in self.data.items() if k.startswith("b")}

    def units_of(self, product_id):
        """All units of one product in the cart, single and inside bundles."""
        packs = Bundle.objects.in_bulk(self.bundles())
        return self.qty(product_id) + sum(packs[b].bottles * n for b, n in self.bundles().items()
                                          if b in packs and packs[b].product_id == product_id)

    def lines(self):
        out = []
        singles, wanted = self.singles(), self.bundles()
        for p in Product.objects.filter(pk__in=singles).prefetch_related("images"):
            qty = singles[p.pk]
            out.append({"key": str(p.pk), "product": p, "bundle": None, "qty": qty, "units": qty,
                        "unit": p.price, "total": p.price * qty, "saved": 0, "litres": p.litres * qty})
        for b in Bundle.objects.filter(pk__in=wanted).select_related("product").prefetch_related("product__images"):
            qty = wanted[b.pk]
            units = b.bottles * qty
            out.append({"key": f"b{b.pk}", "product": b.product, "bundle": b, "qty": qty, "units": units,
                        "unit": b.price, "total": b.price * qty, "saved": b.saving * qty, "litres": b.product.litres * units})
        return out
