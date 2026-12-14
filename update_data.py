#!/usr/bin/env python3
"""
Charleston Home Services - spreadsheet importer
===============================================

Reads a research workbook (.xlsx) and updates businesses.json, then rebuilds
every page of the site so the rankings, tables and dates all match the new data.

HOW TO USE
    1. One-time setup:            pip install openpyxl
    2. Put the new workbook in the  data  folder.
    3. Run:                       python update_data.py
       (or name the file:         python update_data.py data/My_New_Workbook.xlsx)
    4. Look over the report it prints, then upload the site folder to Netlify.

    python update_data.py --no-build     updates businesses.json only, skips the page rebuild

WHAT IT UNDERSTANDS
    Columns are found by their headings, so their order does not matter. Needed:
        Company, Service Type, Telephone, and a Google rating + review count
    The refresh layout ("Current Google Rating (Dec 13)", "Prior Google Rating (Dec 7)",
    "Yelp Rating", "Yelp Reviews", "Yelp Profile", "Yelp Match / Verification Note") and the
    original layout ("Google Rating", "Google Review Count") both work.

    - If a company has a current Google rating, that is used and stamped with the current date.
    - If it has no current rating but has a prior one, the prior rating is kept and stamped with the
      prior date, so the company is not dropped from the rankings. Pages show the date range.
    - Yelp ratings are stored with every company, but only matches that are not marked
      "possible" or "likely" in the note column are shown on the site.
"""

import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    raise SystemExit("This script needs the openpyxl package. Install it once with:\n\n    pip install openpyxl\n")

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
JSON_PATH = ROOT / "businesses.json"

# City names used by the area filter and ranking pages. Longest first, so that
# "Charleston" is never matched inside "North Charleston".
KNOWN_AREAS = ["North Charleston", "Mount Pleasant", "James Island", "Johns Island",
               "Kiawah Island", "Summerville", "Charleston"]

# Yelp notes containing these words are treated as unconfirmed and are not shown on the site.
UNSURE_WORDS = re.compile(r"possible|likely|uncertain|unconfirmed|maybe|probabl", re.I)

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


