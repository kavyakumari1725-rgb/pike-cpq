"""
TESTS for the Pike CPQ app.
Run with:  python manage.py test

Three groups:
  1. EngineTests: the rules and the price maths
  2. Separation tests: changing the JSON data changes behaviour (task 5)
  3. QuoteScreenTests: the web page works
"""
import copy
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from cpq_engine import DictConfigStore, JsonConfigStore, MaterialLine, Order, QuoteEngine
from quotes.models import SavedQuote

# A fixed "today" so tests give the same result on any day
TODAY = date(2026, 12, 1)


def make_order(**changes):
    """A normal, valid order. Tests change one thing to try a rule.
    Default: Velvet 10 colours, 10cm swatches, 100 books, ring, standard cover, 30 days."""
    base = dict(
        customer="Test Ltd", project="Suite", lines=[MaterialLine("Velvet", 10)],
        swatch_size_cm=10, books=100, binding="Ring", cover="Standard",
        date_required=TODAY + timedelta(days=30), order_date=TODAY)
    base.update(changes)
    return Order(**base)


class EngineTests(TestCase):
    def setUp(self):
        self.engine = QuoteEngine()

    # ---------- 1. Rules ----------

    def test_valid_order_has_no_errors(self):
        msgs = self.engine.validate(make_order())
        self.assertFalse(any(m.level == "error" for m in msgs))

    def test_too_many_swatches_is_rejected(self):
        # 40 + 25 = 65 swatches, more than 60
        order = make_order(lines=[MaterialLine("Velvet", 40), MaterialLine("Linen", 25)])
        quote = self.engine.price(order)
        self.assertFalse(quote.can_quote)
        self.assertTrue(any("exceeds the limit" in m.message for m in quote.messages))

    def test_minimum_books(self):
        self.assertFalse(self.engine.price(make_order(books=5)).can_quote)

    def test_date_too_soon_is_rejected(self):
        self.assertFalse(self.engine.price(make_order(date_required=TODAY + timedelta(days=2))).can_quote)

    def test_leather_cannot_be_stitched(self):
        order = make_order(lines=[MaterialLine("Leather", 5)], binding="Stitched")
        self.assertFalse(self.engine.price(order).can_quote)

    def test_duplicate_material_lines_rejected(self):
        order = make_order(lines=[MaterialLine("Velvet", 3), MaterialLine("Velvet", 4)])
        self.assertFalse(self.engine.price(order).can_quote)

    # ---------- 2. Price maths ----------

    def test_material_cost_calculation(self):
        # 10 swatches x 100 books x 0.01 m2 x £18 x 1.15 waste = £207.00
        quote = self.engine.price(make_order())
        self.assertAlmostEqual(quote.breakdown["Materials (fabric incl. waste)"], 207.00, places=2)

    def test_components_cost_calculation(self):
        # 100 books x (£2.00 ring + £1.50 cover) + 1,000 swatches x £0.05 = £400.00
        quote = self.engine.price(make_order())
        self.assertAlmostEqual(quote.breakdown["Components (binding, covers, labels)"], 400.00, places=2)

    def test_quote_adds_margin_and_shipping(self):
        q = self.engine.price(make_order())
        self.assertAlmostEqual(q.margin, round(q.base_cost * 0.30, 2), places=1)   # 30% margin
        self.assertEqual(q.shipping, 25 + 100 * 0.50)                              # £25 + 50p per book
        self.assertAlmostEqual(q.total, q.base_cost + q.margin + q.shipping, places=1)

    def test_rush_fee_applied_under_14_days(self):
        normal = self.engine.price(make_order())
        rush = self.engine.price(make_order(date_required=TODAY + timedelta(days=10)))
        self.assertGreater(rush.breakdown["Rush fee"], 0)
        self.assertGreater(rush.total, normal.total)

    def test_more_colours_increase_complexity(self):
        low = self.engine.price(make_order(lines=[MaterialLine("Velvet", 10)]))
        high = self.engine.price(make_order(lines=[MaterialLine("Velvet", 40)]))
        self.assertEqual(low.complexity_label, "Low")
        self.assertEqual(high.complexity_label, "High")

    # ---------- 3. Rules and data are separate from code (task 5) ----------

    def test_changing_rule_data_changes_behaviour_without_code_change(self):
        store = JsonConfigStore()
        rules = copy.deepcopy(store.business_rules())
        rules["constraints"]["max_swatches_per_book"] = 8            # change ONLY the data
        engine = QuoteEngine(DictConfigStore(store.costing_data(), rules))
        self.assertFalse(engine.price(make_order()).can_quote)      # 10 swatches is now too many

    def test_changing_material_price_changes_quote(self):
        store = JsonConfigStore()
        costing = copy.deepcopy(store.costing_data())
        costing["materials_per_m2"]["Velvet"] = 36.00               # double the price
        engine = QuoteEngine(DictConfigStore(costing, store.business_rules()))
        self.assertAlmostEqual(engine.price(make_order()).breakdown["Materials (fabric incl. waste)"], 414.00, places=2)


class QuoteScreenTests(TestCase):
    def post_data(self, **changes):
        """What the browser sends when the designer clicks Calculate quote."""
        data = {
            "customer": "Comfy Sofas Ltd", "project": "Three-piece suite",
            "swatch_size_cm": "15", "books": "200", "binding": "Ring", "cover": "Standard",
            "date_required": (date.today() + timedelta(days=30)).isoformat(), "notes": "",
            "lines-TOTAL_FORMS": "4", "lines-INITIAL_FORMS": "0",
            "lines-MIN_NUM_FORMS": "0", "lines-MAX_NUM_FORMS": "4",
            "lines-0-material": "Velvet", "lines-0-colours": "8",
            "lines-1-material": "Linen", "lines-1-colours": "4",
        }
        data.update(changes)
        return data

    def test_quote_screen_loads(self):
        response = self.client.get(reverse("quote"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Calculate quote")

    def test_materials_dropdown_comes_from_config(self):
        response = self.client.get(reverse("quote"))
        for material in JsonConfigStore().costing_data()["materials_per_m2"]:
            self.assertContains(response, material)

    def test_valid_submission_shows_quote_and_saves(self):
        response = self.client.post(reverse("quote"), self.post_data())
        self.assertContains(response, "Quote total")
        self.assertEqual(SavedQuote.objects.count(), 1)

    def test_rule_breach_shows_error_and_does_not_save(self):
        response = self.client.post(reverse("quote"), self.post_data(**{"lines-0-colours": "70"}))
        self.assertContains(response, "exceeds the limit")
        self.assertEqual(SavedQuote.objects.count(), 0)

    def test_saved_quotes_and_config_pages_load(self):
        self.assertEqual(self.client.get(reverse("quote_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("config")).status_code, 200)