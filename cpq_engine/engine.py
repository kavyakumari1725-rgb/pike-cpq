"""
CPQ ENGINE: Configure, Price, Quote for Pike sample books.

No web code here. The engine takes an Order, checks it against the
business rules, and calculates the price.
All numbers come from the ConfigStore, never typed into this file.
"""
from dataclasses import dataclass, field
from datetime import date
from math import ceil

from .config_store import ConfigStore, JsonConfigStore


# ---------- What the designer fills in ----------

@dataclass
class MaterialLine:
    """One row of the materials table, e.g. Velvet with 8 colours."""
    material: str
    colours: int


@dataclass
class Order:
    """The whole order the designer configures."""
    customer: str
    project: str
    lines: list               # a list of MaterialLine
    swatch_size_cm: int
    books: int
    binding: str
    cover: str
    date_required: date
    notes: str = ""
    order_date: date = field(default_factory=date.today)

    @property
    def total_swatches(self):
        """Swatches in ONE book = all the colours added together.
        Example: Velvet 8 + Linen 4 = 12 swatches per book."""
        return sum(line.colours for line in self.lines)

    @property
    def lead_time_days(self):
        """How many days until the customer needs it."""
        return (self.date_required - self.order_date).days


# ---------- A message from a rule ----------

@dataclass
class RuleMessage:
    level: str      # "error" = cannot quote, "warning" = check it, "info" = just so you know
    message: str


# ---------- The result: a priced quote ----------

@dataclass
class Quote:
    can_quote: bool        # False if any rule gave an ERROR
    messages: list         # all rule messages (errors, warnings)
    breakdown: dict        # each cost line, e.g. {"Materials": 993.60, ...}
    complexity_label: str  # Low / Medium / High
    base_cost: float       # cost before margin and shipping
    margin: float          # Pike's profit
    shipping: float        # delivery cost
    total: float           # final quote
    price_per_book: float  # total divided by number of books


# ---------- The engine ----------

