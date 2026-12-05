from django.db import models


class HoneyBatch(models.Model):
    batch_number = models.CharField(max_length=30, unique=True)
    region = models.CharField(max_length=120)
    harvest_month = models.CharField(max_length=40)
    packed_on = models.DateField(null=True, blank=True)
    lab_report = models.FileField(upload_to="uploads/lab/", blank=True)

    def __str__(self):
        return self.batch_number
