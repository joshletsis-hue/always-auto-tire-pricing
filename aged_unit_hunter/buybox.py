"""Buying parameters ("buy box").

vAuto has no public API for your appraisal/stocking rules. Two ways to feed this:
  1. Export from vAuto Provision (Stocking Guide / Vehicle Lists -> Excel/CSV), then
     map columns to the header below. Re-export weekly; your box moves with the market.
  2. Maintain data/buy_box.csv by hand with the units you actually want.

CSV columns (header required):
  label, year_min, year_max, make, model, trim_contains, max_miles, max_price,
  target_retail, recon_estimate, target_gross

target_retail = what YOU will retail it for (vAuto market avg x your price-to-market).
Leave blank and the dealer's asking price is used as the retail basis, which is lazy
and will make you overpay; fill it in.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .config import CostModel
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
    recon_estimate: float = 1200
    target_gross: float = 2500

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

    def max_offer(self, l: Listing, transport: float, cost: CostModel) -> float:
        retail_basis = self.target_retail or l.price
        offer = (retail_basis - self.recon_estimate - self.target_gross
                 - transport - cost.pack - cost.buy_fee)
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
                recon_estimate=_num(row.get("recon_estimate"), default=1200),
                target_gross=_num(row.get("target_gross"), default=2500),
            ))
    return rules
