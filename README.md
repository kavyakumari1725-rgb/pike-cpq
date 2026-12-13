# Pike Textiles: Configure-Price-Quote (CPQ) Prototype

A web prototype for the University of Suffolk and Pike Textiles KTP technical task.

A Pike designer configures a sample book for a customer (materials, number of colours,
swatch size, number of books, binding, cover, date required and other requirements).
The system checks Pike's business rules, then calculates a quote from materials, volume,
complexity, worker time and machine time, and adds a margin and shipping.

**Live app:** https://pike-cpq.onrender.com
**Repository:** https://github.com/kavyakumari1725-rgb/pike-cpq

> The free Render plan sleeps when unused, so the first visit may take 30 to 60 seconds to load.

## Screens

| URL | Screen |
|---|---|
| `/` | **New quote**: configure the order and get a priced quote (main screen) |
| `/quotes/` | Saved quotes |
| `/configuration/` | Read-only view of the current rules and costing data |

## Run it locally

**Windows (one click):** double-click `run_windows.bat`, then open http://127.0.0.1:8000

**Manual:**
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

## Run the tests

```bash
python manage.py test
```
18 tests cover the business rules, the cost calculations, the separation of data
from code, and the quote screen. GitHub Actions runs them on every push.

## Project structure

```
config/
  business_rules.json   <- RULES: limits, complexity bands, rush rule, margin
  costing_data.json     <- DATA: material prices, rates, times, shipping
cpq_engine/             <- pure Python engine, no web code
  config_store.py       <- where rules/data come from (JSON now, database at scale)
  engine.py             <- validate() checks rules, price() calculates the quote
quotes/                 <- Django app: forms, views, templates, model, tests
pike_cpq/               <- Django project settings
.github/workflows/      <- GitHub Actions CI
render.yaml             <- Render deployment
```

## Separating rules, data and interface

- **Interface** (`quotes/`) only collects input and shows results.
- **Engine** (`cpq_engine/engine.py`) holds the logic, but no prices or limits.
- **Rules and data** live in `config/*.json`. Dropdown options (materials, sizes,
  bindings, covers) are also built from this data.

Example: change `max_swatches_per_book` from 60 to 50 in `business_rules.json` and the
app enforces the new limit with no code change. Two tests prove this.

**At scale:** the JSON files would move into versioned database tables maintained through
an admin screen, with an approval step for changes. Because the engine only talks to a
`ConfigStore`, this means adding a `DatabaseConfigStore`, with no change to the engine or screens.

## Cost model (estimated values)

| Cost | Calculation |
|---|---|
| Materials | colours x books x swatch area (m²) x price per m² x (1 + 15% waste) |
| Components | books x (binding + cover) + swatches x books x label cost |
| Machine time | (0.25 min cut per swatch x pieces + 15 min set-up per colour) x £30/h |
| Worker time | (0.4 min mount per swatch x pieces + 3 min per book + 30 min per colour) x £16/h |
| Complexity | Low / Medium / High by swatch count, +5% per extra material |
| Rush fee | +20% if required in under 14 days |
| Margin | 30% of base cost |
| Shipping | £25 + £0.50 per book |

**Example:** Velvet 8 colours + Linen 4 colours, 15cm, 200 books, ring binding, standard
cover, 30 days: **£3,831.79** (£19.16 per book).

## Technology

Python 3.12, Django 6.1, SQLite, WhiteNoise, Gunicorn, GitHub Actions, Render.

