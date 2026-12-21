from pathlib import Path

from aged_unit_hunter.appraise import Appraiser, MarketPrice
from aged_unit_hunter.buybox import BuyRule, load_buy_box
from aged_unit_hunter.config import Settings
from aged_unit_hunter.marketcheck import parse_listing
from aged_unit_hunter.outreach import compose
from aged_unit_hunter.pipeline import evaluate, group_by_dealer
from aged_unit_hunter.store import Store

# Origin: Wichita Falls, TX 76301
S = Settings(origin_zip="76301", origin_lat=33.9137, origin_lon=-98.4934, buyer_name="Josh")
RULES = [BuyRule("F-150", 2020, 2024, "Ford", "F-150", max_miles=80000, max_price=50000)]
# market avg 40,000 -> retail 38,000 -> -1500 recon -2500 gross -transport
FLAT = lambda l: MarketPrice(40000, 18, 250)


def raw(vin, state="TX", lat=32.78, lon=-96.80, dom=75, dtype="franchise", price=36000,
        miles=40000, make="Ford", model="F-150", dealer_id="d1"):
    return {"id": vin, "vin": vin, "price": price, "miles": miles, "dom_active": dom,
            "build": {"year": 2022, "make": make, "model": model, "trim": "XLT"},
            "dealer": {"id": dealer_id, "name": "Dallas Ford", "dealer_type": dtype, "state": state,
                       "city": "Dallas", "zip": "75201", "latitude": lat, "longitude": lon}}


def run(*raws, price_fn=FLAT):
    return evaluate([parse_listing(r) for r in raws], RULES, S, price_fn)


def test_offer_uses_95_pct_of_market_and_1500_recon():
    [m] = run(raw("V1")).matches
    # Dallas ~125 mi straight, ~150 est. road -> inside 175, own driver $150
    assert m.transport_cost == 150
    assert m.max_offer == 33800  # 38000 - 1500 recon - 2500 gross - 150 pickup
    assert m.their_price_to_market == 0.9


def test_filters():
    assert run(raw("V2", dom=30)).matches == []
    assert run(raw("V3", dtype="independent")).matches == []
    assert run(raw("V4", state="OK", lat=35.47, lon=-97.52, dtype="franchise")).matches  # OK allowed
    assert run(raw("V5", state="NE", lat=41.26, lon=-95.93)).matches == []   # excluded
    assert run(raw("V6", state="CA", lat=34.05, lon=-118.24)).matches == []  # >750 mi
    assert run(raw("V7", miles=120000)).matches == []
    assert run(raw("V8", make="Toyota", model="Tacoma")).matches == []


def test_big_lowball_is_held_back_not_pitched():
    r = run(raw("V9", price=45000))  # our 33,800 is 25% under a 45k ask
    assert r.matches == [] and len(r.priced_out) == 1


def test_thin_market_goes_to_manual_vauto_list():
    r = run(raw("V10"), price_fn=lambda l: None)
    assert r.matches == [] and len(r.thin_market) == 1


def test_appraiser_widens_radius_until_15_comps():
    calls = []
    pool = {250: [40000] * 6, 500: [40000] * 12, 800: [41000] * 17}

    def fetch(l, radius):
        calls.append(radius)
        return pool[radius]
    mp = Appraiser(fetch, S).price(parse_listing(raw("X")))
    assert calls == [250, 500, 800] and mp.comp_count == 17 and mp.radius_used == 800


def test_appraiser_accepts_10_at_widest_radius_rejects_fewer():
    ok = Appraiser(lambda l, r: [40000] * (11 if r == 800 else 3), S).price(parse_listing(raw("Y")))
    assert ok.comp_count == 11
    thin = Appraiser(lambda l, r: [40000] * 9, S).price(parse_listing(raw("Z")))
    assert thin is None


def test_appraiser_caches_same_vehicle():
    n = []
    a = Appraiser(lambda l, r: n.append(r) or [40000] * 20, S)
    a.price(parse_listing(raw("A")))
    a.price(parse_listing(raw("B")))
    assert n == [250]


def test_dedupes_vin_and_groups_by_dealer():
    ms = run(raw("A"), raw("A"), raw("B"), raw("C", dealer_id="d2")).matches
    assert len(ms) == 3
    g = group_by_dealer(ms)
    assert len(g["d1"]) == 2 and len(g["d2"]) == 1


def test_email_has_numbers_and_relay_ask_when_no_ucm_name():
    ms = run(raw("V1")).matches
    _, body = compose(ms, None, S)
    assert "used car manager" in body and "$33,800" in body and "stop" in body.lower()


def test_store_cooldown(tmp_path: Path):
    st = Store(tmp_path / "x.sqlite")
    assert not st.dealer_in_cooldown("d1", 14)
    st.record("d1", "V1", "draft", 36000, 33800, 75)
    assert st.dealer_in_cooldown("d1", 14) and st.vin_already_pitched("V1")


def test_buy_box_csv_loads():
    rules = load_buy_box(Path(__file__).parent.parent / "data" / "buy_box.example.csv")
    assert len(rules) == 3 and rules[2].trim_contains == "LT"


def test_long_haul_uses_truck_rate():
    # Houston ~341 straight, ~409 est. road x 1.10 = ~450
    [m] = run(raw("H1", lat=29.76, lon=-95.37)).matches
    assert 400 < m.transport_cost < 500
    assert m.max_offer == (38000 - 1500 - 2500 - m.transport_cost) // 100 * 100


def test_gross_slides_with_retail_and_offer_never_inverts():
    a = S.appraisal
    assert a.gross_for(8000) == 1500 and a.gross_for(17500) == 2000 and a.gross_for(40000) == 2500
    rule = RULES[0]
    offers = [rule.max_offer(r, 150, S) for r in range(8000, 45000, 250)]
    assert offers == sorted(offers)  # pricier retail -> never a lower offer


def test_per_row_gross_override_wins():
    r = BuyRule("x", 2020, 2024, "Ford", target_gross=3000)
    assert r.max_offer(38000, 150, S) == 33300  # 33,350 rounded down to the $100
