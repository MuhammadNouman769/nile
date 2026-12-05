from django.db.models import Count


def summary(qs):
    """Average and star breakdown for a queryset of visible reviews."""
    counts = dict(qs.order_by().values_list("rating").annotate(n=Count("id")))
    total = sum(counts.values())
    average = sum(star * n for star, n in counts.items()) / total if total else 0
    bars = [{"star": s, "count": counts.get(s, 0), "pct": round(counts.get(s, 0) * 100 / total) if total else 0}
            for s in range(5, 0, -1)]
    return {"total": total, "average": round(average, 1), "stars": round(average), "bars": bars,
            "has_sample": qs.filter(is_demo=True).exists()}


def block(qs, limit=3):
    """Template context for includes/reviews.html."""
    return {"items": list(qs[:limit]), **summary(qs)}
