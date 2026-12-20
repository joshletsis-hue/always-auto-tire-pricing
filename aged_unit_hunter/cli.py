"""Run: python -m aged_unit_hunter.cli --config config.toml [--from-json file.json]"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

from .appraise import Appraiser
from .buybox import load_buy_box
from .config import Settings, load_settings
from .geo import haversine_miles
from .marketcheck import MarketCheckClient, parse_listing
from .models import Listing, Match
from .outreach import compose, deliver, load_contacts
from .pipeline import evaluate, group_by_dealer
from .store import Store


def offline_comp_fetcher(comps: list[Listing], s: Settings):
    """Simulates the MarketCheck comp search against a saved list (tests/dev)."""
    band = s.appraisal.comp_mileage_band

    def fetch(l: Listing, radius: int) -> list[float]:
        return [c.price for c in comps
                if c.vin != l.vin and c.year == l.year and c.make == l.make and c.model == l.model
                and (not l.trim or c.trim == l.trim) and abs(c.miles - l.miles) <= band
                and c.dealer_lat is not None
                and haversine_miles(s.origin_lat, s.origin_lon, c.dealer_lat, c.dealer_lon) <= radius]
    return fetch


def match_row(m: Match, dealer_key: str = "", contact=None, channel: str = "") -> dict:
    l = m.listing
    return {
        "dealer_key": dealer_key or l.dealer_id, "dealer": l.dealer_name, "city": l.dealer_city,
        "state": l.dealer_state, "phone": (contact.phone if contact and contact.phone else l.dealer_phone),
        "ucm": contact.ucm_name if contact else "", "email": contact.email if contact else "",
        "unit": l.ymmt, "vin": l.vin, "miles": l.miles, "days_on_market": l.days_on_market,
        "asking": l.price, "market_avg": m.market_avg,
        "their_ptm": f"{m.their_price_to_market:.0%}" if m.market_avg else "",
        "comps": m.comp_count, "comp_radius": m.comp_radius,
        "max_offer": m.max_offer, "spread": round(m.spread),
        "distance_mi": m.distance_miles, "transport": m.transport_cost,
        "buy_rule": m.rule_label, "channel": channel, "vdp_url": l.vdp_url,
    }


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Hunt aged franchise-dealer used units.")
    ap.add_argument("--config", default="config.toml")
    ap.add_argument("--from-json", help="Saved data: {listings: [...], comps: [...]} instead of the API")
    args = ap.parse_args(argv)

    s = load_settings(args.config)
    rules = load_buy_box(s.buy_box_csv)
    if not rules:
        raise SystemExit(f"No buy rules in {s.buy_box_csv}. No buy box, no buying.")

    if args.from_json:
        raw = json.loads(Path(args.from_json).read_text())
        listings = [x for x in (parse_listing(r) for r in raw.get("listings", [])) if x]
        comps = [x for x in (parse_listing(r) for r in raw.get("comps", [])) if x]
        appraiser = Appraiser(offline_comp_fetcher(comps + listings, s), s)
    else:
        client = MarketCheckClient(s.marketcheck_api_key)
        listings = []
        for r in rules:
            listings.extend(client.search(r, s.origin_lat, s.origin_lon, s.radius_miles, s.min_days_on_market))
        appraiser = Appraiser(lambda l, radius: client.comps(
            l, s.origin_lat, s.origin_lon, radius, s.appraisal.comp_mileage_band), s)

    res = evaluate(listings, rules, s, appraiser.price)
    store = Store(s.db_path)
    contacts = load_contacts(s.dealer_contacts_csv)
    outdir = Path(s.outbox_dir) / date.today().isoformat()
    outdir.mkdir(parents=True, exist_ok=True)

    sheet_rows, sent, drafted, skipped = [], 0, 0, 0
    for dealer_key, group in group_by_dealer(res.matches).items():
        fresh = [m for m in group if not store.vin_already_pitched(m.listing.vin)]
        if not fresh or store.dealer_in_cooldown(dealer_key, s.dealer_cooldown_days):
            skipped += 1
            continue
        contact = contacts.get(dealer_key)
        subject, body = compose(fresh, contact, s)
        slug = re.sub(r"[^a-z0-9]+", "-", fresh[0].listing.dealer_name.lower()).strip("-") or dealer_key
        channel = deliver(contact.email if contact else "", subject, body, s, outdir / f"{slug}.eml")
        sent += channel == "email"
        drafted += channel == "draft"
        for m in fresh[: s.max_units_per_email]:
            l = m.listing
            store.record(dealer_key, l.vin, channel, l.price, m.max_offer, l.days_on_market)
            sheet_rows.append(match_row(m, dealer_key, contact, channel))

    write_csv(outdir / "call_sheet.csv", sheet_rows)
    write_csv(outdir / "priced_out.csv", [match_row(m) for m in res.priced_out])
    write_csv(outdir / "appraise_in_vauto.csv", [
        {"dealer": l.dealer_name, "state": l.dealer_state, "unit": l.ymmt, "vin": l.vin,
         "miles": l.miles, "asking": l.price, "days_on_market": l.days_on_market, "vdp_url": l.vdp_url}
        for l in res.thin_market])

    print(f"{len(listings)} listings pulled | {len(res.matches)} pitchable | "
          f"{len(res.priced_out)} priced out | {len(res.thin_market)} thin market (appraise by hand)")
    print(f"{sent} emailed, {drafted} drafted, {skipped} dealers skipped (cooldown/already pitched)")
    print(f"Output: {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
