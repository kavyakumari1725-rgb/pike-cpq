"""
MODEL: what we save in the database.
Every issued quote is stored so Pike has a history (audit trail).
"""
from django.db import models


class SavedQuote(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)    # filled in automatically
    customer = models.CharField(max_length=120)
    project = models.CharField(max_length=120, blank=True)
    configuration = models.JSONField()   # the order exactly as configured (materials, size, binding...)
    breakdown = models.JSONField()       # the cost lines at the time of quoting
    total_swatches = models.PositiveIntegerField()
    books = models.PositiveIntegerField()
    date_required = models.DateField()
    base_cost = models.DecimalField(max_digits=12, decimal_places=2)
    margin = models.DecimalField(max_digits=12, decimal_places=2)
    shipping = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["-created_at"]       # newest quotes first

    def __str__(self):
        return f"Q{self.pk:05d} {self.customer} £{self.total}"