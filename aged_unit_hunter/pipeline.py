"""Pure filtering/scoring logic, separate from I/O so it can be tested."""
from __future__ import annotations

from typing import Iterable

from .buybox import BuyRule
from .config import Settings
from .geo import haversine_miles, road_miles
from .models import Listing, Match


def evaluate(listings: Iterable[Listing], rules: list[BuyRule], s: Settings) -> list[Match]:
    seen: set[str] = set()
    out: list[Match] = []
    for l in listings:
        if l.vin in seen:
            continue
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
        transport = max(s.cost.transport_minimum, road_miles(dist) * s.cost.transport_per_mile)
        offer = rule.max_offer(l, transport, s.cost)
        if offer <= 0:
            continue
        seen.add(l.vin)
        out.append(Match(l, rule.label, round(dist), round(transport), offer))
    # Oldest, closest-to-ask units first: highest odds of a yes.
    out.sort(key=lambda m: (-m.listing.days_on_market, m.spread / max(m.listing.price, 1)))
    return out


def group_by_dealer(matches: list[Match]) -> dict[str, list[Match]]:
    groups: dict[str, list[Match]] = {}
    for m in matches:
        key = m.listing.dealer_id or f"{m.listing.dealer_name}|{m.listing.dealer_zip}"
        groups.setdefault(key, []).append(m)
    return groups
