# Aged Unit Hunter

Finds used cars, from Wichita Falls (76301), sitting **60+ days** at **franchise (new-car) dealers** within **750 miles**,
skips salt/Rust Belt and Plains states, checks each one against **your buy box**, works out
a max offer (retail basis − recon − gross − transport − pack), and writes **one wholesale
pitch per dealer** in your voice. It also writes a call sheet and remembers who you've
already contacted.

## How it works
1. **Data comes from the MarketCheck API**, not scraping. MarketCheck pulls in the same
   Cars.com / AutoTrader / CarGurus listings and returns days on market, VIN, and whether the
   dealer is franchise or independent. Scraping those sites breaks their terms and gets
   blocked.
2. **Appraisal follows your vAuto method.** For each candidate it pulls comps (same
   year, make, model and trim, ±20k miles) around Wichita Falls. It starts at 250 miles,
   widens to 500, then 800, until it has 15 cars (it accepts 10 at the widest radius).
   Retail = market average × 95%.
   Max offer = retail − $1,500 recon − shipping − gross. Gross slides with retail
   price: $1,500 at $10k and under, $2,000 at $17.5k, $2,500 at $25k and up.
   Shipping is a flat $150 for your own driver within 175 road miles, otherwise a
   truck at $1.10/mile ($250 minimum).
   - Units with too few comps go to `appraise_in_vauto.csv` for you to appraise by hand.
   - Units where your number is more than 20% under their ask go to `priced_out.csv`, not
     email.
   - `data/buy_box.csv` controls which year/make/model/miles you want. Per-row recon,
     gross and retail columns are optional overrides.
3. **Outreach:** if `data/dealer_contacts.csv` has the UCM's email, the message goes to
   them (only when `send_email = true`). Otherwise it's saved as an `.eml` draft, and the
   dealer goes on `outbox/<date>/call_sheet.csv` for a phone call.
4. **Memory:** SQLite never pitches the same VIN twice and gives each dealer a 14-day
   cooldown.

## Run
```bash
cp config.example.toml config.toml          # set origin lat/lon, your name/phone/email
cp data/buy_box.example.csv data/buy_box.csv
cp data/dealer_contacts.example.csv data/dealer_contacts.csv
export MARKETCHECK_API_KEY=...
python -m aged_unit_hunter.cli --config config.toml
# offline test against sample data:
python -m aged_unit_hunter.cli --config config.toml --from-json tests/fixtures/sample_listings.json
python -m pytest -q
```
For live sending, also set `SMTP_HOST SMTP_PORT SMTP_USER SMTP_PASSWORD` and flip
`send_email = true`. Run it daily from cron or a scheduled task.
