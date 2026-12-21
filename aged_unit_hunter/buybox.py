"""Buying parameters ("buy box").

vAuto has no public API for your appraisal/stocking rules. Two ways to feed this:
  1. Export from vAuto Provision (Stocking Guide / Vehicle Lists -> Excel/CSV), then
     map columns to the header below. Re-export weekly; your box moves with the market.
  2. Maintain data/buy_box.csv by hand with the units you actually want.

CSV columns (header required):
  label, year_min, year_max, make, model, trim_contains, max_miles, max_price,
  target_retail, recon_estimate, target_gross

Retail basis comes from the comp-based appraisal (market avg x 95%). target_retail,
recon_estimate and target_gross are optional per-row OVERRIDES; leave blank to use the
[appraisal] defaults in config.toml. The dealer's asking price is never used as retail.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .models import Listing


@dataclass
class BuyRule:
    label: str
    year_min: int
    year_max: int
    make: str
    model: str = ""
    trim_contains: str = ""
    max_miles: int = 0
    max_price: float = 0
    target_retail: float = 0
    recon_estimate: float = 0   # 0 = use config default
    target_gross: float = 0     # 0 = use config default

    def matches(self, l: Listing) -> bool:
        if not (self.year_min <= l.year <= self.year_max):
            return False
        if l.make.lower() != self.make.lower():
            return False
        if self.model and l.model.lower() != self.model.lower():
            return False
        if self.trim_contains and self.trim_contains.lower() not in l.trim.lower():
            return False
        if self.max_miles and l.miles > self.max_miles:
            return False
        if self.max_price and l.price > self.max_price:
            return False
        return True

    def max_offer(self, retail: float, transport: float, s: Settings) -> float:
        recon = self.recon_estimate or s.appraisal.recon
        gross = self.target_gross or s.appraisal.gross_for(retail)
        offer = retail - recon - gross - transport - s.cost.pack - s.cost.buy_fee
        return round_down(offer, 100)


def round_down(x: float, step: int) -> float:
    return float(int(x // step) * step)


def _num(v: str, cast=float, default=0):
    v = (v or "").replace("$", "").replace(",", "").strip()
    return cast(v) if v else default


def load_buy_box(path: str | Path) -> list[BuyRule]:
    rules = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("make") or "").strip():
                continue
            rules.append(BuyRule(
                label=row.get("label") or f"{row['make']} {row.get('model', '')}".strip(),
                year_min=_num(row["year_min"], int),
                year_max=_num(row["year_max"], int),
                make=row["make"].strip(),
                model=(row.get("model") or "").strip(),
                trim_contains=(row.get("trim_contains") or "").strip(),
                max_miles=_num(row.get("max_miles"), int),
                max_price=_num(row.get("max_price")),
                target_retail=_num(row.get("target_retail")),
                recon_estimate=_num(row.get("recon_estimate")),
                target_gross=_num(row.get("target_gross")),
            ))
    return rules
