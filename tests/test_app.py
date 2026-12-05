import io
from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.catalog.models import Product, Review
from apps.orders.forms import clean_phone
from apps.dashboard import services
from apps.dashboard.filters import Filters
from apps.orders.models import City, Order
from apps.orders.services import change_status, create_order
from apps.payments.ledger import build_ledger
from apps.payments.models import Expense, Payment
from apps.payments.services import record_payment, reverse_payment
from apps.subscribers.models import Subscriber


class Base(TestCase):
    def setUp(self):
        self.city = City.objects.create(name="Lahore")
        self.water = Product.objects.create(brand="water", name="W", slug="w", size="1 Litre", price=100, stock=10)
        self.honey = Product.objects.create(brand="honey", name="H", slug="h", size="1 KG", price=1000, stock=10)
        self.admin = User.objects.create_superuser("boss", "b@example.com", "x-Strong-pass-1")

    def order(self, **q):
        return create_order(name="A", phone="03001234567", city=self.city, address="x",
                            quantities=q.get("q", {self.water.pk: 2, self.honey.pk: 1}), delivery_fee=0)


class Rules(Base):
    def test_total_stock_and_price_snapshot(self):
        o = self.order()
        self.assertEqual(o.total, 1200)
        self.water.refresh_from_db()
        self.assertEqual(self.water.stock, 8)
        Product.objects.filter(pk=self.water.pk).update(price=999)
        self.assertEqual(o.items.get(product=self.water).unit_price, 100)

    def test_oversell_rolls_back_everything(self):
        with self.assertRaises(ValidationError):
            self.order(q={self.water.pk: 2, self.honey.pk: 11})
        self.water.refresh_from_db()
        self.assertEqual((self.water.stock, Order.objects.count()), (10, 0))

    def test_payments_balance_overpay_reverse(self):
        o = self.order()
        p = record_payment(o.pk, Decimal("500"), "cash", "advance")
        self.assertEqual(o.balance, 700)
        with self.assertRaises(ValidationError):
            record_payment(o.pk, Decimal("701"), "cash", "full")
        with self.assertRaises(ValidationError):
            change_status(o.pk, "cancelled")
        r = reverse_payment(p.pk)
        self.assertEqual(Order.objects.get(pk=o.pk).balance, 1200)
        for entry in (p, r):
            with self.assertRaises(ValidationError):
                reverse_payment(entry.pk)
        change_status(o.pk, "cancelled")
        self.honey.refresh_from_db()
        self.assertEqual(self.honey.stock, 10)
        with self.assertRaises(ValidationError):
            change_status(o.pk, "pending")

    def test_ledger_and_dashboard_numbers(self):
        o = self.order()
        record_payment(o.pk, Decimal("300"), "bank", "advance")
        Expense.objects.create(category="other", vendor="v", amount=100, method="cash")
        today = timezone.localdate()
        self.assertEqual(build_ledger(today, today)["closing"], 200)

        class R:
            GET = {}
        k = services.kpis(Filters(R()))
        self.assertEqual((k["sales"], k["paid"], k["pending"], k["advance"], k["net_cash"]), (1200, 300, 900, 300, 200))

        class H:
            GET = {"brand": "honey"}
        f = Filters(H())
        self.assertEqual(services.kpis(f)["sales"], 1000)
        self.assertEqual(services.city_sales(f)[0]["value"], 1000)


