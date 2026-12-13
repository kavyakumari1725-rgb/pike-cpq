"""
FORMS: collect what the designer types and check the TYPES are right
(e.g. number of books must be a number).
The dropdown options are read from costing_data.json, so a new material
added to the JSON appears in the dropdown automatically.
"""
from datetime import date, timedelta

from django import forms
from django.forms import formset_factory

from cpq_engine import JsonConfigStore


def _choices(keys):
    """Turn a list of names into dropdown options: [("Velvet", "Velvet"), ...]"""
    return [(k, k) for k in keys]


class OrderForm(forms.Form):
    """The main order details."""
    customer = forms.CharField(max_length=120, initial="Comfy Sofas Ltd")
    project = forms.CharField(max_length=120, required=False, initial="Three-piece suite launch")
    swatch_size_cm = forms.TypedChoiceField(label="Swatch size (cm)", coerce=int)
    books = forms.IntegerField(label="Number of sample books", min_value=1, initial=200)
    binding = forms.ChoiceField()
    cover = forms.ChoiceField()
    date_required = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    notes = forms.CharField(label="Other requirements", required=False,
                            widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Fill the dropdowns from the price list (NOT typed here)
        data = JsonConfigStore().costing_data()
        self.fields["swatch_size_cm"].choices = [(s, f"{s} cm") for s in data["swatch_sizes_cm"]]
        self.fields["swatch_size_cm"].initial = 15
        self.fields["binding"].choices = _choices(data["binding_per_book"])
        self.fields["binding"].initial = "Ring"
        self.fields["cover"].choices = _choices(data["cover_per_book"])
        self.fields["date_required"].initial = date.today() + timedelta(days=30)


class MaterialLineForm(forms.Form):
    """One row: a material and how many colours."""
    material = forms.ChoiceField(required=False)
    colours = forms.IntegerField(label="Number of colours", min_value=1, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        data = JsonConfigStore().costing_data()
        self.fields["material"].choices = [("", "-- choose material --")] + _choices(data["materials_per_m2"])

    def clean(self):
        """If one box in the row is filled, the other must be too."""
        cleaned = super().clean()
        material, colours = cleaned.get("material"), cleaned.get("colours")
        if material and not colours:
            self.add_error("colours", "Enter the number of colours.")
        if colours and not material:
            self.add_error("material", "Choose a material.")
        return cleaned


# A "formset" = several MaterialLineForms together (4 rows on the screen)
MaterialLineFormSet = formset_factory(MaterialLineForm, extra=4, max_num=4)