# ----------------------------------------------------------------- helpers
def clean(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def number(value):
    if value is None or clean(value) == "":
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def whole(value):
    n = number(value)
    return None if n is None else int(round(n))


def rating_value(value):
    n = number(value)
    return None if n is None else (int(n) if n == int(n) else round(n, 2))


def parse_long_date(text):
    """'December 13, 2026' -> date, searching anywhere inside the text."""
    m = re.search(r"([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})", clean(text))
    if m and m.group(1)[:3].lower() in MONTHS:
        return datetime.date(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
    return None


def date_from_header(header, year):
    """'Current Google Rating (Dec 13)' -> date(year, 12, 13)."""
    m = re.search(r"\(([A-Za-z]{3,9})\.? (\d{1,2})\)", header or "")
    if m and m.group(1)[:3].lower() in MONTHS:
        return datetime.date(year, MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
    return None


def derive_areas(note):
    note = note or ""
    m = re.search(r";\s*([A-Za-z ]+?) address\b", note)       # "Charleston search; North Charleston address"
    if m and m.group(1).strip() in KNOWN_AREAS:
        return [m.group(1).strip()]
    found, rest = [], note
    for area in KNOWN_AREAS:
        if re.search(re.escape(area), rest, re.I):
            found.append(area)
            rest = re.sub(re.escape(area), "", rest, flags=re.I)
    return found


def find_workbook(argv):
    names = [a for a in argv if not a.startswith("--")]
    if names:
        path = Path(names[0])
        if not path.is_absolute() and not path.exists():
            path = ROOT / names[0]
        if not path.exists():
            raise SystemExit(f"Could not find {names[0]}")
        return path
    files = [f for f in DATA_DIR.glob("*.xlsx") if not f.name.startswith("~$")]
    if not files:
        raise SystemExit("No workbook found. Put the new .xlsx file in the data folder, or run:\n"
                         "    python update_data.py path/to/workbook.xlsx")
    return max(files, key=lambda f: f.stat().st_mtime)


def column_finder(headers):
    def find(*patterns, required=False, label=""):
        for pattern in patterns:
            for i, h in enumerate(headers):
                if h and re.search(pattern, h, re.I):
                    return i
        if required:
            raise SystemExit(f"The workbook has no column that looks like '{label}'.\n"
                             f"Columns found: {', '.join(h for h in headers if h)}")
        return None
    return find


# ----------------------------------------------------------------- main import
def main():
    argv = sys.argv[1:]
    workbook_path = find_workbook(argv)
    wb = openpyxl.load_workbook(workbook_path, data_only=True)

    # Find the sheet that holds the company table
    sheet = None
    for ws in wb.worksheets:
        head = [clean(c.value) for c in ws[1]]
        if "Company" in head and any(re.search(r"google", h, re.I) for h in head):
            sheet = ws
            break
    if sheet is None:
        raise SystemExit("Could not find a sheet with a 'Company' column and a Google rating column.")

    headers = [clean(c.value) for c in sheet[1]]
    find = column_finder(headers)
    c_company = find(r"^company$", required=True, label="Company")
    c_service = find(r"^service", required=True, label="Service Type")
    c_phone = find(r"^tele|^phone", label="Telephone")
    c_cur_rating = find(r"^current google rating", r"^google rating$", r"^rating$", required=True, label="Google Rating")
    c_cur_reviews = find(r"^current google review", r"^google review", r"^reviews?$", required=True, label="Google Reviews")
    c_old_rating = find(r"^prior google rating")
    c_old_reviews = find(r"^prior google review")
    c_yelp_rating = find(r"^yelp rating")
    c_yelp_reviews = find(r"^yelp review")
    c_yelp_url = find(r"^yelp profile", r"^yelp (url|link)")
    c_yelp_note = find(r"^yelp match", r"^yelp .*note|^yelp .*verif")
    c_address = find(r"^street address", r"^address")
    c_area = find(r"^area")
    c_site = find(r"^website")
    c_place = find(r"place id")

    # Work out the dates the figures belong to
    summary_date = None
    for name in ("Summary", "Methodology"):
        if name in wb.sheetnames:
            for row in wb[name].iter_rows(values_only=True):
                if row and row[0] and re.search(r"updated|scrape date", str(row[0]), re.I):
                    summary_date = summary_date or parse_long_date(row[1] if len(row) > 1 else "")
    sheet_year = summary_date.year if summary_date else datetime.date.today().year
    current_date = (date_from_header(headers[c_cur_rating], sheet_year) if c_cur_rating is not None else None) \
        or summary_date or datetime.date.today()
    prior_date = date_from_header(headers[c_old_rating], current_date.year) if c_old_rating is not None else None
    if c_old_rating is not None and prior_date is None and "Read Me" in wb.sheetnames:
        for row in wb["Read Me"].iter_rows(values_only=True):
            if row and row[0] and re.search(r"snapshot", str(row[0]), re.I):
                prior_date = parse_long_date(row[0])
    if c_old_rating is not None and prior_date is None:
        prior_date = current_date

    # Previous data, for the change report
    old_list = json.loads(JSON_PATH.read_text(encoding="utf-8")) if JSON_PATH.exists() else []
    old_by_name = {b["company"]: b for b in old_list}

    out, problems = [], []
    for r in sheet.iter_rows(min_row=2, values_only=True):
        name = clean(r[c_company])
        if not name:
            continue
        cur_rating, cur_reviews = rating_value(r[c_cur_rating]), whole(r[c_cur_reviews])
        old_rating = rating_value(r[c_old_rating]) if c_old_rating is not None else None
        old_reviews = whole(r[c_old_reviews]) if c_old_reviews is not None else None
        if cur_rating is not None and cur_reviews is not None:
            rating, reviews, as_of = cur_rating, cur_reviews, current_date
        elif old_rating is not None and old_reviews is not None:
            rating, reviews, as_of = old_rating, old_reviews, prior_date
        else:
            rating, reviews, as_of = None, None, None

        note = clean(r[c_yelp_note]) if c_yelp_note is not None else ""
        yelp_rating = rating_value(r[c_yelp_rating]) if c_yelp_rating is not None else None
        yelp_match = None
        if yelp_rating is not None:
            yelp_match = "unverified" if UNSURE_WORDS.search(note) else "confirmed"
        area_note = clean(r[c_area]) if c_area is not None else ""
        areas = derive_areas(area_note)
        if not areas:
            problems.append(f"{name}: no known city found in the area note '{area_note}'")

        out.append({
            "company": name,
            "serviceType": clean(r[c_service]),
            "telephone": clean(r[c_phone]) if c_phone is not None else "",
            "rating": rating,
            "reviewCount": reviews,
            "googleAsOf": as_of.isoformat() if as_of else None,
            "yelpRating": yelp_rating,
            "yelpReviews": whole(r[c_yelp_reviews]) if (c_yelp_reviews is not None and yelp_rating is not None) else None,
            "yelpUrl": (clean(r[c_yelp_url]) or None) if (c_yelp_url is not None and yelp_rating is not None) else None,
            "yelpMatch": yelp_match,
            "address": clean(r[c_address]) if c_address is not None else "",
            "areaNote": area_note,
            "website": clean(r[c_site]) if c_site is not None else "",
            "placeId": clean(r[c_place]) if c_place is not None else "",
            "areas": areas,
        })

    if not out:
        raise SystemExit("The sheet has no company rows.")

    # ---------------------------------------------------------- report
    lines = []
    say = lines.append
    say(f"Workbook: {workbook_path.name}")
    say(f"Google figures dated {current_date.isoformat()}" + (f" (older figures kept from {prior_date.isoformat()})" if prior_date else ""))
    say(f"Companies imported: {len(out)}")

    new_names = {b["company"] for b in out}
    added = sorted(new_names - set(old_by_name))
    removed = sorted(set(old_by_name) - new_names)
    if old_list:
        if added:
            say(f"NEW companies ({len(added)}): " + "; ".join(added))
        if removed:
            say(f"REMOVED companies ({len(removed)}): " + "; ".join(removed))

    refreshed = [b for b in out if b["googleAsOf"] == current_date.isoformat()]
    carried = [b for b in out if b["rating"] is not None and b["googleAsOf"] != current_date.isoformat()]
    unrated = [b for b in out if b["rating"] is None]
    say(f"Refreshed with current Google data: {len(refreshed)}")
    if carried:
        say(f"Kept older Google figures (not matched in the refresh): {len(carried)}")
    if unrated:
        say(f"No Google rating at all (shown as unranked): {len(unrated)} - " + "; ".join(b["company"] for b in unrated))

    changed = 0
    checks = []
    for b in out:
        o = old_by_name.get(b["company"])
        if not o or o.get("rating") is None or b["rating"] is None:
            continue
        if (o["rating"], o["reviewCount"]) != (b["rating"], b["reviewCount"]):
            changed += 1
        dn = b["reviewCount"] - o["reviewCount"]
        dr = round(b["rating"] - o["rating"], 2)
        if dn < 0:
            checks.append(f"{b['company']}: review count went DOWN ({o['reviewCount']} -> {b['reviewCount']})")
        elif dn > max(25, 0.25 * o["reviewCount"]):
            checks.append(f"{b['company']}: review count jumped {o['reviewCount']} -> {b['reviewCount']} "
                          f"(+{dn}) - confirm the new figure is the same listing")
        if abs(dr) >= 0.3:
            checks.append(f"{b['company']}: rating moved {o['rating']} -> {b['rating']}")
    if old_list:
        say(f"Companies whose Google rating or review count changed: {changed}")

    yelp_all = [b for b in out if b["yelpRating"] is not None]
    yelp_ok = [b for b in yelp_all if b["yelpMatch"] == "confirmed"]
    yelp_unsure = [b for b in yelp_all if b["yelpMatch"] == "unverified"]
    say(f"Yelp matches: {len(yelp_all)} ({len(yelp_ok)} confirmed and shown on the site)")
    for b in yelp_unsure:
        say(f"  Yelp NOT shown until confirmed: {b['company']} (Yelp {b['yelpRating']}, {b['yelpReviews']} reviews)")
    for p in problems:
        checks.append(p)
    if checks:
        say("")
        say("PLEASE CHECK THESE BEFORE PUBLISHING:")
        for c in checks:
            say("  - " + c)
    report = "\n".join(lines)

    # ---------------------------------------------------------- write files
    DATA_DIR.mkdir(exist_ok=True)
    if JSON_PATH.exists():
        backup_dir = DATA_DIR / "backups"
        backup_dir.mkdir(exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy2(JSON_PATH, backup_dir / f"businesses-{stamp}.json")
    JSON_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (DATA_DIR / "last-update-report.txt").write_text(report + "\n", encoding="utf-8")

    print(report)
    print("\nbusinesses.json updated. The previous version was saved in data/backups/.")

    if "--no-build" in argv:
        print("Skipped the page rebuild (--no-build). Run:  python build.py")
        return
    print("\nRebuilding the site pages...\n")
    result = subprocess.run([sys.executable, str(ROOT / "build.py")], cwd=ROOT)
    if result.returncode != 0:
        raise SystemExit("The page rebuild failed. See the message above.")


if __name__ == "__main__":
    main()
