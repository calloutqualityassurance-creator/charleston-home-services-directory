# Charleston Home Services Directory

A responsive, static directory website built from the uploaded workbook.

## Included
- `index.html` - the interactive directory homepage (search, filters, sorting)
- `styles.css` - styling for every page
- `app.js` - homepage search, filters, sorting, score calculation and business cards
- `businesses.json` - 74 listings exported from the workbook. This is the single source of truth.
- `update_data.py` - **spreadsheet importer.** Reads a new research workbook, updates `businesses.json`, and rebuilds every page in one step
- `data/` - put your research workbooks here. The importer also saves `last-update-report.txt` and a backup of the previous data here
- `_redirects` - tells Netlify not to serve `data/`, `content/`, the scripts or this README to the public
- `build.py` - **page generator.** Creates the ranking pages, rankings hub, methodology, about, contact and 404 pages, `robots.txt` and `sitemap.xml` from `businesses.json`
- `content/articles/` - **your articles**, one simple text file (`.md`) per article. This is the only place you write articles. See "Add an article" below.
- Generated pages (rebuilt by `build.py`; do not edit them by hand, your changes will be overwritten):
  - `best-hvac-companies-<city>-sc/` and `best-plumbers-<city>-sc/` - one ranking page per service and city
  - `articles/` (the articles hub plus one page per article)
  - `rankings/`, `how-we-rank/`, `about/`, `contact/`, `404.html`, `robots.txt`

## Ranking model
For listings with both metrics:
- Rating score = (Google rating / 5) × 100
- Review score = log(1 + review count) / log(1 + highest review count in the directory) × 100
- Directory score = (rating score × 0.63) + (review score × 0.37)

Listings missing either rating or review count are displayed as unranked rather than having missing data silently treated as zero.

The weights are set in two places that must match: `app.js` (homepage) and `WEIGHT_RATING` / `WEIGHT_REVIEWS` in `build.py` (generated pages). If you change one, change both and rebuild. The methodology page and every ranking page read their percentages from `build.py`.

## Add an article
Articles live in `content/articles/`. To publish a new one:
1. Copy an existing file in that folder and give the copy a new name. The file name becomes the web address, so use lowercase words and dashes, for example `prepare-water-heater-for-winter.md`.
2. Change the block at the top (between the two `---` lines), then replace the text underneath with your article.
3. Run `python build.py` (add your address if you have one, see below). The article appears on its own page, on the Articles page, in the homepage "Homeowner tips" section (newest three), in the footer, and in the sitemap.

**The block at the top**

    ---
    title: The headline shown on the page
    seo_title: Shorter title for Google (about 60 characters, optional)
    subtitle: One line under the headline (optional)
    summary: One or two sentences shown on article cards and in Google results
    category: Plumbing
    service: plumbing
    date: 2026-12-08
    updated: 2026-12-08
    disclaimer: Optional. Replaces the standard disclaimer at the bottom.
    ---

- `service` is `plumbing` or `hvac`. It adds a "Compare Charleston-area ..." list to the article and links the article from the matching ranking pages. Leave it blank for general articles.
- `date` is the day it was first published. When you edit an article later, change `updated` and leave `date` alone. Dates must look like `2026-12-08`.
- Add the line `draft: true` to keep an unfinished article hidden. Remove the line to publish it.

**Writing the article**

- A line starting with `## ` is a section heading. Sections automatically appear in the "In this article" list once an article has four or more.
- A line starting with `- ` is a bullet. A line starting with `- [ ] ` is a checklist item. A line starting with `1. ` is a numbered step.
- A line that is only `**bold text**` becomes a small sub-heading. Use `**bold**` inside a sentence for emphasis.
- Links: `[text](https://example.com)` for outside sites, or `[text](/rankings/)` for pages on this site.
- Leave a blank line between paragraphs and before and after every list.
- Highlight boxes start with a line like `:::takeaways`, `:::tip`, or `:::warning` and end with a line that is only `:::`. Add a title after the word, for example `:::tip Find your main water shutoff now`. See the two existing articles for examples.

If a file has a mistake (missing title, wrong date format, no `---` lines), the build skips it and prints a warning that says what to fix.

## Update the directory from a new spreadsheet
This is the step to repeat whenever you have a refreshed workbook.

1. **One-time setup:** install the Excel reader. In a terminal, run `pip install openpyxl`.
2. **Add the workbook.** Copy the new `.xlsx` file into the `data` folder.
3. **Run the update.** From the site folder, run:

        python update_data.py

   It uses the newest `.xlsx` in `data`. To pick a specific file: `python update_data.py data/My_Workbook.xlsx`. To update the data without rebuilding the pages: add `--no-build`.
4. **Read the report it prints** (also saved in `data/last-update-report.txt`). The "PLEASE CHECK THESE" list shows anything that looks off, such as a big jump in review count, a review count that went down, a rating that moved a lot, or a new or removed company.
5. **Preview** with `python -m http.server 8000`, then upload the folder to Netlify.

