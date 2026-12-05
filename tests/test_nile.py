import io
import tempfile

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.banners.models import Banner
from apps.catalog.models import Bundle, Product, ProductView, Review, StockMovement
from apps.orders.models import City, Order
from apps.orders.services import change_status, create_order
from apps.pages.models import SiteSettings
from apps.water.models import BulkQuote


def png():
    out = io.BytesIO()
    Image.new("RGB", (40, 20), "blue").save(out, "PNG")
    return SimpleUploadedFile("a.png", out.getvalue(), "image/png")


@override_settings(RATE_LIMIT=False)
class Base(TestCase):
    def setUp(self):
        self.city = City.objects.create(name="Lahore")
        self.water = Product.objects.create(brand="water", name="Big", slug="big", size="19 Litre", litres=19, price=300,
                                            cost_price=140, stock=100, min_qty=2, max_qty=50, tags="Office, Home")
        self.pack = Bundle.objects.create(product=self.water, name="Pack of 10", bottles=10, price=2700)
        self.honey = Product.objects.create(brand="honey", name="Jar", slug="jar", size="1 KG", price=1000, stock=10)
        User.objects.create_superuser("boss", "b@example.com", "x-Strong-pass-1")

    def checkout(self):
        return self.client.post(reverse("orders:checkout"), {"name": "B", "phone": "03001234567", "city": self.city.pk,
                                                             "address": "a", "method": "cash"})


