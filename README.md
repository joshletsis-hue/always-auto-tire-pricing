# Aged Unit Hunter

Finds used cars sitting **60+ days** at **franchise (new-car) dealers** within **750 miles**,
skips salt/Rust Belt and Plains states, checks each one against **your buy box**, works out
a max offer (retail basis − recon − gross − transport − pack), and writes **one wholesale
pitch per dealer** in your voice. It also writes a call sheet and remembers who you've
already contacted.

## How it works
1. **Data comes from the MarketCheck API**, not scraping. MarketCheck pulls in the same
   Cars.com / AutoTrader / CarGurus listings and returns days on market, VIN, and whether the
   dealer is franchise or independent. Scraping those sites breaks their terms and gets
   blocked.
2. **Buy box comes from `data/buy_box.csv`.** vAuto has no public API for your appraisal
   rules. Export your Stocking Guide or Vehicle Lists from Provision and map the columns,
   or keep the file by hand. Fill in `target_retail`. If you leave it blank, the dealer's
   asking price is used as your retail figure and you will overpay.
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
