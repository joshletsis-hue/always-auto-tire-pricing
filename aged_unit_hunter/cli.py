"""Run: python -m aged_unit_hunter.cli --config config.toml [--from-json file.json]"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

from .buybox import load_buy_box
from .config import load_settings
from .marketcheck import MarketCheckClient, parse_listing
from .outreach import compose, deliver, load_contacts
from .pipeline import evaluate, group_by_dealer
from .store import Store


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Hunt aged franchise-dealer used units.")
    ap.add_argument("--config", default="config.toml")
    ap.add_argument("--from-json", help="Use saved MarketCheck JSON instead of calling the API")
    args = ap.parse_args(argv)

    s = load_settings(args.config)
    rules = load_buy_box(s.buy_box_csv)
    if not rules:
        raise SystemExit(f"No buy rules in {s.buy_box_csv}. No buy box, no buying.")

    if args.from_json:
        raw = json.loads(Path(args.from_json).read_text())
        listings = [x for x in (parse_listing(r) for r in raw.get("listings", raw)) if x]
    else:
        client = MarketCheckClient(s.marketcheck_api_key)
        listings = []
        for r in rules:
            listings.extend(client.search(r, s.origin_lat, s.origin_lon, s.radius_miles, s.min_days_on_market))

    matches = evaluate(listings, rules, s)
    store = Store(s.db_path)
    contacts = load_contacts(s.dealer_contacts_csv)
    today = date.today().isoformat()
    outdir = Path(s.outbox_dir) / today
    outdir.mkdir(parents=True, exist_ok=True)

    sheet_rows, sent, drafted, skipped = [], 0, 0, 0
    for dealer_key, group in group_by_dealer(matches).items():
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
            sheet_rows.append({
                "dealer_key": dealer_key, "dealer": l.dealer_name, "city": l.dealer_city,
                "state": l.dealer_state, "phone": (contact.phone if contact and contact.phone else l.dealer_phone),
                "ucm": contact.ucm_name if contact else "", "email": contact.email if contact else "",
                "unit": l.ymmt, "vin": l.vin, "miles": l.miles, "days_on_market": l.days_on_market,
                "asking": l.price, "max_offer": m.max_offer, "spread": round(m.spread),
                "distance_mi": m.distance_miles, "transport": m.transport_cost,
                "buy_rule": m.rule_label, "channel": channel, "vdp_url": l.vdp_url,
            })

    sheet = outdir / "call_sheet.csv"
    if sheet_rows:
        with sheet.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(sheet_rows[0]))
            w.writeheader()
            w.writerows(sheet_rows)
    print(f"{len(listings)} listings pulled, {len(matches)} fit the buy box. "
          f"{sent} emailed, {drafted} drafted, {skipped} dealers skipped (cooldown/already pitched).")
    if sheet_rows:
        print(f"Call sheet: {sheet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
