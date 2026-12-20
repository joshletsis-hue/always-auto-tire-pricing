"""Build one message per dealer (not per car) and either draft or send it.

Why one per dealer: a UCM who gets 5 separate "is this available?" leads from the same
stranger flags you as spam. One clean note with a number on each unit gets read.
"""
from __future__ import annotations

import csv
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

from .config import Settings
from .models import Match


@dataclass
class DealerContact:
    dealer_key: str
    ucm_name: str = ""
    email: str = ""
    phone: str = ""


def load_contacts(path: str | Path) -> dict[str, DealerContact]:
    """data/dealer_contacts.csv: dealer_key,dealer_name,ucm_name,email,phone
    dealer_key = MarketCheck dealer id (printed in the call sheet). Build this list as
    you go: every call where you get the UCM's direct email, add a row."""
    p = Path(path)
    if not p.exists():
        return {}
    out = {}
    with p.open(newline="") as fh:
        for row in csv.DictReader(fh):
            key = (row.get("dealer_key") or "").strip()
            if key:
                out[key] = DealerContact(key, row.get("ucm_name", "").strip(),
                                         row.get("email", "").strip(), row.get("phone", "").strip())
    return out


def compose(matches: list[Match], contact: DealerContact | None, s: Settings) -> tuple[str, str]:
    d = matches[0].listing
    first = (contact.ucm_name.split()[0] if contact and contact.ucm_name else "")
    greeting = f"{first}," if first else "Hey there,"
    relay = "" if first else (" If this landed with sales or the BDC, can you pass it to your "
                              "used car manager? It's a wholesale buy, not a retail lead.")
    lines = [
        greeting,
        "",
        f"{s.buyer_name or 'This is'} with {s.company_name}. I buy used inventory dealer-to-dealer "
        f"and I've got my eye on a few units on your lot.{relay}",
        "",
    ]
    for m in matches[: s.max_units_per_email]:
        l = m.listing
        num = f" — I'm at ${m.max_offer:,.0f}" if s.include_offer_in_email else ""
        lines.append(f"• {l.ymmt}, {l.miles:,} mi, VIN {l.vin} (listed ${l.price:,.0f}){num}")
    lines += [
        "",
        "Here's how I work: I send the truck, I pay quick, and you skip the auction fees, "
        "the transport out, and another couple weeks of floorplan on it. Clean and simple.",
        "",
        "Do we have a way to go on any of these? Even if my number's light, tell me where "
        "you need to be and I'll tell you straight if I can get there.",
        "",
        f"— {s.buyer_name or s.company_name}",
    ]
    sig = " | ".join(x for x in (s.buyer_title, s.company_name, s.buyer_phone, s.buyer_email) if x)
    if sig:
        lines.append(sig)
    lines += ["", "Not the right person or not interested? Reply \"stop\" and I won't reach out again."]
    subject = f"Wholesale offer on {len(matches[: s.max_units_per_email])} unit(s) — {d.dealer_name}"
    return subject, "\n".join(lines)


def deliver(to_addr: str, subject: str, body: str, s: Settings, draft_path: Path) -> str:
    msg = EmailMessage()
    msg["From"] = s.buyer_email or os.environ.get("SMTP_FROM", "")
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)
    draft_path.parent.mkdir(parents=True, exist_ok=True)
    draft_path.write_bytes(bytes(msg))
    if not (s.send_email and to_addr):
        return "draft"
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(msg)
    return "email"
