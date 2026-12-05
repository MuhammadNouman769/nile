from django.contrib import admin
from .models import FiltrationStage, QualityTest, BulkQuote

admin.site.register([FiltrationStage, QualityTest, BulkQuote])
