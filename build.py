#!/usr/bin/env python3
"""
Charleston Home Services - page builder
=======================================

Reads businesses.json and writes the static pages that Google can index:

  /best-hvac-companies-<city>-sc/      one page per service + city
  /best-plumbers-<city>-sc/
  /articles/                           articles hub + one page per article (written in content/articles/*.md)
  /rankings/                           hub page linking to every ranking
  /how-we-rank/                        methodology
  /about/   /contact/
  /sitemap.xml  /robots.txt  /404.html

It also refreshes three marked blocks inside index.html (the <head> SEO tags,
the "Rankings by city" section, and the footer), so the homepage always links
to whatever pages exist.

USAGE (needs Python 3.8+, no extra packages):

    python build.py                              # build using SITE_URL from the settings below
    python build.py https://other-address.com    # build for a different address (overrides SITE_URL)

Run it again any time you change businesses.json or the settings below.
With SITE_URL set it also writes sitemap.xml and canonical tags.
"""

import datetime
import html
import json
import math
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# =====================================================================
# SETTINGS - edit these, then run:  python build.py
# =====================================================================
SITE_NAME = "Charleston Home Services"
SITE_URL = "https://bestlowcountryhomeservices.com"   # your live address, no trailing slash. Needed for the sitemap and canonical tags.
PHONE_DISPLAY = "(843) 648-1785"
PHONE_TEL = "+18436481785"
DATA_SNAPSHOT = ""                 # leave blank: the newest Google data date in businesses.json is used (or force one, e.g. "2026-12-13")
MIN_COMPANIES = 4                  # a city+service page is only built if it has at least this many RANKED companies
TOP_N = 10                         # how many companies get a detailed card on each ranking page
WEIGHT_RATING = 0.63               # must match app.js
WEIGHT_REVIEWS = 0.37              # must match app.js
# Your personal "local" story. Edit it here and run `python build.py` to update the homepage,
# every ranking page, and the About page at once.
LOCAL_BIO = ("I was born and raised in West Ashley, and I still live here. I have lived in many parts of "
             "Charleston, and over the years I have used plumbing and HVAC services in quite a few of them.")
LOCAL_PITCH = ("A star rating can only tell you so much. I am a local, not a national review site, and I built "
               "this directory for people choosing a plumber or HVAC company in the neighborhoods I know.")
FORMULA_NOTE = "The rankings themselves come from a scoring formula that is applied the same way to every company."
UPDATE_NOTE = ("Ratings and review counts change over time. We refresh the data periodically, "
               "and every ranking page shows the date of its latest data snapshot.")

# Cities that get pages (must match the names in the "areas" field of businesses.json)
AREAS = ["Charleston", "North Charleston", "Mount Pleasant", "Summerville",
         "Johns Island", "James Island", "Kiawah Island"]

SERVICES = [
    {"key": "hvac", "match": "HVAC", "slug": "best-hvac-companies",
     "heading": "HVAC Companies", "plural": "HVAC companies", "noun": "HVAC contractor"},
    {"key": "plumbing", "match": "Plumbing", "slug": "best-plumbers",
     "heading": "Plumbers", "plural": "plumbing companies", "noun": "plumber"},
]

# =====================================================================
# Helpers
# =====================================================================
if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
    SITE_URL = sys.argv[1].rstrip("/")
SITE_URL = SITE_URL.rstrip("/")

_raw = json.loads((ROOT / "businesses.json").read_text(encoding="utf-8"))
_dates = sorted({b["googleAsOf"] for b in _raw if b.get("googleAsOf")})
DATA_SNAPSHOT = DATA_SNAPSHOT or (_dates[-1] if _dates else "2026-12-07")
SNAP = datetime.date.fromisoformat(DATA_SNAPSHOT)
YEAR = max(SNAP.year, datetime.date.today().year)   # titles roll over to the new year
SNAP_LONG = f"{SNAP:%B} {SNAP.day}, {SNAP.year}"
SNAP_MONTH = f"{SNAP:%B} {SNAP.year}"
PCT_RATING = round(WEIGHT_RATING * 100)
PCT_REVIEWS = round(WEIGHT_REVIEWS * 100)


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def long_date(d):
    return f"{d:%B} {d.day}, {d.year}"


def date_span(dates):
    ds = sorted(set(dates))
    if len(ds) == 1:
        return long_date(ds[0])
    a, b = ds[0], ds[-1]
    if (a.year, a.month) == (b.year, b.month):
        return f"{a:%B} {a.day} to {b.day}, {b.year}"
    if a.year == b.year:
        return f"{a:%B} {a.day} to {b:%B} {b.day}, {b.year}"
    return f"{long_date(a)} to {long_date(b)}"


def item_dates(items):
    return [datetime.date.fromisoformat(b.get("googleAsOf") or DATA_SNAPSHOT) for b in items] or [SNAP]


def snapshot_label(items):
    return date_span(item_dates(items))


def snapshot_sentence(items):
    one = len(set(item_dates(items))) == 1
    return f"Data snapshot: {snapshot_label(items)}." if one else f"Google data collected {snapshot_label(items)}."


def snapshot_phrase(items):
    one = len(set(item_dates(items))) == 1
    return f"a research snapshot dated {snapshot_label(items)}" if one else f"research snapshots collected {snapshot_label(items)}"


def yelp_visible(b):
    return b.get("yelpRating") is not None and b.get("yelpMatch") == "confirmed"


def real_address(b):
    """The spreadsheet uses "Address not returned" for blanks. Never show that to visitors."""
    a = b.get("address") or ""
    return "" if re.search(r"not (returned|provided|listed)", a, re.I) else a


def maps_url(b):
    areas = b.get("areas") or ["Charleston"]
    query = f"{b['company']} {real_address(b) or areas[0] + ', SC'}"
    url = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(query, safe="")
    if b.get("placeId"):
        url += "&query_place_id=" + urllib.parse.quote(b["placeId"], safe="")
    return url


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def tel(phone):
    return re.sub(r"[^\d+]", "", phone or "")


def write(url_path, content):
    """url_path like '/rankings/' -> ROOT/rankings/index.html"""
    target = ROOT / url_path.strip("/") / "index.html" if url_path != "/" else ROOT / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def trim(text, limit):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "."


# =====================================================================
# Data + scoring (identical formula to app.js)
# =====================================================================
data = json.loads((ROOT / "businesses.json").read_text(encoding="utf-8"))
MAX_REVIEWS = max([b["reviewCount"] for b in data if b.get("reviewCount") is not None] + [1])


