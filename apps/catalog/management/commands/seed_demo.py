"""Fills an EMPTY database with clearly fictional demo data."""
import random
import secrets
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.permissions import FINANCE_GROUP
from apps.banners.models import Banner
from apps.catalog.models import Bundle, Product, ProductView, StockMovement
from apps.catalog.management import demo_art
from apps.catalog.sample_reviews import add_sample_reviews
from apps.honey.models import HoneyBatch
from apps.orders.models import City, Customer, Order
from apps.orders.services import create_order
from apps.pages.models import FAQ, ContactMessage, PolicyPage, SiteSettings
from apps.payments.models import Expense, Payment
from apps.subscribers.models import Subscriber
from apps.water.models import BulkQuote, FiltrationStage, QualityTest

# slug: litres, cost, min, max, also sold one by one, tags
EXTRA = {
    "aquanile-19-litre": (19, 140, 1, 60, True, "Office, Home, Refill"),
    "aquanile-5-litre": (5, 140, 1, 200, True, "Home, Family, Best seller"),
    "aquanile-3-litre": (3, 100, 1, 0, True, "Home"),
    "aquanile-1-5-litre": ("1.5", 60, 1, 600, False, "Home, Event, Table"),
    "aquanile-1-litre": (1, 44, 1, 900, False, "Office, Event, Best seller"),
    "aquanile-half-litre": ("0.5", 27, 1, 1200, False, "Event, Travel, Office"),
    "natural-honey-1-kg": (0, 1650, 1, 20, True, "Family, Gift, Best seller"),
    "natural-honey-half-kg": (0, 880, 1, 30, True, "Home, Gift"),
    "natural-honey-pao": (0, 460, 1, 50, True, "Trial, Gift"),
}
# slug: (name, units, price)
BUNDLES = {
    "aquanile-19-litre": [("Office pack of 5", 5, 1400)],
    "aquanile-5-litre": [("Pack of 4", 4, 940)],
    "aquanile-1-5-litre": [("Pack of 6", 6, 620), ("Carton of 12", 12, 1200)],
    "aquanile-1-litre": [("Pack of 6", 6, 450), ("Carton of 12", 12, 860)],
    "aquanile-half-litre": [("Pack of 12", 12, 560), ("Carton of 24", 24, 1050)],
    "natural-honey-pao": [("Gift box of 3", 3, 1950)],
}

PRODUCTS = [
    # brand, name, slug, size, tagline, price, art, stock, reorder, featured, active
    ("water", "AquaNile 19 Litre", "aquanile-19-litre", "19 Litre", "Refill bottle for office and home", 300, "images/water/19l.svg", 1500, 60, True, True),
    ("water", "AquaNile 5 Litre", "aquanile-5-litre", "5 Litre", "Family pack", 250, "images/water/5l.svg", 900, 80, True, True),
    ("water", "AquaNile 3 Litre", "aquanile-3-litre", "3 Litre", "Hidden until the client confirms this size", 180, "images/water/3l.svg", 0, 40, False, False),
    ("water", "AquaNile 1.5 Litre", "aquanile-1-5-litre", "1.5 Litre", "Table size", 110, "images/water/1-5l.svg", 900, 50, True, True),
    ("water", "AquaNile 1 Litre", "aquanile-1-litre", "1 Litre", "Daily use", 80, "images/water/1l.svg", 1500, 100, True, True),
    ("water", "AquaNile Half Litre", "aquanile-half-litre", "Half Litre", "On the go", 50, "images/water/half.svg", 1800, 120, False, True),
    ("honey", "Natural Honey 1 KG", "natural-honey-1-kg", "1 KG", "Family jar", 2400, "images/honey/1kg.svg", 300, 20, True, True),
    ("honey", "Natural Honey Half KG", "natural-honey-half-kg", "Half KG", "Everyday jar", 1300, "images/honey/half.svg", 350, 25, True, True),
    ("honey", "Natural Honey Pao", "natural-honey-pao", "Pao", "Try-me jar (250 g)", 700, "images/honey/pao.svg", 400, 25, True, True),
]

FAQS = [
    ("water", "How do I place a bulk water order?", "Send the bulk quote form with bottle size, number of bottles, city and phone. Our team confirms the rate, any advance and the delivery date."),
    ("delivery", "Which cities do you deliver to?", "[Client: list the delivery cities and times]"),
    ("payments", "Can I pay in advance or on delivery?", "[Client: confirm the payment terms] We record cash, bank transfer and online payments."),
    ("honey", "Why has my honey turned grainy?", "Honey can crystallise over time. Place the closed jar in warm, not boiling, water."),
    ("delivery", "Can I change or cancel my order?", "Contact our team before the order is dispatched."),
    ("payments", "How do I get deals by email?", "Subscribe with your email and confirm the link we send you. You can unsubscribe at any time."),
]

