# Charleston Home Services Directory

A responsive, static directory website built from the uploaded workbook.

## Included
- `index.html` - the interactive directory homepage (search, filters, sorting)
- `styles.css` - styling for every page
- `app.js` - homepage search, filters, sorting, score calculation and business cards
- `businesses.json` - 74 listings exported from the workbook. This is the single source of truth.
- `build.py` - **page generator.** Creates the ranking pages, rankings hub, methodology, about, contact and 404 pages, `robots.txt` and `sitemap.xml` from `businesses.json`
- Generated pages (rebuilt by `build.py`; do not edit them by hand, your changes will be overwritten):
  - `best-hvac-companies-<city>-sc/` and `best-plumbers-<city>-sc/` - one ranking page per service and city
  - `rankings/`, `how-we-rank/`, `about/`, `contact/`, `404.html`, `robots.txt`

## Ranking model
For listings with both metrics:
- Rating score = (Google rating / 5) × 100
- Review score = log(1 + review count) / log(1 + highest review count in the directory) × 100
- Directory score = (rating score × 0.63) + (review score × 0.37)

Listings missing either rating or review count are displayed as unranked rather than having missing data silently treated as zero.

The weights are set in two places that must match: `app.js` (homepage) and `WEIGHT_RATING` / `WEIGHT_REVIEWS` in `build.py` (generated pages). If you change one, change both and rebuild. The methodology page and every ranking page read their percentages from `build.py`.

## Build the pages
`build.py` needs only Python 3.8 or newer. No packages to install. From this folder:

    python build.py

It reads `businesses.json` and rewrites every generated page. It also refreshes three marked blocks inside `index.html` (the SEO tags in `<head>`, the "Rankings by city" section, and the footer). Do not delete the `<!-- SEO:START -->`, `<!-- GUIDES:START -->` or `<!-- FOOTER:START -->` comment markers.

**Once you have your real web address** (your own domain, or the `*.netlify.app` address Netlify gives you), run:

    python build.py https://www.yourdomain.com

That adds canonical tags and writes `sitemap.xml`, which Google needs. Run it again, with the address, every time you rebuild. Without the address, no sitemap is written.

Settings you may want to change are at the top of `build.py`:
- `DATA_SNAPSHOT` - the date your ratings and review counts were collected. Update it whenever you refresh the data. It sets the year in page titles and the "last updated" dates.
- `MIN_COMPANIES` - a city + service page is only built when it has at least this many ranked companies (default 4). Thin pages rarely rank. Mount Pleasant HVAC (2), James Island HVAC (1), Kiawah Island HVAC (3) and Kiawah Island plumbing (2) are skipped for this reason. They appear automatically once you add enough companies.
- `TOP_N` - how many companies get a detailed card on each page (default 10). Every ranked company still appears in the table.
- `UPDATE_NOTE` - the update-schedule wording on the methodology page. It currently makes no promise about how often you refresh. Change it if you want to state a schedule you will keep.
- `LOCAL_BIO` / `LOCAL_PITCH` / `FORMULA_NOTE` - the personal "local" story. It appears in the homepage section **Local, not a national review site**, in a **A note from a local** box on every ranking page, and on the About page. Edit the wording once in `build.py` and run the build.
- `AREAS` / `SERVICES` - the cities and services that get pages.
- `PHONE_DISPLAY` / `PHONE_TEL` - the contact number used on every generated page.

To add a city: add it to the `areas` list of the right companies in `businesses.json`, add it to `AREAS` in `build.py` and to the Area filter in `index.html`, then run the build.

## Run locally
Because the page fetches `businesses.json`, run it through a local web server rather than opening `index.html` directly. In VS Code, install the Live Server extension, right-click `index.html`, and choose **Open with Live Server**. Alternatively, from this folder run:

    python -m http.server 8000

Then open http://localhost:8000.

## Publish with Netlify
The generated pages are plain files, so Netlify needs no build step.
1. Run `python build.py https://your-address` first so the sitemap and canonical tags are included.
2. In Netlify choose **Add new site** then **Deploy manually**, and drag in the project folder (the one containing `index.html`). Or connect a GitHub repository for automatic deploys.
3. Leave the build command blank. The publish directory is the project's top folder.
4. After connecting your domain, submit `https://your-address/sitemap.xml` in Google Search Console.

## Update the listings
Edit `businesses.json` or replace it with a newly exported JSON file using the same field names. Keep the file in the same folder as `index.html`. After any change, run `python build.py` so the ranking pages update too.

Each listing has these fields: `company`, `serviceType`, `telephone`, `rating`, `reviewCount`, `address`, `areaNote`, `website`, `placeId`, and `areas`.

- `areaNote` is the free-text note from the research workbook and is shown on the card as written.
- `areas` is a list of clean area names used **only by the Area filter**. Allowed values: `Charleston`, `North Charleston`, `Mount Pleasant`, `James Island`, `Johns Island`, `Kiawah Island`, `Summerville`. A company can list more than one (for example `["James Island", "Johns Island"]`). The names must match the filter options in `index.html` exactly, including capitalization.
- Overall rank (#1, #2, ...) is calculated automatically from the score and stays the same no matter how a visitor sorts or filters.

## Change the contact number
The number, (843) 648-1785, lives in two places:
1. `build.py` (`PHONE_DISPLAY` and `PHONE_TEL`) - used on every generated page. Change it, then run `python build.py`.
2. `index.html` - the **Need to contact me?** section (`id="contact"`) on the homepage. Each has a visible number and a matching `tel:+18436481785` link.

## Important data notes
The uploaded workbook's Read Me tab says this is a preliminary prospect list, pagination and a second verification pass remain outstanding, some area labels are search-area notes rather than confirmed office locations, and phone numbers, websites, ratings and review counts should be verified. The site therefore labels the figures as a December 7, 2026 research snapshot. Before public launch, verify business identity, service area, contact details, licensing/insurance claims, and current review data. This starter site does not connect to Google's live data or verify Google Place IDs.
