"""Dummy reviews for development. Every one is flagged is_demo, is labelled "Sample" on screen,
and is hidden from the public when DEBUG is off."""
from datetime import timedelta
from django.utils import timezone
from .models import Review

TEXT = {
    "water": [
        (5, "Seal was intact and the water tasted clean. Delivery came on the promised day."),
        (4, "Good size for home use. I would like an evening delivery slot as well."),
        (5, "Ordering was easy and the bottles were packed neatly."),
        (4, "Taste is light and fresh. One bottle label was slightly torn."),
        (3, "Water was fine but delivery was later than I expected."),
        (5, "We keep these for guests and office meetings. No complaints."),
        (4, "The rider called before arriving, which helped a lot."),
        (5, "Handy size to carry to school and the office."),
        (4, "Bottles arrived clean and the caps were tight."),
        (5, "Reordering took only a couple of minutes."),
        (3, "One bottle had a small dent, but nothing leaked."),
        (5, "Stock lasted our shop the whole week."),
    ],
    "honey": [
        (5, "Rich aroma and a smooth taste. The jar was packed safely."),
        (4, "Lovely with warm milk. I wish there were a bigger family pack."),
        (5, "The small jar was a nice way to try it before ordering more."),
        (4, "Good thickness and flavour. The lid was a little tight."),
        (3, "Taste was good, but it turned grainy after some weeks."),
        (5, "Used it at breakfast all week. Will order again."),
        (4, "Nice colour and a mild floral taste."),
        (5, "Gave a jar as a gift and the packing looked good."),
        (4, "Pours well and goes nicely on parathas."),
    ],
}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def add_sample_reviews(products, per_product=3):
    now, n = timezone.now(), 0
    used = {brand: 0 for brand in TEXT}
    for product in products:
        pool = TEXT[product.brand]
        for k in range(per_product):
            rating, comment = pool[used[product.brand] % len(pool)]
            used[product.brand] += 1
            Review.objects.create(
                product=product, name=f"Sample Customer {LETTERS[n % 26]}", rating=rating, comment=comment,
                approved=True, is_demo=True, is_featured=(k == 0 and rating == 5),
                reply="Sample reply: thank you for the feedback. Our team will look into it." if rating == 3 else "",
                created_at=now - timedelta(days=2 + n * 3))
            n += 1
    # Two waiting for approval, so the moderation screen has something to do.
    for product in (products[0], products[-1]):
        Review.objects.create(product=product, name="Sample Pending Reviewer", rating=4, is_demo=True,
                              comment="This sample review is waiting for approval in the dashboard.")