POLICIES = {
    "returns": ("Returns policy", "DRAFT. The client must confirm times and conditions.\n\n1. Report a problem within [X hours] of delivery.\n\n2. Share the order number and photos.\n\n3. Our team replies within [X days].\n\n4. We replace or refund as agreed.\n\nCan be reported: broken seal on arrival, leaking or damaged item, wrong size or product."),
    "terms": ("Terms of use", "DRAFT for legal review.\n\nOrders: an order is confirmed after our team accepts it.\n\nPayments: cash, bank transfer and online. Some bulk orders need an advance.\n\nDelivery: times are estimates and depend on city and order size."),
    "privacy": ("Privacy policy", "DRAFT for legal review.\n\nWe use your details to process orders and answer messages. Marketing email goes only to confirmed subscribers, who can unsubscribe at any time."),
}


class Command(BaseCommand):
    help = "Load demo data into an empty database."

    def add_arguments(self, parser):
        parser.add_argument("--admin-password", help="Password for the demo admin (random if omitted)")

    @transaction.atomic
    def handle(self, *args, **options):
        if Product.objects.exists() or Order.objects.exists():
            raise CommandError("The database already has data. Demo data was not added.")
        rnd = random.Random(2026)
        now = timezone.now()
        today = timezone.localdate()

        SiteSettings.objects.update_or_create(pk=1, defaults=dict(
            phone="0300 0000000", email="info@example.com", address="Plot 00, Demo Industrial Area", city="Lahore",
            hours="Mon to Sat, 9 AM to 8 PM", whatsapp="920000000000", facebook_url="https://example.com/facebook",
            instagram_url="https://example.com/instagram", youtube_url="https://example.com/youtube",
            delivery_fee=150, free_delivery_over=10000, min_order_amount=300, opening_cash=50000))
        cities = [City.objects.create(name=n) for n in ("Lahore", "Karachi", "Islamabad", "Multan", "Faisalabad")]
        products = []
        for i, (brand, name, slug, size, tag, price, art, stock, reorder, featured, active) in enumerate(PRODUCTS):
            products.append(Product.objects.create(
                brand=brand, name=name, slug=slug, size=size, tagline=tag, price=price, default_art=art, stock=stock,
                reorder_level=reorder, is_featured=featured, is_active=active, sort_order=i,
                description=f"{name} from Nile Beverages & Foods. Demo description: add the real product details from the dashboard."))
            litres, cost, low, high, single, tags = EXTRA[slug]
            Product.objects.filter(pk=products[-1].pk).update(
                litres=Decimal(str(litres)), cost_price=cost, min_qty=low, max_qty=high,
                sell_single=single, tags=tags)
            products[-1].refresh_from_db()
            for order_no, (pack, units, pack_price) in enumerate(BUNDLES.get(slug, [])):
                Bundle.objects.create(product=products[-1], name=pack, bottles=units, price=pack_price, sort_order=order_no)
            StockMovement.log(products[-1].pk, stock, "opening", "Demo opening stock", at=now - timedelta(days=91))
        sellable = [p for p in products if p.is_active]

        customers = []
        for n in range(1, 31):
            customers.append(Customer.objects.create(
                name=f"Demo Customer {n:02d}", phone=f"0300000{n:04d}", address=f"Demo address {n}",
                city=rnd.choices(cities, weights=[42, 26, 18, 9, 5])[0], customer_type="bulk" if n % 5 == 0 else "retail"))

        ages = sorted((0 if n < 3 else rnd.randint(0, 89) for n in range(240)), reverse=True)  # oldest first
        for age in ages:
            placed = now - timedelta(days=age, minutes=rnd.randint(0, 300) if age else rnd.randint(0, 5))
            c = rnd.choice(customers)
            bulk = c.customer_type == "bulk"
            picks = rnd.sample(sellable, rnd.randint(1, 3))
            quantities = {p.pk: (rnd.randint(5, 30) if bulk else rnd.randint(1, 6)) if p.brand == "water" else rnd.randint(1, 3 if bulk else 2) for p in picks}
            packs = {}
            for product in picks:
                if not product.sell_single:
                    wanted = quantities.pop(product.pk)
                    pack = rnd.choice(list(product.bundles.all()))
                    packs[pack.pk] = max(1, wanted // pack.bottles)
            order = create_order(name=c.name, phone=c.phone, city=c.city, address=c.address, quantities=quantities, bundles=packs, placed_at=placed,
                                 schedule=rnd.choice(["once", "once", "weekly", "monthly"]))
            paid_day = timezone.localtime(placed).date()
            if age > 6:
                status = rnd.choices(["delivered", "completed", "cancelled"], weights=[88, 7, 5])[0]
            else:
                status = rnd.choices(["pending", "completed", "delivered"], weights=[50, 25, 25])[0]
            if status == "cancelled":
                for item in order.items.all():
                    Product.objects.filter(pk=item.product_id).update(stock=item.product.stock + item.quantity)
                    StockMovement.log(item.product_id, item.quantity, "cancel", order.number, at=placed)
            else:
                roll = rnd.random()
                method = rnd.choices(["cash", "bank", "online"], weights=[45, 36, 19])[0]
                if roll < (0.82 if status == "delivered" else 0.3):
                    Payment.objects.create(order=order, amount=order.total, method=method, kind="full", paid_on=paid_day)
                elif roll < 0.92:
                    part = (order.total * Decimal("0.4")).quantize(Decimal("1"))
                    Payment.objects.create(order=order, amount=part, method=method,
                                           kind="partial" if status == "delivered" else "advance", paid_on=paid_day)
            order.status = status
            order.assigned_to = f"Demo Rider {rnd.randint(1, 3)}" if status in ("completed", "delivered") else ""
            order.save(update_fields=["status", "assigned_to"])

        # Leave some items low so the alerts have something to show
        for slug, left in (("natural-honey-1-kg", 6), ("aquanile-1-5-litre", 38)):
            product = Product.objects.get(slug=slug)
            Product.objects.filter(pk=product.pk).update(stock=left)
            StockMovement.log(product.pk, left - product.stock, "adjust", "Demo stock count")
        for product in sellable:
            total = 0
            for back in range(60):
                count = rnd.randint(1, 18)
                total += count
                ProductView.objects.create(product=product, day=today - timedelta(days=back), count=count)
            Product.objects.filter(pk=product.pk).update(views=total)

        for month in range(3):
            base = today - timedelta(days=month * 30)
            for category, brand, vendor, amount, offset, method in [
                    ("packaging", "water", "Demo Bottle Supplier", 38000, 3, "bank"), ("electricity", "water", "Demo Power Bill", 21000, 8, "bank"),
                    ("salaries", "shared", "Demo Staff", 52000, 1, "cash"), ("delivery", "shared", "Demo Fuel Station", 6000, 0, "cash"),
                    ("delivery", "shared", "Demo Fuel Station", 6500, 14, "cash"), ("maintenance", "water", "Demo Filter Service", 9000, 18, "online"),
                    ("honey_stock", "honey", "Demo Beekeeper", 64000, 10, "bank")]:
                Expense.objects.create(date=base - timedelta(days=offset), category=category, brand=brand, vendor=vendor, amount=amount, method=method)

        for order_no, (title, subtitle, brand, art, deal, days) in enumerate([
                ("Water for homes and offices", "Order by the bottle. Bundle prices apply automatically.", "water", ((4, 42, 73), (14, 140, 200)), False, 30),
                ("Winter honey warmth", "Demo offer on Natural Honey jars.", "honey", ((74, 40, 6), (214, 140, 24)), False, 30),
                ("19 Litre office bundle", "Demo deal: 5 refill bottles together at a lower price.", "water", ((6, 70, 60), (30, 150, 130)), True, 2)]):
            banner = Banner(title=title, subtitle=subtitle, brand=brand, sort_order=order_no, is_deal_of_day=deal,
                            starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=days))
            banner.image.save(f"demo-{order_no}.jpg", demo_art.banner(f"demo-{order_no}.jpg", *art, brand), save=False)
            banner.save()

        for i, (title, summary) in enumerate([
                ("Source water", "Raw water is drawn and held in a closed tank."), ("Sediment filter", "Removes sand, rust and visible particles."),
                ("Carbon filter", "Reduces chlorine, odour and taste issues."), ("RO membranes", "Pushes water through a very fine membrane."),
                ("UV + Ozone", "Disinfection before filling."), ("Mineral balance", "Minerals adjusted for taste."),
                ("Fill and seal", "Bottles are rinsed, filled and capped."), ("Check and dispatch", "Batch check, labelling and delivery.")], 1):
            FiltrationStage.objects.create(order=i, title=title, summary=summary)
        for name in ("TDS", "pH", "Hardness", "Microbial test"):
            QualityTest.objects.create(name=name)
        HoneyBatch.objects.create(batch_number="DEMO-001", region="[Demo region]", harvest_month="[Demo month]")
        for i, (topic, q, a) in enumerate(FAQS):
            FAQ.objects.create(topic=topic, question=q, answer=a, order=i)
        for slug, (title, body) in POLICIES.items():
            PolicyPage.objects.create(slug=slug, title=title, body=body)
        for n in range(1, 13):
            Subscriber.objects.create(email=f"demo{n:02d}@example.com", confirmed=n <= 10)
        big = Product.objects.get(slug="aquanile-19-litre")
        BulkQuote.objects.create(name="Demo Office", phone="03000009001", city="Lahore", product=big, bottles=40, litres=760, customer_type="office", frequency="weekly")
        BulkQuote.objects.create(name="Demo Event Planner", phone="03000009002", city="Multan", product=Product.objects.get(slug="aquanile-half-litre"), bottles=600, litres=300, customer_type="event", frequency="once")
        ContactMessage.objects.create(name="Demo Visitor", phone="03000009003", message="Demo message: do you deliver to offices on Saturday?")
        add_sample_reviews(sellable, per_product=4)
        Group.objects.get_or_create(name=FINANCE_GROUP)

        password = options["admin_password"] or secrets.token_urlsafe(10)
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", password)
            self.stdout.write(f"Admin login -> username: admin  password: {password}")
        self.stdout.write(self.style.SUCCESS(f"Demo data ready: {Order.objects.count()} orders."))
