from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Listing:
    listing_id: str
    vin: str
    year: int
    make: str
    model: str
    trim: str
    miles: int
    price: float
    days_on_market: int
    vdp_url: str
    dealer_id: str
    dealer_name: str
    dealer_type: str
    dealer_city: str
    dealer_state: str
    dealer_zip: str
    dealer_phone: str
    dealer_website: str
    dealer_lat: float | None
    dealer_lon: float | None

    @property
    def ymmt(self) -> str:
        return " ".join(str(p) for p in (self.year, self.make, self.model, self.trim) if p)


@dataclass
class Match:
    listing: Listing
    rule_label: str
    distance_miles: float
    transport_cost: float
    max_offer: float
    market_avg: float = 0
    comp_count: int = 0
    comp_radius: int = 0

    @property
    def their_price_to_market(self) -> float:
        """Dealer's ask vs market. >100% at 60+ days = overpriced and probably stale."""
        return self.listing.price / self.market_avg if self.market_avg else 0

    @property
    def spread(self) -> float:
        """How far your number is under their ask. Big spread = low odds."""
        return self.listing.price - self.max_offer