class Ordering(Base):
    def test_bundle_price_cost_and_stock_history(self):
        order = create_order(name="A", phone="03001234567", city=self.city, address="x", bundles={self.pack.pk: 1},
                             quantities={self.water.pk: 2}, delivery_fee=0)
        item = order.items.get(pack_size=10)
        self.assertEqual((order.total, item.line_total, item.quantity, item.packs, item.unit_cost, order.total_litres),
                         (3300, 2700, 10, 1, 140, 228))
        change_status(order.pk, "cancelled")
        self.assertEqual(Product.objects.get(pk=self.water.pk).stock, 100)
        self.assertEqual(StockMovement.objects.count(), 4)

    def test_uneven_bundle_price_stays_exact(self):
        odd = Bundle.objects.create(product=self.water, name="Pack of 12", bottles=12, price=100)
        order = create_order(name="A", phone="03001234567", city=self.city, address="x", bundles={odd.pk: 3}, delivery_fee=0)
        self.assertEqual((order.total, order.items.get().line_total), (300, 300))

    def test_bundle_only_product_and_shared_limit(self):
        Product.objects.filter(pk=self.water.pk).update(sell_single=False, max_qty=20)
        self.client.post(reverse("orders:cart_add", args=[self.water.pk]), {"qty": 3})
        self.assertFalse(self.client.session.get("cart"))
        url = reverse("orders:bundle_add", args=[self.pack.pk])
        for _ in range(3):
            self.client.post(url, {"qty": 1})
        self.assertEqual(self.client.session["cart"], {f"b{self.pack.pk}": 2})
        self.assertContains(self.client.get("/shop/cart/"), "Pack of 10")
        self.client.post(f"/shop/cart/update/b{self.pack.pk}/", {"qty": 3})
        self.assertEqual(self.client.session["cart"], {f"b{self.pack.pk}": 2})
        self.assertRedirects(self.checkout(), "/shop/order-placed/")
        self.assertEqual((Order.objects.get().items.get().quantity, Order.objects.get().total), (20, 5400))
        self.assertContains(self.client.get("/shop/order-placed/bill/"), "Pack of 10 × 2")

    def test_switched_off_bundle_leaves_cart(self):
        self.client.post(reverse("orders:bundle_add", args=[self.pack.pk]), {"qty": 1})
        Bundle.objects.update(is_active=False)
        self.assertEqual(self.client.get("/").context["cart_count"], 0)

    def test_min_and_max_on_website(self):
        url = reverse("orders:cart_add", args=[self.water.pk])
        self.client.post(url, {"qty": 1})
        self.assertEqual(self.client.session["cart"], {str(self.water.pk): 2})
        self.client.post(url, {"qty": 100})
        self.client.post(reverse("orders:cart_update", args=[self.water.pk]), {"qty": 1})
        self.assertEqual(self.client.session["cart"], {str(self.water.pk): 2})

    def test_site_minimums_block_checkout(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={"min_water_bottles": 5, "min_order_amount": 2000})
        self.client.post(reverse("orders:cart_add", args=[self.water.pk]), {"qty": 3})
        page = self.client.get("/shop/cart/")
        self.assertContains(page, "Minimum water order is 5 bottles")
        self.assertContains(page, "Minimum order is Rs 2,000")
        self.assertRedirects(self.client.get("/shop/checkout/"), "/shop/cart/")
        self.assertEqual(self.checkout().status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

    def test_builder_schedule_free_delivery_and_own_bill(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={"delivery_fee": 150, "free_delivery_over": 2000})
        self.client.post("/shop/cart/bulk/", {f"bundle_{self.pack.pk}": 1, "schedule": "weekly"})
        self.assertRedirects(self.client.post(reverse("orders:checkout"), {
            "name": "B", "phone": "03001234567", "city": self.city.pk, "address": "a", "method": "cash", "schedule": "weekly"}), "/shop/order-placed/")
        order = Order.objects.get()
        self.assertEqual((order.total, order.delivery_fee, order.delivery_schedule), (2700, 0, "weekly"))
        for url in ("/shop/order-placed/bill/", "/shop/order-placed/bill/?size=80"):
            self.assertContains(self.client.get(url), order.number)
        self.assertEqual(self.client_class().get("/shop/order-placed/bill/").status_code, 404)

    def test_builder_is_all_or_nothing(self):
        for qty in ("1", "51", "abc", "-5"):
            self.client.post("/shop/cart/bulk/", {f"qty_{self.water.pk}": qty})
            self.assertFalse(self.client.session.get("cart"), qty)

    def test_quote_by_bottles(self):
        self.client.post("/water/", {"customer_type": "office", "product": self.water.pk, "bottles": 40, "frequency": "weekly",
                                     "name": "O", "city": "Lahore", "phone": "03001234567"})
        self.assertEqual((BulkQuote.objects.get().bottles, BulkQuote.objects.get().litres), (40, 760))

    def test_tag_filters(self):
        page = self.client.get("/water/?tag=Office")
        self.assertEqual([p.name for p in page.context["products"]], ["Big"])
        self.assertContains(page, "Remove filter Office")
        self.assertEqual(self.client.get("/water/?tag=<x>&max=zz&sort=bad").status_code, 200)


class SeoAndSecurity(Base):
    def test_robots_sitemap_manifest_health(self):
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /dashboard/")
        sitemap = self.client.get("/sitemap.xml")
        self.assertContains(sitemap, "/products/big/")
        self.assertNotContains(sitemap, "dashboard")
        for url in ("/site.webmanifest", "/healthz"):
            self.assertEqual(self.client.get(url).status_code, 200)
        page = self.client.get("/")
        for text in ('rel="canonical"', "og:image", "application/ld+json", "nile-logo"):
            self.assertContains(page, text)
        self.assertContains(self.client.get("/shop/cart/"), 'content="noindex"')

    def test_sample_reviews_never_reach_search_engines(self):
        Review.objects.create(product=self.water, name="S", rating=5, comment="c", approved=True, is_demo=True)
        with self.settings(SHOW_SAMPLE_REVIEWS=True):
            self.assertNotContains(self.client.get(self.water.get_absolute_url()), "aggregateRating")

    def test_settings_text_cannot_break_out_of_json_ld(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={"company_name": "</script><script>alert(1)</script>"})
        self.assertNotContains(self.client.get("/"), "<script>alert(1)")

    def test_media_serves_public_folders_only(self):
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp, DEBUG=False):
            from pathlib import Path
            for name in ("banners/a.jpg", "uploads/receipts/r.jpg"):
                (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / name).write_bytes(b"x")
            self.assertEqual(self.client.get("/media/banners/a.jpg").status_code, 200)
            for url in ("/media/uploads/receipts/r.jpg", "/media/banners/../uploads/receipts/r.jpg",
                        "/media/banners/%2e%2e/uploads/receipts/r.jpg", "/media/banners/../../etc/passwd"):
                self.assertEqual(self.client.get(url).status_code, 404, url)

    @override_settings(RATE_LIMIT=True, CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
    def test_rate_limit(self):
        cache.clear()
        codes = [self.client.post("/contact/", {}).status_code for _ in range(11)]
        self.assertEqual((codes[-2], codes[-1]), (200, 429))

    def test_views_counted_for_visitors_not_bots_or_staff(self):
        url = self.water.get_absolute_url()
        self.client.get(url)
        self.client.get(url, HTTP_USER_AGENT="Googlebot")
        self.client.login(username="boss", password="x-Strong-pass-1")
        self.client.get(url)
        self.assertEqual((ProductView.objects.get().count, Product.objects.get(pk=self.water.pk).views), (1, 1))


class Dashboard(Base):
    def setUp(self):
        super().setUp()
        self.client.login(username="boss", password="x-Strong-pass-1")

    def stock(self):
        return Product.objects.get(pk=self.water.pk).stock

    def test_inventory(self):
        def post(reason, qty):
            return self.client.post("/dashboard/inventory/", {"product": self.water.pk, "reason": reason, "quantity": qty})
        post("purchase", 20)
        post("damage", 5)
        post("adjust", 90)
        self.assertEqual(self.stock(), 90)
        self.assertContains(post("damage", 500), "Only 90 in stock")
        self.assertEqual(StockMovement.objects.count(), 3)
        self.assertContains(self.client.get("/dashboard/inventory/?export=csv"), "Big")

    def test_analytics_numbers(self):
        create_order(name="A", phone="03001234567", city=self.city, address="x", bundles={self.pack.pk: 1}, delivery_fee=0)
        page = self.client.get("/dashboard/analytics/")
        self.assertEqual((page.context["sales"], page.context["margin"], page.context["units"]), (2700, 1300, 10))
        self.assertEqual(self.client.get("/dashboard/analytics/?brand=honey").context["sales"], 0)

    def test_clerk_sees_no_costs_or_analytics(self):
        User.objects.create_user("clerk", password="x-Strong-pass-1", is_staff=True)
        self.client.login(username="clerk", password="x-Strong-pass-1")
        self.assertEqual(self.client.get("/dashboard/analytics/").status_code, 403)
        self.assertNotContains(self.client.get("/dashboard/inventory/"), "Stock value")
        self.assertNotContains(self.client.get("/dashboard/inventory/?export=csv"), "Cost")

    def test_settings_logo_address_social(self):
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            data = {"company_name": "Nile", "address": "Street 1", "facebook_url": "https://facebook.com/x", "whatsapp": "0300 1234567",
                    "delivery_fee": 100, "opening_cash": 0, "min_order_amount": 0, "min_water_bottles": 0,
                    "free_delivery_over": 0, "tagline": "t", "logo": png()}
            r = self.client.post("/dashboard/settings/", data)
            self.assertEqual(r.status_code, 302)
            site = SiteSettings.load()
            self.assertEqual(site.whatsapp, "923001234567")
            page = self.client.get("/")
            for text in ("Street 1", "https://facebook.com/x", site.logo.url):
                self.assertContains(page, text)

    def test_banner_with_image_and_unsafe_link(self):
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            data = {"title": "Sale", "brand": "water", "starts_at": "2020-01-01T10:00", "sort_order": 0, "is_active": "on"}
            self.client.post("/dashboard/banners/", {**data, "link": "javascript:alert(1)"})
            self.assertFalse(Banner.objects.exists())
            self.client.post("/dashboard/banners/", {**data, "image": png(), "link": "/water/"})
            banner = Banner.objects.get()
            self.assertContains(self.client.get("/"), banner.image.url)

    def test_bundle_manage_from_dashboard(self):
        data = {"product": self.water.pk, "name": "Carton", "bottles": 24, "price": 5000, "sort_order": 0, "is_active": "on"}
        self.client.post("/dashboard/bundles/", data)
        made = Bundle.objects.get(name="Carton")
        self.client.post(f"/dashboard/bundles/{made.pk}/", {**data, "price": 4800})
        self.assertEqual(Bundle.objects.get(pk=made.pk).price, 4800)
        self.assertContains(self.client.get("/water/"), "Carton")
        self.client.post(f"/dashboard/bundles/{made.pk}/", {"action": "delete"})
        self.assertFalse(Bundle.objects.filter(pk=made.pk).exists())

    def test_product_form_rules(self):
        data = {"brand": "water", "name": "N", "slug": "n", "size": "1 L", "price": 100, "stock": 5, "reorder_level": 1, "sort_order": 0}
        self.client.post("/dashboard/products/new/", data)
        self.assertEqual(Product.objects.get(slug="n").min_qty, 1)
        for n, bad in enumerate(({"min_qty": 10, "max_qty": 5},)):
            r = self.client.post("/dashboard/products/new/", {**data, "slug": f"bad{n}", **bad})
            self.assertEqual(r.status_code, 200)
            self.assertFalse(Product.objects.filter(slug=f"bad{n}").exists())

    def test_all_pages_with_demo_data(self):
        call_command("flush", interactive=False, verbosity=0)
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            call_command("seed_demo", admin_password="x-Strong-pass-1", stdout=io.StringIO())
            self.client.login(username="admin", password="x-Strong-pass-1")
            for url in ("/dashboard/inventory/?state=low", "/dashboard/analytics/?start=2020-01-01", "/dashboard/settings/",
                        "/dashboard/inbox/", "/water/?stock=1&sort=views", "/honey/?tag=Gift", "/sitemap.xml"):
                self.assertEqual(self.client.get(url).status_code, 200, url)
            last = {}
            for movement in StockMovement.objects.order_by("id"):
                last[movement.product_id] = movement.balance
            for product in Product.objects.filter(pk__in=last):
                self.assertGreaterEqual(product.stock, 0)
