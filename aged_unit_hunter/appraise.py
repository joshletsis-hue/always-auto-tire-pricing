"""Market pricing that mirrors how Josh appraises in vAuto.

For each candidate: pull comps (same year/make/model/trim, similar miles) around OUR
store, starting at 250 mi and widening to 500, then 800, until we have 15+. Market
average x 95% = our retail. That's the number a vAuto appraisal would land near.
Then vAuto is the confirmation step on the finalists, not the screening tool.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import mean
from typing import Callable

from .config import Settings
from .models import Listing

# fetch_comps(listing, radius) -> list of comp asking prices
CompFetcher = Callable[[Listing, int], list[float]]


@dataclass
class MarketPrice:
    market_avg: float
    comp_count: int
    radius_used: int

    def retail(self, price_to_market: float) -> float:
        return self.market_avg * price_to_market


class Appraiser:
    def __init__(self, fetch_comps: CompFetcher, s: Settings):
        self.fetch = fetch_comps
        self.cfg = s.appraisal
        self.cache: dict[tuple, MarketPrice | None] = {}

    def price(self, l: Listing) -> MarketPrice | None:
        """None = market too thin to trust; goes to the manual-appraisal list."""
        band = self.cfg.comp_mileage_band
        key = (l.year, l.make.lower(), l.model.lower(), l.trim.lower(), l.miles // band)
        if key in self.cache:
            return self.cache[key]
        result = None
        for radius in self.cfg.comp_radii:
            prices = [p for p in self.fetch(l, radius) if p > 0]
            if len(prices) >= self.cfg.target_comps or (
                    radius == self.cfg.comp_radii[-1] and len(prices) >= self.cfg.min_comps):
                result = MarketPrice(round(mean(prices)), len(prices), radius)
                break
        self.cache[key] = result
        return result
