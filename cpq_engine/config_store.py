"""
CONFIG STORE: where the rules and prices come from.

The engine never opens files itself. It asks a "ConfigStore" for:
  - costing_data()   -> the price list
  - business_rules() -> the rule book

Today the store reads two JSON files.
At scale, we could write a DatabaseConfigStore with the SAME two methods,
and the engine would not need to change at all.
"""
import json
from pathlib import Path

# The "config" folder sits next to the "cpq_engine" folder
DEFAULT_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class ConfigStore:
    """The 'shape' every store must have: two methods."""

    def costing_data(self) -> dict:
        raise NotImplementedError

    def business_rules(self) -> dict:
        raise NotImplementedError


class JsonConfigStore(ConfigStore):
    """Reads the two JSON files from the config folder."""

    def __init__(self, config_dir=DEFAULT_CONFIG_DIR):
        self.config_dir = Path(config_dir)

    def _load(self, filename):
        with open(self.config_dir / filename, encoding="utf-8") as f:
            return json.load(f)

    def costing_data(self):
        return self._load("costing_data.json")

    def business_rules(self):
        return self._load("business_rules.json")


class DictConfigStore(ConfigStore):
    """Keeps rules and prices in memory. Used in tests to try different values."""

    def __init__(self, costing, rules):
        self._costing = costing
        self._rules = rules

    def costing_data(self):
        return self._costing

    def business_rules(self):
        return self._rules