def score_of(rating, reviews):
    if rating is None or reviews is None:
        return None
    rating_score = rating / 5 * 100
    review_score = math.log1p(reviews) / math.log1p(MAX_REVIEWS) * 100
    return rating_score * WEIGHT_RATING + review_score * WEIGHT_REVIEWS


for b in data:
    b["_score"] = score_of(b.get("rating"), b.get("reviewCount"))


def sort_key(b):
    return (-b["_score"], -b["reviewCount"], b["company"])


# =====================================================================
# Build the list of ranking pages
# =====================================================================
guides, skipped = [], []
for svc in SERVICES:
    for area in AREAS:
        members = [b for b in data if svc["match"] in b["serviceType"] and area in b.get("areas", [])]
        ranked = sorted([b for b in members if b["_score"] is not None], key=sort_key)
        unranked = [b for b in members if b["_score"] is None]
        if len(ranked) < MIN_COMPANIES:
            skipped.append((svc["heading"], area, len(ranked)))
            continue
        slug = f"{svc['slug']}-{slugify(area)}-sc"
        guides.append({
            "svc": svc, "area": area, "slug": slug, "path": f"/{slug}/",
            "title": f"Best {svc['heading']} in {area}, SC ({YEAR})",
            "ranked": ranked, "unranked": unranked,
        })

# =====================================================================
# Articles (content/articles/*.md)
# =====================================================================
ARTICLE_DIR = ROOT / "content" / "articles"
CALLOUT_TITLES = {"takeaways": "Key takeaways", "tip": "Quick tip", "warning": "Safety first"}


def month_year(d):
    return f"{d:%B} {d.year}"


def short(text, limit):
    return text if len(text) <= limit else text[: limit - 3].rsplit(" ", 1)[0] + "..."


def inline_md(text):
    """**bold** and [text](https://link) or [text](/page/) - everything else is escaped."""
    t = esc(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)

    def link(m):
        url = m.group(2)
        ext = ' target="_blank" rel="noopener noreferrer"' if url.startswith("http") else ""
        return f'<a href="{url}"{ext}>{m.group(1)}</a>'

    return re.sub(r"\[([^\]]+)\]\(((?:https?://|/)[^)\s]+)\)", link, t)


def render_blocks(lines, headings):
    out, para, items = [], [], []
    kind = {"v": None}

    def flush_para():
        if para:
            text = " ".join(para)
            if re.fullmatch(r"\*\*[^*]+\*\*", text):
                out.append(f'<h3 class="sub">{esc(text[2:-2])}</h3>')
            else:
                out.append(f"<p>{inline_md(text)}</p>")
            para.clear()

    def flush_list():
        if items:
            tag = "ol" if kind["v"] == "ol" else "ul"
            cls = ' class="check"' if kind["v"] == "check" else ""
            out.append(f"<{tag}{cls}>" + "".join(items) + f"</{tag}>")
            items.clear()
        kind["v"] = None

    def add_item(k, text):
        if kind["v"] not in (None, k):
            flush_list()
        kind["v"] = k
        items.append(f"<li>{inline_md(text)}</li>")

    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith(":::") and len(stripped) > 3:          # callout block
            flush_para(); flush_list()
            ckind, _, ctitle = stripped[3:].strip().partition(" ")
            inner, j = [], i + 1
            while j < len(lines) and lines[j].strip() != ":::":
                inner.append(lines[j]); j += 1
            ctitle = ctitle.strip() or CALLOUT_TITLES.get(ckind, "")
            out.append(f'<aside class="callout callout-{esc(ckind)}"><div class="callout-title">{esc(ctitle)}</div>'
                       f'{render_blocks(inner, [])}</aside>')
            i = j + 1
            continue
        if not stripped:
            flush_para(); flush_list(); i += 1; continue
        m = re.match(r"(#{2,3})\s+(.*)", stripped)
        if m:
            flush_para(); flush_list()
            text = m.group(2).strip()
            if len(m.group(1)) == 2:
                hid, n = slugify(text), 2
                while hid in [h[0] for h in headings]:
                    hid = f"{slugify(text)}-{n}"; n += 1
                headings.append((hid, text))
                out.append(f'<h2 id="{hid}">{esc(text)}</h2>')
            else:
                out.append(f'<h3>{esc(text)}</h3>')
            i += 1; continue
        m = re.match(r"[-*]\s+\[( |x|X)\]\s+(.*)", stripped)
        if m:
            flush_para(); add_item("check", m.group(2)); i += 1; continue
        m = re.match(r"[-*]\s+(.*)", stripped)
        if m:
            flush_para(); add_item("ul", m.group(1)); i += 1; continue
        m = re.match(r"\d+\.\s+(.*)", stripped)
        if m:
            flush_para(); add_item("ol", m.group(1)); i += 1; continue
        flush_list()
        para.append(stripped)
        i += 1
    flush_para(); flush_list()
    return "\n".join(out)


def load_articles():
    found = []
    if not ARTICLE_DIR.exists():
        return found
    for f in sorted(ARTICLE_DIR.glob("*.md")):
        raw = f.read_text(encoding="utf-8").replace("\r\n", "\n")
        m = re.match(r"---\n(.*?)\n---\n(.*)\Z", raw, re.S)
        if not m:
            print(f"WARNING: {f.name} skipped - it must start with a --- front matter block.")
            continue
        meta = {}
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        if meta.get("draft", "").lower() in ("true", "yes", "1"):
            print(f"Skipping draft: {f.name}")
            continue
        missing = [k for k in ("title", "summary", "date") if not meta.get(k)]
        if missing:
            print(f"WARNING: {f.name} skipped - missing {', '.join(missing)} in the front matter.")
            continue
        try:
            published = datetime.date.fromisoformat(meta["date"])
            updated = datetime.date.fromisoformat(meta.get("updated") or meta["date"])
        except ValueError:
            print(f"WARNING: {f.name} skipped - dates must look like 2026-12-08.")
            continue
        body = m.group(2).strip()
        found.append({
            "slug": f.stem, "path": f"/articles/{f.stem}/", "title": meta["title"],
            "seo_title": meta.get("seo_title") or meta["title"], "subtitle": meta.get("subtitle", ""),
            "summary": meta["summary"], "category": meta.get("category", "Home tips"),
            "service": meta.get("service", ""), "published": published, "updated": updated,
            "disclaimer": meta.get("disclaimer", ""), "body": body,
            "minutes": max(1, round(len(re.findall(r"\w+", body)) / 200)),
        })
    found.sort(key=lambda a: (a["published"], a["title"]), reverse=True)
    return found


