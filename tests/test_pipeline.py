from pathlib import Path

from aged_unit_hunter.buybox import BuyRule, load_buy_box
from aged_unit_hunter.config import CostModel, Settings
from aged_unit_hunter.marketcheck import parse_listing
from aged_unit_hunter.outreach import compose
from aged_unit_hunter.pipeline import evaluate, group_by_dealer
from aged_unit_hunter.store import Store

# Origin: Dallas, TX
S = Settings(origin_zip="75201", origin_lat=32.78, origin_lon=-96.80, buyer_name="Josh")
RULES = [BuyRule("F-150", 2020, 2024, "Ford", "F-150", max_miles=80000, max_price=42000,
                 recon_estimate=1500, target_gross=3000)]


def raw(vin, state="TX", lat=30.27, lon=-97.74, dom=75, dtype="franchise", price=38000,
        miles=40000, make="Ford", model="F-150", dealer_id="d1"):
    return {"id": vin, "vin": vin, "price": price, "miles": miles, "dom_active": dom,
            "build": {"year": 2022, "make": make, "model": model, "trim": "XLT"},
            "dealer": {"id": dealer_id, "name": "Austin Ford", "dealer_type": dtype, "state": state,
                       "city": "Austin", "zip": "78701", "latitude": lat, "longitude": lon}}


def run(*raws):
    return evaluate([parse_listing(r) for r in raws], RULES, S)


def test_keeps_aged_franchise_unit_and_prices_offer():
    [m] = run(raw("V1"))
    # Austin ~182 mi straight, ~219 road @1.10 = ~240 -> floor 250
    assert m.transport_cost == 250
    assert m.max_offer == 33200  # 38000 - 1500 recon - 3000 gross - 250 transport, rounded down


def test_filters():
    assert run(raw("V2", dom=30)) == []                       # too fresh
    assert run(raw("V3", dtype="independent")) == []          # not a new-car dealer
    assert run(raw("V4", state="OH", lat=39.96, lon=-83.0)) == []  # rust belt
    assert run(raw("V5", state="CA", lat=34.05, lon=-118.24)) == []  # >750 mi
    assert run(raw("V6", miles=120000)) == []                 # outside buy box
    assert run(raw("V7", make="Toyota", model="Tacoma")) == []


def test_dedupes_vin_and_groups_by_dealer():
    ms = run(raw("A"), raw("A"), raw("B"), raw("C", dealer_id="d2"))
    assert len(ms) == 3
    g = group_by_dealer(ms)
    assert len(g["d1"]) == 2 and len(g["d2"]) == 1


def test_email_has_numbers_and_relay_ask_when_no_ucm_name():
    ms = run(raw("V1"))
    subject, body = compose(ms, None, S)
    assert "used car manager" in body
    assert "$33,200" in body and "VIN V1" in body
    assert "stop" in body.lower()


def test_store_cooldown(tmp_path: Path):
    st = Store(tmp_path / "x.sqlite")
    assert not st.dealer_in_cooldown("d1", 14)
    st.record("d1", "V1", "draft", 38000, 33200, 75)
    assert st.dealer_in_cooldown("d1", 14)
    assert st.vin_already_pitched("V1")


def test_buy_box_csv_loads():
    rules = load_buy_box(Path(__file__).parent.parent / "data" / "buy_box.example.csv")
    assert len(rules) == 3 and rules[2].trim_contains == "LT"