class Web(Base):
    def test_public_pages(self):
        call_command("flush", interactive=False, verbosity=0)
        call_command("seed_demo", admin_password="x-Strong-pass-1", stdout=io.StringIO())
        names = ["pages:home", "pages:deals", "pages:about", "pages:contact", "pages:help", "water:store", "water:plant",
                 "honey:store", "honey:story", "orders:cart", "pages:reviews", "subscribers:subscribe", "accounts:login"]
        urls = [reverse(n) for n in names] + [p.get_absolute_url() for p in Product.objects.filter(is_active=True)]
        urls += ["/help/returns/", "/help/terms/", "/help/privacy/", "/honey/our-story/?batch=DEMO-001", "/water/?size=1+Litre&sort=high&max=abc"]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.login(username="admin", password="x-Strong-pass-1")
        o = Order.objects.exclude(status="cancelled").first()
        dash = ["", "orders/", "orders/new/", f"orders/{o.pk}/", f"orders/{o.pk}/invoice/", "payments/", "expenses/", "ledger/",
                "products/", "products/new/", f"products/{Product.objects.first().pk}/", "customers/", f"customers/{o.customer_id}/",
                "banners/", "subscribers/", "reviews/", "inbox/", "settings/",
                "?brand=water&city=" + str(o.city_id) + "&payment_state=partial&method=cash&status=delivered&size=1+Litre&customer_type=retail&rider=Demo",
                "?day=2026-99-99", "?start=bad&end=2020-01-01", "orders/?export=csv", "ledger/?export=csv", "subscribers/?export=csv", "?start=2020-01-01"]
        for url in dash:
            self.assertEqual(self.client.get("/dashboard/" + url).status_code, 200, url)

    def test_cart_checkout_and_privacy(self):
        self.client.post(reverse("orders:cart_add", args=[self.water.pk]), {"qty": 3, "next": "https://evil.example/"})
        data = {"name": "B", "phone": "0300 1234567", "city": self.city.pk, "address": "a", "method": "cash"}
        r = self.client.post(reverse("orders:checkout"), data)
        self.assertRedirects(r, reverse("orders:success"))
        self.assertEqual(Order.objects.get().total, 300)
        self.assertEqual(self.client_class().get(reverse("orders:success")).status_code, 404)
        r = self.client.post(reverse("orders:cart_add", args=[self.water.pk]), {"next": "https://evil.example/"})
        self.assertEqual(r.url, reverse("orders:cart"))

    def test_permissions(self):
        o = self.order()
        self.assertEqual(self.client.get("/dashboard/").status_code, 302)
        User.objects.create_user("clerk", password="x-Strong-pass-1", is_staff=True)
        self.client.login(username="clerk", password="x-Strong-pass-1")
        page = self.client.get("/dashboard/")
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Money came from")
        for url in ["/dashboard/payments/", "/dashboard/ledger/", "/dashboard/expenses/", "/dashboard/subscribers/", f"/dashboard/orders/{o.pk}/invoice/"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.post(f"/dashboard/orders/{o.pk}/payment/", {"amount": 1, "method": "cash", "kind": "full"}).status_code, 403)
        self.assertEqual(Payment.objects.count(), 0)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_subscribe_confirm_send_unsubscribe(self):
        self.client.post("/newsletter/", {"email": "New@Example.com"})
        s = Subscriber.objects.get()
        self.assertFalse(s.confirmed)
        self.client.get(f"/newsletter/confirm/{s.token}/")
        s.refresh_from_db()
        self.assertFalse(s.confirmed)
        self.client.post(f"/newsletter/confirm/{s.token}/")
        self.client.login(username="boss", password="x-Strong-pass-1")
        self.client.post("/dashboard/subscribers/", {"subject": "Deal", "body": "Hi"})
        self.assertIn("/unsubscribe/", mail.outbox[-1].body)
        self.client.post(f"/newsletter/unsubscribe/{s.token}/")
        s.refresh_from_db()
        self.assertTrue(s.unsubscribed)

    def test_multi_image_upload_and_csv_safety(self):
        import tempfile
        def png(name):
            b = io.BytesIO(); Image.new("RGB", (20, 20), "blue").save(b, "PNG")
            return SimpleUploadedFile(name, b.getvalue(), "image/png")
        self.client.login(username="boss", password="x-Strong-pass-1")
        data = {"brand": "water", "name": "N", "slug": "n", "size": "2 L", "price": 90, "stock": 5, "reorder_level": 1, "sort_order": 0, "is_active": "on"}
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            self.client.post("/dashboard/products/new/", {**data, "photos": [png("a.png"), png("b.png")], "frames_360": [png("c.png")]})
            p = Product.objects.get(slug="n")
            self.assertEqual((p.images.count(), p.images.filter(is_360=True).count()), (3, 1))
            bad = SimpleUploadedFile("x.png", b"<script>", "image/png")
            r = self.client.post("/dashboard/products/new/", {**data, "slug": "bad", "photos": [bad]})
            self.assertEqual(r.status_code, 200)
            self.assertFalse(Product.objects.filter(slug="bad").exists())
        o = create_order(name="=cmd", phone="03009999999", city=self.city, address="a", quantities={self.water.pk: 1})
        o.customer.name = "=1+1"; o.customer.save()
        self.assertIn("'=1+1", self.client.get("/dashboard/orders/?export=csv").content.decode())


