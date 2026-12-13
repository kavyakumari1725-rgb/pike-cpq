"""
VIEWS: connect the screen to the engine.
No prices or rules here. The view builds an Order, asks the engine
for a Quote, saves it, and shows it on the page.
"""
from django.shortcuts import render

from cpq_engine import JsonConfigStore, MaterialLine, Order, QuoteEngine

from .forms import MaterialLineFormSet, OrderForm
from .models import SavedQuote

# Example rows shown when the page first opens
INITIAL_LINES = [{"material": "Velvet", "colours": 8}, {"material": "Linen", "colours": 4}]


def quote_view(request):
    """The main New quote screen."""
    quote, saved = None, None

    if request.method == "POST":                     # the designer clicked "Calculate quote"
        form = OrderForm(request.POST)
        lines = MaterialLineFormSet(request.POST, prefix="lines")

        if form.is_valid() and lines.is_valid():
            d = form.cleaned_data
            # Keep only the material rows that were filled in
            material_lines = [MaterialLine(l["material"], l["colours"])
                              for l in lines.cleaned_data if l.get("material") and l.get("colours")]

            # Build the Order for the engine
            order = Order(
                customer=d["customer"], project=d["project"], lines=material_lines,
                swatch_size_cm=d["swatch_size_cm"], books=d["books"], binding=d["binding"],
                cover=d["cover"], date_required=d["date_required"], notes=d["notes"])

            # Ask the engine: check rules + calculate price
            quote = QuoteEngine().price(order)

            # Save only if a price was issued (no errors)
            if quote.can_quote:
                saved = SavedQuote.objects.create(
                    customer=order.customer, project=order.project,
                    configuration={
                        "lines": [{"material": l.material, "colours": l.colours} for l in material_lines],
                        "swatch_size_cm": order.swatch_size_cm, "binding": order.binding,
                        "cover": order.cover, "notes": order.notes},
                    breakdown=quote.breakdown, total_swatches=order.total_swatches,
                    books=order.books, date_required=order.date_required,
                    base_cost=quote.base_cost, margin=quote.margin,
                    shipping=quote.shipping, total=quote.total)
    else:                                            # the page is opened for the first time
        form = OrderForm()
        lines = MaterialLineFormSet(prefix="lines", initial=INITIAL_LINES)

    return render(request, "quotes/quote_form.html",
                  {"form": form, "lines": lines, "quote": quote, "saved": saved})


def quote_list(request):
    """Saved quotes page: the last 50 quotes."""
    return render(request, "quotes/quote_list.html", {"quotes": SavedQuote.objects.all()[:50]})


def config_view(request):
    """Read-only page showing the current rules and prices from the JSON files."""
    store = JsonConfigStore()
    return render(request, "quotes/config.html",
                  {"costing": store.costing_data(), "rules": store.business_rules()})