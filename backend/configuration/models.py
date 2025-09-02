from django.db import models
from django.utils.translation import gettext_lazy as _

class DynamicChoice(models.Model):
    """
    Stores dynamic choices for dropdowns and similar configurations.
    """
    location = models.CharField(
        _("Location Code"), 
        max_length=100, 
        help_text=_("Identifier for where this choice set is used (e.g., 'template_industry')"),
        db_index=True
    )
    display_value = models.CharField(
        _("Display Value"), 
        max_length=255, 
        help_text=_("The text shown to the user in the dropdown.")
    )
    stored_value = models.CharField(
        _("Stored Value"), 
        max_length=255, 
        help_text=_("The actual value saved to the database or used in logic."),
        db_index=True
    )
    order = models.IntegerField(
        _("Order"), 
        default=0, 
        help_text=_("Controls the order in which choices appear (lower numbers first).")
    )
    is_active = models.BooleanField(
        _("Is Active"), 
        default=True, 
        help_text=_("Uncheck this to disable this choice without deleting it.")
    )

    class Meta:
        verbose_name = _("Dynamic Choice")
        verbose_name_plural = _("Dynamic Choices")
        ordering = ['location', 'order', 'display_value']
        unique_together = [('location', 'stored_value')] # Ensure unique stored values per location

    def __str__(self):
        return f"{self.location}: {self.display_value} ({self.stored_value})" 