class Reviews(Base):
    def make(self, **kw):
        data = {"product": self.water, "name": "R", "rating": 4, "comment": "ok", "approved": True}
        return Review.objects.create(**{**data, **kw})

    def test_new_review_waits_for_approval_then_shows(self):
        self.client.post(self.water.get_absolute_url(), {"name": "Zed", "rating": 5, "comment": "Fresh water zed"})
        r = Review.objects.get()
        self.assertEqual((r.approved, r.is_demo), (False, False))
        for url in ["/", "/water/", "/reviews/", self.water.get_absolute_url()]:
            self.assertNotContains(self.client.get(url), "Fresh water zed")
        self.client.login(username="boss", password="x-Strong-pass-1")
        self.client.post("/dashboard/reviews/", {"id": r.pk, "action": "publish"})
        self.client.post("/dashboard/reviews/", {"id": r.pk, "action": "reply", "reply": "Thanks Zed"})
        for url in ["/", "/water/", "/reviews/", self.water.get_absolute_url()]:
            self.assertContains(self.client.get(url), "Fresh water zed")
        self.assertContains(self.client.get("/reviews/"), "Thanks Zed")
        self.assertNotContains(self.client.get("/honey/"), "Fresh water zed")
        self.client.post("/dashboard/reviews/", {"id": r.pk, "action": "hide"})
        self.assertNotContains(self.client.get("/reviews/"), "Fresh water zed")

    def test_bad_rating_rejected(self):
        self.client.post(self.water.get_absolute_url(), {"name": "Z", "rating": 9, "comment": "x"})
        self.assertFalse(Review.objects.exists())

    def test_sample_reviews_are_labelled_and_hidden_when_live(self):
        self.make(comment="dummy-text", is_demo=True)
        self.make(comment="genuine-text", rating=2)
        with self.settings(SHOW_SAMPLE_REVIEWS=True):
            page = self.client.get("/reviews/")
            self.assertContains(page, "dummy-text")
            self.assertContains(page, 'class="sample-tag"')
        with self.settings(SHOW_SAMPLE_REVIEWS=False):
            page = self.client.get("/reviews/")
            self.assertNotContains(page, "dummy-text")
            self.assertEqual((page.context["stats"]["total"], page.context["stats"]["average"]), (1, 2.0))

    def test_filters_and_delete_samples(self):
        self.make(comment="water-five", rating=5, is_demo=True)
        self.make(product=self.honey, comment="honey-three", rating=3)
        with self.settings(SHOW_SAMPLE_REVIEWS=True):
            page = self.client.get("/reviews/?brand=honey&stars=3")
            self.assertContains(page, "honey-three")
            self.assertNotContains(page, "water-five")
            self.assertEqual(self.client.get("/reviews/?brand=x&stars=99&page=zz").status_code, 200)
        self.client.login(username="boss", password="x-Strong-pass-1")
        url = "/dashboard/reviews/?status=published&brand=water&rating=5&source=sample&q=water"
        self.assertContains(self.client.get(url), "water-five")
        self.client.post("/dashboard/reviews/", {"action": "delete_samples"})
        self.assertEqual([r.comment for r in Review.objects.all()], ["honey-three"])


class ReviewedBugs(Base):
    """One test per problem found in the line-by-line review."""

    def clerk(self):
        User.objects.create_user("clerk", password="x-Strong-pass-1", is_staff=True)
        self.client.login(username="clerk", password="x-Strong-pass-1")

    def test_cart_count_ignores_dead_products(self):
        self.client.post(reverse("orders:cart_add", args=[self.water.pk]), {"qty": 2})
        self.assertEqual(self.client.post(reverse("orders:cart_update", args=[9999]), {"qty": 5}).status_code, 404)
        Product.objects.filter(pk=self.water.pk).update(is_active=False)
        self.assertEqual(self.client.get("/").context["cart_count"], 0)

    def test_phone_formats_are_one_customer(self):
        for raw in ("03001234567", "+92 300 1234567", "0092-300-1234567"):
            self.assertEqual(clean_phone(raw), "03001234567")

    def test_advance_tracker_follows_filters(self):
        other = City.objects.create(name="Multan")
        o = self.order()
        record_payment(o.pk, Decimal("100"), "cash", "advance")
        self.client.login(username="boss", password="x-Strong-pass-1")
        self.assertEqual(len(self.client.get("/dashboard/payments/").context["advances"]), 1)
        self.assertEqual(len(self.client.get(f"/dashboard/payments/?city={other.pk}").context["advances"]), 0)

    def test_clerk_sees_no_money_reports_and_cannot_email(self):
        self.order()
        self.clerk()
        for url in ["/dashboard/", "/dashboard/orders/", "/dashboard/customers/"]:
            page = self.client.get(url)
            for words in ("City-wise sales", "Sales trend", "<th>Due</th>", "<th>Value</th>", "id_payment_state"):
                self.assertNotContains(page, words)
        self.assertNotIn("Paid", self.client.get("/dashboard/orders/?export=csv").content.decode().splitlines()[0])
        self.assertNotContains(self.client.get("/dashboard/products/new/"), "id_notify")
        self.assertNotContains(self.client.get("/dashboard/banners/"), "id_notify")