ARTICLES = load_articles()


# =====================================================================
# Shared page pieces
# =====================================================================
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800'
         '&family=Manrope:wght@600;700;800&display=swap" rel="stylesheet">')

HEADER = ('<header class="site-header">\n'
          '    <a class="brand" href="/"><span class="brand-mark">CH</span><span>CHARLESTON <b>HOME SERVICES</b></span></a>\n'
          '    <nav><a href="/#directory">Find a Pro</a><a href="/rankings/">Rankings</a><a href="/articles/">Articles</a>'
          '<a href="/how-we-rank/">How we rank</a><a href="/contact/">Contact</a></nav>\n'
          '  </header>')

CONTACT_SECTION = f'''<section class="contact-section narrow" id="contact">
      <div class="contact-copy">
        <div class="eyebrow dark">GET IN TOUCH</div>
        <h2>Need to contact me?</h2>
        <p>Questions about the directory or a listing? Please get in touch using the number here.</p>
      </div>
      <a class="contact-button" href="tel:{PHONE_TEL}"><span>Call or contact</span><strong>{PHONE_DISPLAY}</strong></a>
    </section>'''


def footer_html():
    guide_links = "".join(f'<a href="{g["path"]}">{esc(g["title"].replace(f" ({YEAR})", ""))}</a>' for g in guides)
    article_block = ""
    if ARTICLES:
        links = "".join(f'<a href="{a["path"]}">{esc(short(a["title"], 62))}</a>' for a in ARTICLES[:5])
        article_block = f'\n    <div class="footer-label">LATEST ARTICLES</div>\n    <div class="footer-links guides">{links}</div>'
    return f'''<footer>
    <div class="brand"><span class="brand-mark">CH</span><span>CHARLESTON <b>HOME SERVICES</b></span></div>
    <div class="footer-links"><a href="/rankings/">Rankings</a><a href="/west-ashley/">West Ashley</a><a href="/articles/">Articles</a><a href="/how-we-rank/">How we rank</a><a href="/about/">About</a><a href="/contact/">Contact</a></div>
    <div class="footer-label">TOP RANKINGS</div>
    <div class="footer-links guides">{guide_links}</div>{article_block}
    <p>Independent local business directory · Charleston, South Carolina · Contact: <a class="footer-phone" href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a></p>
    <small>Business details are provided for informational purposes. Verify licensing, insurance, service availability, pricing, and current reviews directly with each provider.</small>
  </footer>'''


def seo_tags(title, desc, path):
    tags = [f'<meta property="og:title" content="{esc(title)}">',
            f'<meta property="og:description" content="{esc(desc)}">',
            '<meta property="og:type" content="website">',
            f'<meta property="og:site_name" content="{esc(SITE_NAME)}">']
    if SITE_URL:
        tags.insert(0, f'<link rel="canonical" href="{esc(SITE_URL + path)}">')
        tags.append(f'<meta property="og:url" content="{esc(SITE_URL + path)}">')
    return "\n  ".join(tags)


def jsonld_script(obj):
    text = json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{text}</script>'


def page(title, desc, path, body, jsonld=None):
    ld = "\n  " + jsonld_script(jsonld) if jsonld else ""
    return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}">
  {seo_tags(title, desc, path)}
  {FONTS}
  <link rel="stylesheet" href="/styles.css">{ld}
</head>
<body>
  {HEADER}

  <main>
{body}
  </main>

  {footer_html()}
