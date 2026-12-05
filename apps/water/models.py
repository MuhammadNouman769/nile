from django.db import models


class FiltrationStage(models.Model):
    order = models.PositiveIntegerField()
    title = models.CharField(max_length=80)
    summary = models.CharField(max_length=200)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return f"{self.order}. {self.title}"


class QualityTest(models.Model):
    name = models.CharField(max_length=60)
    result = models.CharField(max_length=60, blank=True)
    limit = models.CharField(max_length=60, blank=True)
    tested_on = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.name


class BulkQuote(models.Model):
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)
    city = models.CharField(max_length=60)
    product = models.ForeignKey("catalog.Product", verbose_name="Bottle size", null=True, blank=True, on_delete=models.SET_NULL)
    bottles = models.PositiveIntegerField("Number of bottles", default=0)
    frequency = models.CharField("How often", max_length=10, default="weekly", choices=[
        ("once", "One time"), ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")])
    litres = models.PositiveIntegerField(default=0, editable=False)
    customer_type = models.CharField(max_length=20, choices=[(x, x.title()) for x in ("home", "office", "shop", "event", "factory")])
    handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