class QuoteEngine:
    def __init__(self, store: ConfigStore = None):
        # If no store is given, read the JSON files
        self.store = store or JsonConfigStore()

    # ================= CONFIGURE: check the rules =================

    def validate(self, order: Order):
        """CONFIGURE step: check the order against every rule.
        Returns a list of RuleMessages (empty list = all good)."""
        costing = self.store.costing_data()
        rules = self.store.business_rules()
        c = rules["constraints"]
        msgs = []

        # Rule: at least one material with at least one colour
        if not order.lines or order.total_swatches < 1:
            msgs.append(RuleMessage("error", "Add at least one material with at least one colour."))

        # Rule: every material must exist in the price list, with 1+ colours
        for line in order.lines:
            if line.material not in costing["materials_per_m2"]:
                msgs.append(RuleMessage("error", f"Unknown material: {line.material}."))
            if line.colours < 1:
                msgs.append(RuleMessage("error", f"{line.material}: number of colours must be at least 1."))

        # Rule: the same material should not be entered twice
        materials = [l.material for l in order.lines]
        if len(materials) != len(set(materials)):
            msgs.append(RuleMessage("error", "Each material should appear only once. Combine the colours into one line."))

        # Rule: a book can only hold so many swatches
        if order.total_swatches > c["max_swatches_per_book"]:
            msgs.append(RuleMessage(
                "error",
                f"{order.total_swatches} swatches exceeds the limit of {c['max_swatches_per_book']} per sample book. "
                "Reduce colours or split into two books."))

        # Rule: order size must be in range
        if order.books < c["min_books"]:
            msgs.append(RuleMessage("error", f"Minimum order is {c['min_books']} books."))
        if order.books > c["max_books"]:
            msgs.append(RuleMessage("error", f"Orders over {c['max_books']} books need a manual quote."))

        # Rule: size, binding and cover must be ones Pike offers
        if order.swatch_size_cm not in costing["swatch_sizes_cm"]:
            msgs.append(RuleMessage("error", f"Swatch size {order.swatch_size_cm}cm is not available."))
        if order.binding not in costing["binding_per_book"]:
            msgs.append(RuleMessage("error", f"Unknown binding: {order.binding}."))
        if order.cover not in costing["cover_per_book"]:
            msgs.append(RuleMessage("error", f"Unknown cover: {order.cover}."))

        # Rule: enough time to make it (error), or a rush order (warning)
        if order.lead_time_days < c["min_lead_time_days"]:
            msgs.append(RuleMessage(
                "error", f"Date required is too soon. Minimum lead time is {c['min_lead_time_days']} days."))
        elif order.lead_time_days < rules["rush"]["days_threshold"]:
            msgs.append(RuleMessage(
                "warning",
                f"Rush order: under {rules['rush']['days_threshold']} days, so a "
                f"{rules['rush']['fee_percent']}% rush fee is added."))

        # Rule: material + binding pairs that don't work (from the rule book)
        for combo in rules["incompatible_combinations"]:
            if combo["material"] in materials and combo["binding"] == order.binding:
                msgs.append(RuleMessage(combo["level"], combo["message"]))

        # Rule: many big swatches = heavy book (warning only)
        if (order.total_swatches > c["heavy_book_swatch_count"]
                and order.swatch_size_cm >= c["heavy_book_swatch_size_cm"]):
            msgs.append(RuleMessage("warning", "Heavy book: many large swatches. Check binding strength with production."))

        return msgs

    # ================= PRICE: work out how hard the job is =================

    def _complexity(self, order, rules):
        """Find how hard the job is.
        More swatches = harder. Each extra material type adds a bit more."""
        bands = sorted(rules["complexity_bands"], key=lambda b: b["max_swatches"])
        # Pick the first band where the swatch count fits (e.g. 12 swatches -> "Low")
        band = next((b for b in bands if order.total_swatches <= b["max_swatches"]), bands[-1])
        # Velvet + Linen = 2 materials, so 1 extra material
        extra_materials = max(len(order.lines) - 1, 0)
        multiplier = band["multiplier"] + extra_materials * rules["extra_complexity_per_additional_material"]
        return band["label"], round(multiplier, 4)

    # ================= PRICE + QUOTE: add up the bill =================

    def price(self, order):
        """PRICE and QUOTE steps: check rules first, then add up the bill."""

        # 1. Check the rules. If any ERROR, stop: no price.
        messages = self.validate(order)
        if any(m.level == "error" for m in messages):
            return Quote(False, messages, {}, "", 0, 0, 0, 0, 0)

        # 2. Get the price list and rule book
        costing = self.store.costing_data()
        rules = self.store.business_rules()
        t = costing["times_minutes"]

        # 3. Useful numbers
        swatch_area_m2 = (order.swatch_size_cm / 100) ** 2        # 15cm -> 0.15 x 0.15 = 0.0225 m2
        waste = 1 + costing["fabric_waste_percent"] / 100          # 15% -> 1.15
        pieces = order.total_swatches * order.books                # every book has every swatch
        colours = order.total_swatches                             # each colour needs a set-up

        # 4. MATERIALS: for each fabric, colours x books x area x price x waste
        materials = sum(
            line.colours * order.books * swatch_area_m2 * costing["materials_per_m2"][line.material] * waste
            for line in order.lines)

        # 5. COMPONENTS: binding + cover for every book, plus a label for every swatch
        components = order.books * (costing["binding_per_book"][order.binding]
                                    + costing["cover_per_book"][order.cover]) \
            + pieces * costing["label_per_swatch"]

        # 6. TIME in minutes
        machine_minutes = pieces * t["machine_cut_per_swatch"] + colours * t["machine_setup_per_colour"]
        labour_minutes = (pieces * t["labour_mount_per_swatch"]
                          + order.books * t["labour_assembly_per_book"]
                          + colours * t["labour_setup_per_colour"])

        # 7. Turn minutes into money (minutes / 60 = hours, x hourly rate)
        machine = machine_minutes / 60 * costing["machine_rate_per_hour"]
        labour = labour_minutes / 60 * costing["labour_rate_per_hour"]

        # 8. DIRECT COST = everything we actually spend
        direct = materials + components + machine + labour

        # 9. COMPLEXITY: harder jobs cost more (e.g. x1.05 = 5% extra)
        complexity_label, multiplier = self._complexity(order, rules)
        complexity_uplift = direct * (multiplier - 1)

        # 10. RUSH FEE if needed soon (e.g. under 14 days = +20%)
        rush_fee = 0.0
        if order.lead_time_days < rules["rush"]["days_threshold"]:
            rush_fee = (direct + complexity_uplift) * rules["rush"]["fee_percent"] / 100

        # 11. BASE COST, then add MARGIN and SHIPPING
        base = direct + complexity_uplift + rush_fee
        margin = base * rules["margin_percent"] / 100
        shipping = costing["shipping"]["base"] + order.books * costing["shipping"]["per_book"]
        total = base + margin + shipping

        # 12. Breakdown for the screen (hours rounded up to 1 decimal place)
        breakdown = {
            "Materials (fabric incl. waste)": materials,
            "Components (binding, covers, labels)": components,
            f"Machine time ({ceil(machine_minutes / 60 * 10) / 10} h)": machine,
            f"Worker time ({ceil(labour_minutes / 60 * 10) / 10} h)": labour,
            f"Complexity uplift ({complexity_label}, x{multiplier})": complexity_uplift,
            "Rush fee": rush_fee,
        }
        breakdown = {k: round(v, 2) for k, v in breakdown.items()}

        return Quote(
            can_quote=True,
            messages=messages,
            breakdown=breakdown,
            complexity_label=complexity_label,
            base_cost=round(base, 2),
            margin=round(margin, 2),
            shipping=round(shipping, 2),
            total=round(total, 2),
            price_per_book=round(total / order.books, 2),
        )