</body>
</html>
'''


def hero(title, intro, crumbs, meta=""):
    items = "".join(f'<li><a href="{u}">{esc(t)}</a></li>' for t, u in crumbs[:-1])
    items += f'<li aria-current="page">{esc(crumbs[-1][0])}</li>'
    meta_html = f'\n      <div class="page-meta">{meta}</div>' if meta else ""
    return f'''    <section class="page-hero">
      <div class="page-hero-inner">
        <ol class="breadcrumbs">{items}</ol>
        <h1>{esc(title)}</h1>
        <p>{intro}</p>{meta_html}
      </div>
    </section>'''


def local_note():
    return (f'<aside class="local-note"><p><b>A note from a local.</b> {esc(LOCAL_BIO)} {esc(FORMULA_NOTE)} '
            f'<a href="/about/">More about this site</a>.</p></aside>')


def local_section():
    return f'''    <section class="local-section" id="local">
      <div>
        <div class="eyebrow dark">A LOCAL'S DIRECTORY</div>
        <h2>Local, not a national review site.</h2>
      </div>
      <div>
        <p>{esc(LOCAL_BIO)}</p>
        <p>{esc(LOCAL_PITCH)}</p>
        <p class="fine">{esc(FORMULA_NOTE)} <a href="/how-we-rank/">See how we rank</a> or <a href="/about/">read more about this site</a>.</p>
      </div>
    </section>'''


# =====================================================================
# Ranking page content
# =====================================================================
def why_text(b, rank, above):
    """Plain-English reason for the position, built only from the numbers."""
    r, rv, sc = b["rating"], b["reviewCount"], b["_score"]
    if r >= 4.9:
        rating_phrase = f"an exceptional {r:.1f}-star rating"
    elif r >= 4.7:
        rating_phrase = f"a strong {r:.1f}-star rating"
    elif r >= 4.5:
        rating_phrase = f"a solid {r:.1f}-star rating"
    else:
        rating_phrase = f"a {r:.1f}-star rating"
    if rv >= 1000:
        volume = "a very deep review history"
    elif rv >= 300:
        volume = "a deep review history"
    elif rv >= 100:
        volume = "a healthy number of reviews"
    elif rv >= 30:
        volume = "a moderate number of reviews"
    else:
        volume = "a small review base"
    text = f"{rating_phrase[0].upper()}{rating_phrase[1:]} across {rv:,} Google reviews ({volume})."
    if above is None:
        text += f" That combination earns the highest directory score on this list ({sc:.1f})."
    else:
        ar, arv, an = above["rating"], above["reviewCount"], above["company"]
        if r > ar and rv < arv:
            text += (f" It has a higher Google rating than {an} ({r:.1f} vs {ar:.1f}) but fewer reviews "
                     f"({rv:,} vs {arv:,}), which keeps it one spot lower.")
        elif r < ar and rv > arv:
            text += (f" It has more reviews than {an} ({rv:,} vs {arv:,}) but a lower Google rating "
                     f"({r:.1f} vs {ar:.1f}), which keeps it one spot lower.")
        elif r < ar and rv < arv:
            text += (f" It trails {an} on both rating ({r:.1f} vs {ar:.1f}) and review volume "
                     f"({rv:,} vs {arv:,}).")
        elif r == ar and rv < arv:
            text += f" It matches {an}'s {ar:.1f} rating but has fewer reviews ({rv:,} vs {arv:,})."
        else:
            text += f" It scores {above['_score'] - sc:.1f} points behind {an}."
    if rv < 30:
        text += " A smaller review base limits how much its rating counts toward the score."
    return text


def company_card(b, rank, above):
    phone = tel(b.get("telephone"))
    website = b.get("website") or ""
    site_link = (f'<a href="{esc(website)}" target="_blank" rel="noopener noreferrer">Website ↗</a>'
                 if re.match(r"https?://", website, re.I) else "")
    maps = esc(maps_url(b))
    call = f'<a href="tel:{esc(phone)}">Call {esc(b["telephone"])}</a>' if phone else ""
    yelp_chip = yelp_link = ""
    if yelp_visible(b):
        count = f" ({b['yelpReviews']:,})" if b.get("yelpReviews") is not None else ""
        yelp_chip = f'<span class="chip">Yelp {b["yelpRating"]:.1f} ★{count}</span>'
        if re.match(r"https?://", b.get("yelpUrl") or ""):
            yelp_link = f'<a href="{esc(b["yelpUrl"])}" target="_blank" rel="noopener noreferrer">Yelp ↗</a>'
    return f'''<article class="company-card" id="{slugify(b["company"])}">
          <div class="rank">#{rank}</div>
          <div class="company-main">
            <h3>{esc(b["company"])}</h3>
            <div class="meta">{esc(real_address(b) or "Listed for " + ", ".join(b.get("areas") or ["the Charleston area"]))}</div>
            <div class="chips"><span class="chip">{esc(b["serviceType"])}</span><span class="chip">{b["reviewCount"]:,} Google reviews</span>{yelp_chip}</div>
          </div>
          <div class="score-block">
            <div class="score">{b["_score"]:.1f}</div>
            <div class="score-label">Directory score</div>
            <div class="rating"><b>★</b> {b["rating"]:.1f} / 5</div>
          </div>
          <p class="card-why">{esc(why_text(b, rank, above))}</p>
          <div class="card-actions">{call}{site_link}{yelp_link}<a href="{maps}" target="_blank" rel="noopener noreferrer">Google Maps ↗</a></div>
        </article>'''


def rank_table(ranked):
    rows = []
    for i, b in enumerate(ranked, 1):
        phone = tel(b.get("telephone"))
        phone_cell = f'<a href="tel:{esc(phone)}">{esc(b["telephone"])}</a>' if phone else "-"
        rows.append(f'<tr><td class="pos">#{i}</td><td>{esc(b["company"])}</td>'
                    f'<td class="num"><b>{b["_score"]:.1f}</b></td><td class="num">{b["rating"]:.1f} ★</td>'
                    f'<td class="num">{b["reviewCount"]:,}</td><td class="num">{phone_cell}</td></tr>')
    return ('<div class="table-wrap"><table class="rank-table">'
            '<thead><tr><th>Rank</th><th>Company</th><th class="num">Score</th><th class="num">Google rating</th>'
            '<th class="num">Reviews</th><th class="num">Phone</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div>')


NC_HVAC_HELP = """<h2>AC repair, furnace repair, and new installs in North Charleston</h2>
      <p>Not sure where to start? Pick what you need, then call two or three companies from the list above. Ask each one first whether they handle that job in your neighborhood.</p>
      <h3>AC repair</h3>
      <p>Before you call, check that the thermostat is set to cool, the air filter is clean, and the breaker has not tripped. If a breaker trips again, leave it off and tell the company.</p>
      <h3>Furnace and heat repair</h3>
      <p><b>If you smell gas, leave the home right away and call 911 or your gas company from outside.</b> For other heating problems, check the thermostat and filter, then describe any noises, smells, or error lights when you call.</p>
      <h3>New system installation</h3>
      <p>Get more than one written estimate. Each should name the equipment and size, say whether ductwork is included, and spell out the warranty on parts and labor.</p>
      <h3>Questions to ask before hiring</h3>
      <ul>
        <li>What is your South Carolina license number?</li>
        <li>Are you insured?</li>
        <li>Is there a fee just to come out and look?</li>
        <li>Will I get the price in writing before work starts?</li>
      </ul>
      """


def build_guide(g):
    svc, area, ranked = g["svc"], g["area"], g["ranked"]
    n = len(ranked)
    top = ranked[0]
    avg = sum(b["rating"] for b in ranked) / n
    total_reviews = sum(b["reviewCount"] for b in ranked)
    both = sum(1 for b in ranked if b["serviceType"] == "Plumbing & HVAC")
    other_service = "plumbing" if svc["key"] == "hvac" else "HVAC"

    intro = (f"We ranked the {n} {svc['plural']} in our directory that are listed in or around {area}, SC. "
             f"Rankings use Google customer ratings and review volume.")
    p1 = (f"Looking for a reputable {svc['noun']} in {area}? This list compares {n} local companies side by side "
          f"so you can see who has earned the strongest reputation with customers. Each company gets a directory "
          f"score of up to 100, based on its Google rating ({PCT_RATING}% of the score) and how many Google "
          f"reviews it has ({PCT_REVIEWS}%).")
    p2 = (f"{esc(top['company'])} leads the list with a directory score of {top['_score']:.1f} "
          f"({top['rating']:.1f} stars from {top['reviewCount']:,} Google reviews). Across all {n} companies the "
          f"average Google rating is {avg:.1f} stars, and together they have {total_reviews:,} Google reviews.")
    p3 = ""
    if both:
        p3 = (f" {both} of these {'companies also offers' if both == 1 else 'companies also offer'} "
              f"{other_service} services, so you may see {'it' if both == 1 else 'them'} on our "
              f"{other_service} rankings as well.")

    detail_count = min(TOP_N, n)
    detail_heading = (f"All {n} {svc['plural']} in {area}, in detail" if n <= TOP_N
                      else f"Top {TOP_N} {svc['heading']} in {area}, in detail")
    cards = "\n        ".join(company_card(b, i, ranked[i - 2] if i > 1 else None)
                              for i, b in enumerate(ranked[:detail_count], 1))

    unranked_html = ""
    if g["unranked"]:
        names = ", ".join(esc(b["company"]) for b in g["unranked"])
        unranked_html = (f"<h2>Listed but not ranked</h2><p>{names} "
                         f"{'is' if len(g['unranked']) == 1 else 'are'} listed for {esc(area)} but "
                         f"{'does' if len(g['unranked']) == 1 else 'do'} not have a Google rating or review count "
                         f"in our data yet, so we cannot score {'it' if len(g['unranked']) == 1 else 'them'}.</p>")

    related = []
    for other in guides:
        if other is g:
            continue
        if other["svc"] is svc or other["area"] == area:
            related.append(other)
    related_html = "".join(f'<li><a href="{o["path"]}">{esc(o["title"])}</a></li>' for o in related)

    helpful = [a for a in ARTICLES if a["service"] == svc["key"]]
    helpful_html = ""
    if helpful:
        helpful_html = ("<h2>Helpful reading</h2><ul class=\"link-list\">"
                        + "".join(f'<li><a href="{a["path"]}">{esc(a["title"])}</a></li>' for a in helpful)
                        + "</ul>\n      ")
    desc = trim(f"Our {YEAR} ranking of the best {svc['plural']} in {area}, SC. Compare {n} local companies by "
                f"Google rating and review count. Top pick: {top['company']}.", 158)
    if len(f"Our {YEAR} ranking of the best {svc['plural']} in {area}, SC. Compare {n} local companies by Google rating and review count. Top pick: {top['company']}.") > 158:
        desc = trim(f"Our {YEAR} ranking of the best {svc['plural']} in {area}, SC. Compare {n} local companies "
                    f"by Google rating and review count.", 158)

    body = f'''{hero(g["title"], intro, [("Home", "/"), ("Rankings", "/rankings/"), (f"{svc['heading']} in {area}", g["path"])],
                     f"Last updated {SNAP_MONTH}. {snapshot_sentence(ranked)}")}

    <div class="page-wrap prose">
      <p>{p1}</p>
      <p>{p2}{p3}</p>

      {local_note()}

      <h2>{esc(svc["heading"])} in {esc(area)}: rankings at a glance</h2>
      {rank_table(ranked)}
      {NC_HVAC_HELP if g["path"] == "/best-hvac-companies-north-charleston-sc/" else ""}
      <h2>{esc(detail_heading)}</h2>
      <p>Here is how each company earned its spot. Scores are on the same scale across every page of this directory, so a score here can be compared with a score on any other ranking.</p>
      <div class="guide-list">
        {cards}
      </div>
      {unranked_html}

      <h2>How these rankings work</h2>
      <div class="note-box">
        <p><b>Google rating: {PCT_RATING}% of the score.</b> <b>Google review count: {PCT_REVIEWS}% of the score.</b> Review count is scaled logarithmically so a very large number of reviews does not overwhelm a company's actual rating.</p>
        <p>Scores are comparative calculations from public Google data, not Google ratings and not endorsements. <a href="/how-we-rank/">Read the full methodology</a>.</p>
      </div>

      <h2>About this list</h2>
      <p>Companies are included when their Google Maps listing has an address in {esc(area)} or when they appeared in our Google Maps research for {esc(area)}. Many {svc["plural"]} serve several nearby communities, so confirm service area, licensing, insurance, and pricing directly with any company you are considering. Ratings and review counts come from Google Maps data collected {snapshot_label(ranked)} and can change.</p>

      {helpful_html}<h2>More rankings</h2>
      <ul class="link-list">{related_html}<li><a href="/rankings/">See all rankings</a></li></ul>
    </div>

    {CONTACT_SECTION}'''

    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": g["title"], "description": desc, "dateModified": DATA_SNAPSHOT,
         "inLanguage": "en-US"},
        {"@type": "ItemList", "name": g["title"], "numberOfItems": n,
         "itemListElement": [{"@type": "ListItem", "position": i, "name": b["company"]}
                             for i, b in enumerate(ranked[:detail_count], 1)]},
    ]}
    if SITE_URL:
        ld["@graph"][0]["url"] = SITE_URL + g["path"]
        ld["@graph"].append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": "Rankings", "item": SITE_URL + "/rankings/"},
            {"@type": "ListItem", "position": 3, "name": g["title"], "item": SITE_URL + g["path"]}]})
    write(g["path"], page(g["title"], desc, g["path"], body, ld))


# =====================================================================
# Article pages and hub
# =====================================================================
def article_card(a):
    return (f'<a class="article-card" href="{a["path"]}"><span class="chip">{esc(a["category"])}</span>'
            f'<h3>{esc(a["title"])}</h3><p>{esc(a["summary"])}</p>'
            f'<div class="article-meta"><span>Updated {month_year(a["updated"])}</span>'
            f'<span>{a["minutes"]} min read</span></div></a>')


def build_article(a):
    headings = []
    body = render_blocks(a["body"].split("\n"), headings)
    if len(headings) >= 4:                                   # table of contents before the first section
        toc = ('<nav class="toc" aria-label="In this article"><b>In this article</b><ol>'
               + "".join(f'<li><a href="#{hid}">{esc(text)}</a></li>' for hid, text in headings) + "</ol></nav>")
        at = body.find("<h2")
        body = body[:at] + toc + "\n" + body[at:]

    svc = next((x for x in SERVICES if x["key"] == a["service"]), None)
    rank_links = [g for g in guides if svc and g["svc"] is svc]
    rank_html = ""
    if rank_links:
        rank_html = (f'<h2>Compare Charleston-area {esc(svc["plural"])}</h2>'
                     f'<p>Our rankings compare local {esc(svc["plural"])} by Google rating and review volume. Rankings do not '
                     f'verify licensing or insurance, so confirm those directly with any company you hire.</p>'
                     '<ul class="link-list">'
                     + "".join(f'<li><a href="{g["path"]}">{esc(g["title"])}</a></li>' for g in rank_links)
                     + '</ul>')
    others = [x for x in ARTICLES if x is not a][:3]
    more_html = ""
    if others:
        more_html = ('<h2>More articles</h2><ul class="link-list">'
                     + "".join(f'<li><a href="{x["path"]}">{esc(x["title"])}</a></li>' for x in others)
                     + '<li><a href="/articles/">See all articles</a></li></ul>')
    disclaimer = a["disclaimer"] or ("This article is for informational purposes only and is not professional advice. "
                                     "Consult a licensed professional about your specific situation.")
    desc = trim(a["summary"], 158)
    content = f'''{hero(a["title"], esc(a["subtitle"] or a["summary"]),
                     [("Home", "/"), ("Articles", "/articles/"), (short(a["title"], 52), a["path"])],
                     f"Last updated {month_year(a['updated'])}. {a['minutes']} min read.")}

    <article class="page-wrap prose article-body">
{body}
      <div class="article-end">
        {rank_html}
        {more_html}
        <p class="disclaimer">{esc(disclaimer)}</p>
      </div>
    </article>

    {CONTACT_SECTION}'''
    graph = [{"@type": "Article", "headline": short(a["title"], 110), "description": desc,
              "datePublished": a["published"].isoformat(), "dateModified": a["updated"].isoformat(),
              "inLanguage": "en-US", "publisher": {"@type": "Organization", "name": SITE_NAME}}]
    if SITE_URL:
        graph[0]["mainEntityOfPage"] = SITE_URL + a["path"]
        graph.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": "Articles", "item": SITE_URL + "/articles/"},
            {"@type": "ListItem", "position": 3, "name": short(a["title"], 110), "item": SITE_URL + a["path"]}]})
    write(a["path"], page(a["seo_title"], desc, a["path"], content, {"@context": "https://schema.org", "@graph": graph}))


def build_articles_hub():
    title = "Charleston Plumbing & HVAC Tips and Articles"
    desc = trim("Seasonal plumbing and HVAC guides for Charleston and Lowcountry homeowners: freeze protection, "
                "heating maintenance and more.", 158)
    if ARTICLES:
        cards = f'<div class="article-grid">{"".join(article_card(a) for a in ARTICLES)}</div>'
    else:
        cards = "<p>Articles are coming soon.</p>"
    body = f'''{hero("Articles and tips for Charleston homeowners",
                     "Seasonal plumbing and HVAC guides for Charleston and the Lowcountry.",
                     [("Home", "/"), ("Articles", "/articles/")],
                     f"Last updated {month_year(max(a['updated'] for a in ARTICLES))}." if ARTICLES else "")}

    <div class="page-wrap prose">
      {cards}
      <h2>Looking for a pro?</h2>
      <p>Compare local plumbing and HVAC companies in our <a href="/rankings/">rankings by city and service</a>, or search every listing in the <a href="/#directory">full directory</a>. New articles are added periodically.</p>
    </div>

    {CONTACT_SECTION}'''
    write("/articles/", page(title, desc, "/articles/", body))


def articles_section():
    if not ARTICLES:
        return ""
    return f'''    <section class="guides-section" id="articles">
      <div class="section-heading">
        <div><div class="eyebrow dark">ARTICLES</div><h2>Homeowner tips for the Lowcountry</h2></div>
      </div>
      <div class="article-grid">{"".join(article_card(a) for a in ARTICLES[:3])}</div>
      <p class="data-note"><a href="/articles/">See all articles</a>. New guides are added periodically.</p>
    </section>'''


# =====================================================================
# Hub, methodology, about, contact, 404
# =====================================================================
def guide_columns(detailed):
    cols = []
    for svc in SERVICES:
        links = []
        for g in [x for x in guides if x["svc"] is svc]:
            n = len(g["ranked"])
            if detailed:
                top = g["ranked"][0]
                links.append(f'<a href="{g["path"]}"><div><b>{esc(g["area"])}</b>'
                             f'<small>Top ranked: {esc(top["company"])} ({top["_score"]:.1f})</small></div>'
                             f'<span>{n} ranked</span></a>')
            else:
                links.append(f'<a href="{g["path"]}"><b>{esc(g["area"])}</b><span>{n} ranked</span></a>')
        cols.append(f'<div class="guide-col"><h3>Best {esc(svc["heading"])}</h3>{"".join(links)}</div>')
    return f'<div class="guide-columns">{"".join(cols)}</div>'


def build_rankings():
    title = f"Best Plumbers & HVAC Companies in the Charleston Area ({YEAR})"
    desc = trim(f"Browse our {YEAR} rankings of the best plumbing and HVAC companies in Charleston, North Charleston, "
                f"Summerville, Mount Pleasant and nearby Lowcountry communities.", 158)
    body = f'''{hero(title, "Pick your city and service to see how local companies rank by Google rating and review volume.",
                     [("Home", "/"), ("Rankings", "/rankings/")], f"Last updated {SNAP_MONTH}.")}

    <div class="page-wrap prose">
      {guide_columns(True)}
      <h2>Not seeing your city?</h2>
      <p>We only publish a ranking when we have enough companies with ratings and reviews in our data to make the comparison meaningful. You can still search every listing, with filters for service and area, in the <a href="/#directory">full directory</a>. Or learn <a href="/how-we-rank/">how the rankings work</a>.</p>
    </div>

    {CONTACT_SECTION}'''
    write("/rankings/", page(title, desc, "/rankings/", body))


def build_how_we_rank():
    title = "How We Rank Home Service Companies | " + SITE_NAME
    desc = trim(f"How {SITE_NAME} scores plumbing and HVAC companies: {PCT_RATING}% Google rating, {PCT_REVIEWS}% "
                f"Google review count, with data from Google Maps.", 158)
    scored = [b for b in data if b["_score"] is not None]
    # Worked example using real numbers from the directory
    perfect_small = min([b for b in scored if b["rating"] == 5.0], key=lambda b: b["reviewCount"], default=None)
    best = max(scored, key=lambda b: b["_score"])
    example = ""
    if perfect_small and perfect_small is not best:
        example = (f"<p><b>A worked example.</b> A company with a perfect 5.0 rating from only {perfect_small['reviewCount']:,} "
                   f"reviews scores {perfect_small['_score']:.1f} in this directory. A company rated {best['rating']:.1f} "
                   f"from {best['reviewCount']:,} reviews scores {best['_score']:.1f}. A handful of reviews cannot "
                   f"match the track record that hundreds or thousands of customers provide, and the formula reflects that.</p>")
    by_date = {}
    for b in scored:
        key = b.get("googleAsOf") or DATA_SNAPSHOT
        by_date[key] = by_date.get(key, 0) + 1
    if len(by_date) > 1:
        parts = "; ".join(f"{c} {'company' if c == 1 else 'companies'} from {long_date(datetime.date.fromisoformat(d))}"
                          for d, c in sorted(by_date.items(), reverse=True))
        source_text = (f"Ratings, review counts, phone numbers, addresses, and websites come from Google Maps listings. "
                       f"The figures were collected on more than one date: {parts}. Companies that could not be matched "
                       f"in the newest refresh keep their earlier figures until the next update.")
    else:
        source_text = (f"Ratings, review counts, phone numbers, addresses, and websites come from Google Maps listings, "
                       f"collected in a research snapshot dated {SNAP_LONG}.")
    yelp_count = sum(1 for b in data if yelp_visible(b))
    yelp_text = ""
    if yelp_count:
        yelp_text = (f" Where we found a confirmed Yelp listing ({yelp_count} {'company' if yelp_count == 1 else 'companies'} so far), "
                     f"its Yelp rating and review count appear on the company's card for reference. Yelp figures do not change a "
                     f"company's score. Yelp coverage is partial, and scoring only some companies with it would make scores "
                     f"impossible to compare.")
    body = f'''{hero("How We Rank Home Service Companies",
                     "Every company on this site is scored with the same formula, using public Google ratings and review counts.",
                     [("Home", "/"), ("How we rank", "/how-we-rank/")], f"Last updated {SNAP_MONTH}.")}

    <div class="page-wrap prose">
      <h2>The short version</h2>
      <p>Each company receives a directory score of up to 100. Two things make up that score: how highly customers rate the company on Google, and how many customers have taken the time to review it.</p>
      <div class="weights">
        <div class="weight-row"><div><b>Google rating</b><span>{PCT_RATING}% of the score</span></div><strong>{PCT_RATING}%</strong></div>
        <div class="weight-track"><i style="width:{PCT_RATING}%"></i></div>
        <div class="weight-row"><div><b>Google review count</b><span>{PCT_REVIEWS}% of the score</span></div><strong>{PCT_REVIEWS}%</strong></div>
        <div class="weight-track blue"><i style="width:{PCT_REVIEWS}%"></i></div>
        <p class="formula">Score = (normalized rating × {WEIGHT_RATING}) + (normalized review volume × {WEIGHT_REVIEWS})</p>
      </div>

      <h2>How the two parts are calculated</h2>
      <p><b>Rating:</b> the company's Google star rating divided by 5, so a 4.5-star company earns 90 out of 100 on this part.</p>
      <p><b>Review volume:</b> the logarithm of the company's review count, compared with the most-reviewed company in the directory ({MAX_REVIEWS:,} reviews). A logarithm means the first reviews count for a lot and later reviews count for less. That keeps one very large company from overwhelming everyone else, while still rewarding a long track record.</p>
      {example}

      <h2>Data source</h2>
      <p>{source_text} We do not edit ratings or review counts.{yelp_text}</p>

      <h2>Update schedule</h2>
      <p>{esc(UPDATE_NOTE)}</p>

      <h2>Which companies are included</h2>
      <p>The directory covers plumbing and HVAC companies that appeared in our Google Maps research for Charleston and nearby communities. It is not a complete list of every contractor in the area. A company that offers both plumbing and HVAC appears in both categories. A company missing a rating or a review count is shown as unranked rather than being scored as zero.</p>

      <h2>What a score does not tell you</h2>
      <p>Directory scores are comparative calculations, not Google ratings and not endorsements. They do not verify licensing, insurance, pricing, workmanship, or availability. Before hiring anyone, confirm those details directly with the company and read recent reviews yourself.</p>

      <h2>See the rankings</h2>
      <p>Browse the <a href="/rankings/">rankings by city and service</a>, or search every listing in the <a href="/#directory">full directory</a>.</p>
    </div>

    {CONTACT_SECTION}'''
    write("/how-we-rank/", page(title, desc, "/how-we-rank/", body))


def build_west_ashley():
    title = "Plumbing and HVAC in West Ashley: Who I've Used"
    desc = "A West Ashley native shares his own experiences with Blitch Plumbing, M&B Heating and Air, and Pardee Service Experts."
    by_name = {b["company"]: b for b in data}
    picks = [
        ("Blitch Plumbing", "Blitch Plumbing", "Blitch Plumbing has done several jobs at my home, and they always do a good job."),
        ("M&B Heating and Air", "M&B Heating and Air (Myatt and Bates)", "M&B worked on a rental home of mine and did all new ducting and a new air handler. Very professional."),
        ("Service Experts Charleston", "Pardee (Service Experts Charleston)", "Pardee recently installed a new unit at my home, and the project was done in a day."),
    ]
    blocks = ""
    for key, heading, story in picks:
        b = by_name[key]
        tel = re.sub(r"\D", "", b["telephone"])
        blocks += f'''
      <h2>{esc(heading)}</h2>
      <p>{esc(story)}</p>
      <p>{esc(b["serviceType"])} · {b["rating"]} stars from {b["reviewCount"]:,} Google reviews · <a href="tel:{tel}">{esc(b["telephone"])}</a> · <a href="{esc(b["website"])}" rel="noopener" target="_blank">Website</a></p>'''
    body = f'''{hero(title,
                     "I was born and raised in West Ashley and still live here. These are companies I have used myself.",
                     [("Home", "/"), ("West Ashley", "/west-ashley/")], "Last updated December 29, 2026.")}

    <div class="page-wrap prose">{blocks}

      <h2>Before you hire</h2>
      <p>Nobody paid me to write this, and none of the work was free. This is my own experience, and yours may differ. It does not change any company's directory score. Google ratings shown here can change. Confirm licensing, insurance, and pricing with any company first.</p>
      <p>Want to compare more options? See the <a href="/rankings/">rankings</a> or the <a href="/#directory">full directory</a>.</p>
    </div>

    {CONTACT_SECTION}'''
    write("/west-ashley/", page(title, desc, "/west-ashley/", body))


def build_about():
    title = "About " + SITE_NAME
    desc = trim(f"{SITE_NAME} is a Charleston directory built by a West Ashley native. Local plumbing and HVAC "
                f"companies ranked by Google rating and review volume.", 158)
    body = f'''{hero("About " + SITE_NAME,
                     "A directory of plumbing and HVAC companies in Charleston, South Carolina, built by a local.",
                     [("Home", "/"), ("About", "/about/")])}

    <div class="page-wrap prose">
      <h2>Built by a Charleston local</h2>
      <p>{esc(LOCAL_BIO)}</p>
      <p>{esc(LOCAL_PITCH)}</p>

      <h2>What this site does</h2>
      <p>Choosing a plumber or HVAC company usually means scrolling through dozens of listings and guessing which star ratings to trust. {esc(SITE_NAME)} puts local companies side by side and ranks them with one consistent formula, so you can compare quickly.</p>

      <h2>How the rankings are made</h2>
      <p>Every company is scored from its public Google rating and review count. Ratings carry the most weight, and review count adds context about how much customer feedback sits behind the rating. The formula is applied the same way to every company, and my own experience with a company does not change its score. The <a href="/how-we-rank/">methodology page</a> explains it in full.</p>

      <h2>Where to start</h2>
      <p>Browse the <a href="/rankings/">rankings by city and service</a>, or use the <a href="/#directory">full directory</a> to search and filter every listing.</p>

      <h2>Get in touch</h2>
      <p>Questions about the directory, or a detail on a listing that looks wrong? Call <a href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a>.</p>
    </div>'''
    write("/about/", page(title, desc, "/about/", body))


def build_contact():
    title = "Contact " + SITE_NAME
    desc = trim(f"Contact {SITE_NAME} by phone at {PHONE_DISPLAY} with questions about the directory or a listing.", 158)
    body = f'''{hero("Contact " + SITE_NAME,
                     "Questions about the directory or a listing? Call or contact me at the number below.",
                     [("Home", "/"), ("Contact", "/contact/")])}

    <div class="page-wrap prose">
      <p>If a company's details on this site look wrong, or you have a question about how a ranking works, please get in touch.</p>
    </div>

    {CONTACT_SECTION}'''
    write("/contact/", page(title, desc, "/contact/", body))


def build_404():
    body = f'''    <section class="page-hero">
      <div class="page-hero-inner">
        <h1>Page not found</h1>
        <p>That page does not exist. Try the <a href="/rankings/" style="color:#9fd0d8">rankings</a> or the <a href="/#directory" style="color:#9fd0d8">full directory</a>.</p>
      </div>
    </section>'''
    text = page("Page not found | " + SITE_NAME, "Page not found.", "/404.html", body)
    text = text.replace('<meta name="description"', '<meta name="robots" content="noindex">\n  <meta name="description"', 1)
    text = re.sub(r'<link rel="canonical"[^>]*>\s*', "", text)
    text = re.sub(r'<meta property="og:url"[^>]*>\s*', "", text)
    (ROOT / "404.html").write_text(text, encoding="utf-8")


# =====================================================================
# Homepage blocks, robots.txt, sitemap.xml
# =====================================================================
def inject(text, name, content):
    pattern = re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"index.html is missing the <!-- {name}:START --> / <!-- {name}:END --> markers.")
    return pattern.sub(lambda m: m.group(1) + "\n" + content + "\n    " + m.group(3), text, count=1)


def inject_inline(text, name, content):
    pattern = re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"index.html is missing the <!-- {name}:START --> / <!-- {name}:END --> markers.")
    return pattern.sub(lambda m: m.group(1) + content + m.group(3), text, count=1)


def update_homepage():
    p = ROOT / "index.html"
    text = p.read_text(encoding="utf-8")
    home_desc = "Find and compare plumbing and HVAC companies serving the Charleston, South Carolina area."
    seo = seo_tags("Charleston Home Services | Plumbing & HVAC Directory", home_desc, "/")
    guides_block = f'''    <section class="guides-section" id="rankings">
      <div class="section-heading">
        <div><div class="eyebrow dark">RANKINGS BY CITY</div><h2>Best companies near you</h2></div>
      </div>
      {guide_columns(False)}
      <p class="data-note"><a href="/rankings/">See all rankings</a>. Each ranking uses the same scoring model. Google data collected {snapshot_label([b for b in data if b["_score"] is not None])}.</p>
    </section>'''
    text = inject_inline(text, "DATES", snapshot_phrase([b for b in data if b["_score"] is not None]))
    text = inject(text, "SEO", "  " + seo)
    text = inject(text, "GUIDES", guides_block)
    text = inject(text, "LOCAL", local_section())
    text = inject(text, "ARTICLES", articles_section())
    text = inject(text, "FOOTER", "  " + footer_html())
    p.write_text(text, encoding="utf-8")


def write_robots_and_sitemap():
    robots = "User-agent: *\nAllow: /\n"
    sitemap_path = ROOT / "sitemap.xml"
    if SITE_URL:
        urls = ([(u, DATA_SNAPSHOT) for u in ["/", "/rankings/", "/articles/"]]
                + [(g["path"], DATA_SNAPSHOT) for g in guides]
                + [(a["path"], a["updated"].isoformat()) for a in ARTICLES]
                + [(u, DATA_SNAPSHOT) for u in ["/west-ashley/", "/how-we-rank/", "/about/", "/contact/"]])
        entries = "".join(f"  <url><loc>{esc(SITE_URL + u)}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls)
        sitemap_path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + entries + "</urlset>\n",
                                encoding="utf-8")
        robots += f"\nSitemap: {SITE_URL}/sitemap.xml\n"
    elif sitemap_path.exists():
        sitemap_path.unlink()
    (ROOT / "robots.txt").write_text(robots, encoding="utf-8")


# =====================================================================
# Run
# =====================================================================
if __name__ == "__main__":
    # Safety stop: never delete published articles when their source files are missing.
    if not ARTICLES and (ROOT / "articles").is_dir():
        raise SystemExit("Stopped: no articles found in content/articles, so building would delete your "
                         "published articles. Put the content folder next to build.py and run again.")

    # Remove old ranking pages first so a page that no longer qualifies does not linger.
    for old in ROOT.glob("best-*"):
        if old.is_dir():
            shutil.rmtree(old)

    if (ROOT / "articles").is_dir():
        shutil.rmtree(ROOT / "articles")
    for g in guides:
        build_guide(g)
    for a in ARTICLES:
        build_article(a)
    build_articles_hub()
    build_rankings()
    build_how_we_rank()
    build_about()
    build_west_ashley()
    build_contact()
    build_404()
    update_homepage()
    write_robots_and_sitemap()

    print(f"Built {len(guides)} ranking pages, {len(ARTICLES)} articles + articles hub, rankings hub, how-we-rank, about, contact, 404.")
    for g in guides:
        print(f"  {g['path']:<48} {len(g['ranked']):>2} ranked")
    if skipped:
        print(f"\nSkipped (fewer than {MIN_COMPANIES} ranked companies):")
        for heading, area, count in skipped:
            print(f"  {heading} in {area}: {count}")
    if SITE_URL:
        print(f"\nDomain set to {SITE_URL}: canonical tags and sitemap.xml written.")
    else:
        print("\nNo domain set yet, so canonical tags and sitemap.xml were NOT written.\n"
              "Set SITE_URL near the top of build.py to your live address, then run:  python build.py")
