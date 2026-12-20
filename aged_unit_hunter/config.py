"""Load settings from a TOML file. Secrets come from environment variables only."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Salt / Rust Belt states plus the Plains states you called out. Edit in config.toml.
DEFAULT_EXCLUDED_STATES = [
    "CT", "DE", "IA", "IL", "IN", "MA", "MD", "ME", "MI", "MN", "ND", "NE",
    "NH", "NJ", "NY", "OH", "PA", "RI", "SD", "VT", "WI", "WV",
]


@dataclass
class CostModel:
    transport_per_mile: float = 1.10
    transport_minimum: float = 250.0
    # Close enough to send your own driver instead of a truck. Not free: driver time,
    # fuel, and a ride back. Set self_pickup_cost = 0 if you really treat it as free.
    self_pickup_within_miles: float = 175.0
    self_pickup_cost: float = 150.0
    pack: float = 0.0          # your internal pack per unit
    buy_fee: float = 0.0       # anything you pay to acquire (title, wire, etc.)


@dataclass
class Appraisal:
    """Josh's vAuto method: widen the radius until the comp set is big enough,
    retail at 95% of market average, $1,500 recon."""
    comp_radii: list[int] = field(default_factory=lambda: [250, 500, 800])
    min_comps: int = 10        # below this at the widest radius -> appraise by hand
    target_comps: int = 15     # stop widening once we have this many
    price_to_market: float = 0.95
    recon: float = 1500.0
    target_gross: float = 2500.0   # gross AFTER recon and shipping
    comp_mileage_band: int = 20000  # comps within +/- this many miles


@dataclass
class Settings:
    origin_zip: str
    origin_lat: float
    origin_lon: float
    radius_miles: int = 750
    min_days_on_market: int = 60
    excluded_states: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDED_STATES))
    buy_box_csv: str = "data/buy_box.csv"
    dealer_contacts_csv: str = "data/dealer_contacts.csv"
    db_path: str = "data/hunter.sqlite"
    outbox_dir: str = "outbox"
    dealer_cooldown_days: int = 14
    max_units_per_email: int = 6
    # Skip pitching if our number is more than this far under their ask. A $9k lowball
    # on a $35k truck burns the relationship for nothing. Still lands on the call sheet.
    max_spread_pct: float = 0.20
    include_offer_in_email: bool = True
    send_email: bool = False   # False = write drafts only. Flip on deliberately.
    company_name: str = "Always Auto"
    buyer_name: str = ""
    buyer_title: str = "Used Vehicle Buyer"
    buyer_phone: str = ""
    buyer_email: str = ""
    cost: CostModel = field(default_factory=CostModel)
    appraisal: Appraisal = field(default_factory=Appraisal)

    @property
    def marketcheck_api_key(self) -> str:
        key = os.environ.get("MARKETCHECK_API_KEY", "")
        if not key:
            raise RuntimeError("Set MARKETCHECK_API_KEY in the environment.")
        return key


def load_settings(path: str | Path) -> Settings:
    raw = tomllib.loads(Path(path).read_text())
    cost = CostModel(**raw.pop("cost", {}))
    appraisal = Appraisal(**raw.pop("appraisal", {}))
    s = Settings(**raw, cost=cost, appraisal=appraisal)
    s.excluded_states = [x.strip().upper() for x in s.excluded_states]
    return s