What the importer does:
- Finds columns by their headings, so the column order does not matter. It understands the refresh layout (Current / Prior Google columns plus Yelp columns) and the original layout (`Google Rating`, `Google Review Count`).
- Uses the **current Google rating and review count** when a company has them. A company with no current figures keeps its **prior** figures, so it stays in the rankings. Each company is stamped with the date its figures are from (`googleAsOf`), and every page shows the real date or date range, so a mixed refresh is never described as one snapshot.
- A company with no rating at all stays listed as **Unranked**.
- Saves the previous `businesses.json` in `data/backups/` before overwriting it.
- Rebuilds the sitemap, rankings, pages and homepage text, with dates taken from the data. There is nothing to edit by hand.

**Yelp.** Yelp rating, review count and profile link are stored for every company that has them. A Yelp match is shown on the site (a "Yelp 4.2 (30)" chip and a Yelp link) only when its note in the workbook does not contain the words *possible*, *likely*, *uncertain* or *unconfirmed*. Unconfirmed matches are saved but hidden. After you confirm one, change its note in the workbook to something like "Confirmed - same business" and run the update again. Yelp ratings are shown for reference only and **do not change the score**. The score stays 63% Google rating and 37% Google review count for every company, so every company can be compared. A Google 63% / Yelp 37% score would only work for companies that have a Yelp rating.

**Companies:** the importer treats the workbook as the full list. A company added to the workbook appears on the site. A company removed from the workbook disappears (the report tells you). New cities must also be added to `AREAS` in `build.py` and `KNOWN_AREAS` in `update_data.py`.

## Build the pages
`build.py` needs only Python 3.8 or newer. No packages to install. From this folder:

    python build.py

It reads `businesses.json` and rewrites every generated page. It also refreshes three marked blocks inside `index.html` (the SEO tags in `<head>`, the "Rankings by city" section, and the footer). Do not delete the `<!-- SEO:START -->`, `<!-- GUIDES:START -->` or `<!-- FOOTER:START -->` comment markers.

**Your web address** is set in `build.py` (`SITE_URL`, currently `https://bestlowcountryhomeservices.com`). With it set, every build writes `sitemap.xml` and `robots.txt` and adds canonical tags. If your address ever changes, edit `SITE_URL` and run `python build.py` again. You can also run `python build.py https://other-address.com` to build once for a different address without editing the file.

Settings you may want to change are at the top of `build.py`:
- `DATA_SNAPSHOT` - normally leave this blank. The site uses the newest `googleAsOf` date in `businesses.json` for the year in page titles and "last updated" dates, and each page shows its own real date range.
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
1. Run `python build.py` first so the sitemap and canonical tags are up to date.
2. In Netlify choose **Add new site** then **Deploy manually**, and drag in the project folder (the one containing `index.html`). Or connect a GitHub repository for automatic deploys.
3. Leave the build command blank. The publish directory is the project's top folder.
4. After connecting your domain, submit `https://bestlowcountryhomeservices.com/sitemap.xml` in Google Search Console.

## Update the listings
Edit `businesses.json` or replace it with a newly exported JSON file using the same field names. Keep the file in the same folder as `index.html`. After any change, run `python build.py` so the ranking pages update too.

Each listing has these fields: `company`, `serviceType`, `telephone`, `rating`, `reviewCount`, `googleAsOf` (the date the Google figures are from), `yelpRating`, `yelpReviews`, `yelpUrl`, `yelpMatch` (`confirmed` or `unverified`), `address`, `areaNote`, `website`, `placeId`, and `areas`. The normal way to change them is a new workbook and `python update_data.py`.

- `areaNote` is the free-text note from the research workbook and is shown on the card as written.
- `areas` is a list of clean area names used **only by the Area filter**. Allowed values: `Charleston`, `North Charleston`, `Mount Pleasant`, `James Island`, `Johns Island`, `Kiawah Island`, `Summerville`. A company can list more than one (for example `["James Island", "Johns Island"]`). The names must match the filter options in `index.html` exactly, including capitalization.
- Overall rank (#1, #2, ...) is calculated automatically from the score and stays the same no matter how a visitor sorts or filters.

## Change the contact number
The number, (843) 648-1785, lives in two places:
1. `build.py` (`PHONE_DISPLAY` and `PHONE_TEL`) - used on every generated page. Change it, then run `python build.py`.
2. `index.html` - the **Need to contact me?** section (`id="contact"`) on the homepage. Each has a visible number and a matching `tel:+18436481785` link.

## Important data notes
The uploaded workbook's Read Me tab says this is a preliminary prospect list, pagination and a second verification pass remain outstanding, some area labels are search-area notes rather than confirmed office locations, and phone numbers, websites, ratings and review counts should be verified. The site therefore labels the figures as a December 7, 2026 research snapshot. Before public launch, verify business identity, service area, contact details, licensing/insurance claims, and current review data. This starter site does not connect to Google's live data or verify Google Place IDs.
