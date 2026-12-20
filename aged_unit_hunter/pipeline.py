"""Filtering/scoring logic. Pricing is injected so tests don't hit the API."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable

from .appraise import MarketPrice
from .buybox import BuyRule
from .config import Settings
from .geo import haversine_miles, road_miles
from .models import Listing, Match

PriceFn = Callable[[Listing], MarketPrice | None]


@dataclass
class Result:
    matches: list[Match] = field(default_factory=list)
    thin_market: list[Listing] = field(default_factory=list)  # appraise these by hand in vAuto
    priced_out: list[Match] = field(default_factory=list)     # offer <= 0, or ask far above it


def evaluate(listings: Iterable[Listing], rules: list[BuyRule], s: Settings, price_fn: PriceFn) -> Result:
    seen: set[str] = set()
    res = Result()
    for l in listings:
        if l.vin in seen:
            continue
        seen.add(l.vin)
        if l.dealer_type and l.dealer_type != "franchise":
            continue
        if l.dealer_state in s.excluded_states:
            continue
        if l.days_on_market < s.min_days_on_market:
            continue
        if l.dealer_lat is None or l.dealer_lon is None:
            continue
        dist = haversine_miles(s.origin_lat, s.origin_lon, l.dealer_lat, l.dealer_lon)
        if dist > s.radius_miles:
            continue
        rule = next((r for r in rules if r.matches(l)), None)
        if not rule:
            continue
        # Cheap filters first; comps cost API calls.
        if rule.target_retail:
            mp = MarketPrice(rule.target_retail / s.appraisal.price_to_market, 0, 0)
        else:
            mp = price_fn(l)
            if mp is None:
                res.thin_market.append(l)
                continue
        transport = shipping_cost(road_miles(dist), s)
        offer = rule.max_offer(mp.retail(s.appraisal.price_to_market), transport, s)
        m = Match(l, rule.label, round(dist), round(transport), offer,
                  mp.market_avg, mp.comp_count, mp.radius_used)
        if offer <= 0 or offer < l.price * (1 - s.max_spread_pct):
            res.priced_out.append(m)
        else:
            res.matches.append(m)
    # Oldest units first, then smallest gap between their ask and our number.
    res.matches.sort(key=lambda m: (-m.listing.days_on_market, m.spread / max(m.listing.price, 1)))
    return res


def shipping_cost(road_mi: float, s: Settings) -> float:
    c = s.cost
    if road_mi <= c.self_pickup_within_miles:
        return c.self_pickup_cost
    return max(c.transport_minimum, road_mi * c.transport_per_mile)


def group_by_dealer(matches: list[Match]) -> dict[str, list[Match]]:
    groups: dict[str, list[Match]] = {}
    for m in matches:
        key = m.listing.dealer_id or f"{m.listing.dealer_name}|{m.listing.dealer_zip}"
        groups.setdefault(key, []).append(m)
    return groups
