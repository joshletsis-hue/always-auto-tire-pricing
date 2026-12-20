"""MarketCheck API client.

Why MarketCheck instead of scraping Cars.com / AutoTrader / CarGurus:
  * Scraping those sites violates their terms, gets your IP blocked, and breaks every
    time they change a page. You'd be maintaining a scraper instead of buying cars.
  * MarketCheck aggregates those same listings, exposes days-on-market, VIN and
    franchise-vs-independent dealer type as fields. That's the whole job.

Verify parameter names against your plan's docs (https://apidocs.marketcheck.com);
radius limits depend on your subscription tier.
"""
from __future__ import annotations

import time
from typing import Iterator

import requests

from .buybox import BuyRule
from .models import Listing

BASE_URL = "https://mc-api.marketcheck.com/v2/search/car/active"
PAGE_SIZE = 50
MAX_OFFSET = 1500  # API refuses deep pagination; narrow the query instead.


class MarketCheckClient:
    def __init__(self, api_key: str, session: requests.Session | None = None, pause: float = 0.25):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.pause = pause

    def search(self, rule: BuyRule, lat: float, lon: float, radius: int, min_dom: int) -> Iterator[Listing]:
        params = {
            "api_key": self.api_key,
            "car_type": "used",
            "dealer_type": "franchise",
            "latitude": lat,
            "longitude": lon,
            "radius": radius,
            "dom_range": f"{min_dom}-9999",
            "make": rule.make,
            "rows": PAGE_SIZE,
            "sort_by": "dom",
            "sort_order": "desc",
        }
        if rule.model:
            params["model"] = rule.model
        params["year_range"] = f"{rule.year_min}-{rule.year_max}"
        if rule.max_miles:
            params["miles_range"] = f"0-{rule.max_miles}"
        if rule.max_price:
            params["price_range"] = f"0-{int(rule.max_price)}"

        start = 0
        while start < MAX_OFFSET:
            params["start"] = start
            resp = self._get(params)
            rows = resp.get("listings", [])
            for raw in rows:
                parsed = parse_listing(raw)
                if parsed:
                    yield parsed
            total = resp.get("num_found", 0)
            start += PAGE_SIZE
            if not rows or start >= total:
                break
            time.sleep(self.pause)

    def comps(self, l: Listing, origin_lat: float, origin_lon: float, radius: int,
              mileage_band: int) -> list[float]:
        """Asking prices of comparable retail listings around OUR store (any dealer type,
        like vAuto's comp set). Excludes the subject VIN."""
        params = {
            "api_key": self.api_key,
            "car_type": "used",
            "latitude": origin_lat,
            "longitude": origin_lon,
            "radius": radius,
            "year": l.year,
            "make": l.make,
            "model": l.model,
            "miles_range": f"{max(0, l.miles - mileage_band)}-{l.miles + mileage_band}",
            "rows": PAGE_SIZE,
            "start": 0,
        }
        if l.trim:
            params["trim"] = l.trim
        prices: list[float] = []
        while params["start"] < 150:  # 3 pages is plenty for a 15-20 car comp set
            resp = self._get(params)
            rows = resp.get("listings", [])
            prices += [float(r["price"]) for r in rows if r.get("price") and r.get("vin") != l.vin]
            params["start"] += PAGE_SIZE
            if len(rows) < PAGE_SIZE:
                break
            time.sleep(self.pause)
        return prices

    def _get(self, params: dict) -> dict:
        for attempt in range(4):
            r = self.session.get(BASE_URL, params=params, timeout=30)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()
        return {}


def parse_listing(raw: dict) -> Listing | None:
    build = raw.get("build") or {}
    dealer = raw.get("dealer") or {}
    vin = raw.get("vin")
    price = raw.get("price")
    if not vin or not price:
        return None  # no price = "call for price" games; skip
    dom = raw.get("dom_active") or raw.get("dom") or 0
    return Listing(
        listing_id=str(raw.get("id", vin)),
        vin=vin,
        year=int(build.get("year") or 0),
        make=build.get("make", ""),
        model=build.get("model", ""),
        trim=build.get("trim", "") or "",
        miles=int(raw.get("miles") or 0),
        price=float(price),
        days_on_market=int(dom),
        vdp_url=raw.get("vdp_url", ""),
        dealer_id=str(dealer.get("id", "")),
        dealer_name=dealer.get("name", ""),
        dealer_type=(dealer.get("dealer_type") or "").lower(),
        dealer_city=dealer.get("city", ""),
        dealer_state=(dealer.get("state") or "").upper(),
        dealer_zip=str(dealer.get("zip", "")),
        dealer_phone=dealer.get("phone", "") or "",
        dealer_website=dealer.get("website", "") or "",
        dealer_lat=_f(dealer.get("latitude")),
        dealer_lon=_f(dealer.get("longitude")),
    )


def _f(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
