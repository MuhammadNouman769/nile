from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class BannerQuerySet(models.QuerySet):
    def live(self):
        now = timezone.now()
        return self.filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now), is_active=True, starts_at__lte=now)


class Banner(models.Model):
    title = models.CharField(max_length=100)
    subtitle = models.CharField(max_length=160, blank=True)
    brand = models.CharField(max_length=10, choices=[("water", "Water"), ("honey", "Honey"), ("both", "Both")], default="both")
    image = models.ImageField(upload_to="banners/", blank=True, help_text="Wide photo, about 1600×600, JPG/PNG/WebP, up to 5 MB")
    button_text = models.CharField(max_length=30, blank=True, default="Shop now")
    link = models.CharField(max_length=200, blank=True, help_text="Page to open, e.g. /water/ (empty = brand store)")
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_deal_of_day = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    objects = BannerQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "-starts_at"]

    def __str__(self):
        return self.title

    @staticmethod
    def safe_link(link):
        return link.startswith("https://") or (link.startswith("/") and not link.startswith("//") and "\\" not in link)

    @property
    def target(self):
        if self.link and self.safe_link(self.link):
            return self.link
        return {"water": "/water/", "honey": "/honey/"}.get(self.brand, "/deals/")

    def clean(self):
        if self.link and not self.safe_link(self.link):
            raise ValidationError({"link": "Use a page path like /water/ or a full https:// address."})
        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "End must be after start."})
