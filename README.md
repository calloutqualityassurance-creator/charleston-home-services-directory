# Charleston Home Services Directory

A responsive, static directory website built from the uploaded workbook.

## Included
- `index.html` — page structure and copy
- `styles.css` — responsive styling
- `app.js` — search, filters, sorting, score calculation and business cards
- `businesses.json` — 74 listings exported from the workbook

## Ranking model
For listings with both metrics:
- Rating score = (Google rating / 5) × 100
- Review score = log(1 + review count) / log(1 + highest review count in the directory) × 100
- Directory score = (rating score × 0.63) + (review score × 0.37)

Listings missing either rating or review count are displayed as unranked rather than having missing data silently treated as zero.

## Run locally
Because the page fetches `businesses.json`, run it through a local web server rather than opening `index.html` directly. In VS Code, install the Live Server extension, right-click `index.html`, and choose **Open with Live Server**. Alternatively, from this folder run:

    python -m http.server 8000

Then open http://localhost:8000.

## Publish with Netlify
1. Create a free account at https://www.netlify.com/.
2. In Netlify, choose **Add new site** → **Deploy manually**.
3. Drag the unzipped project folder (the folder containing `index.html`) into the deployment area.
4. Netlify will publish the site and provide a temporary `*.netlify.app` address.
5. Later, connect a GitHub repository for easier updates.

## Update the listings
Edit `businesses.json` or replace it with a newly exported JSON file using the same field names. Keep the file in the same folder as `index.html`.

Each listing has these fields: `company`, `serviceType`, `telephone`, `rating`, `reviewCount`, `address`, `areaNote`, `website`, `placeId`, and `areas`.

- `areaNote` is the free-text note from the research workbook and is shown on the card as written.
- `areas` is a list of clean area names used **only by the Area filter**. Allowed values: `Charleston`, `North Charleston`, `Mount Pleasant`, `James Island`, `Johns Island`, `Kiawah Island`, `Summerville`. A company can list more than one (for example `["James Island", "Johns Island"]`). The names must match the filter options in `index.html` exactly, including capitalization.
- Overall rank (#1, #2, ...) is calculated automatically from the score and stays the same no matter how a visitor sorts or filters.

## Change the contact number
The contact phone number, (843) 648-1785, appears in two places in `index.html`: the **Need to contact me?** section (`id="contact"`) and the footer. Each has a visible number and a matching `tel:+18436481785` link, so update both when the number changes. The **Contact** link in the header just jumps to that section.

## Important data notes
The uploaded workbook's Read Me tab says this is a preliminary prospect list, pagination and a second verification pass remain outstanding, some area labels are search-area notes rather than confirmed office locations, and phone numbers, websites, ratings and review counts should be verified. The site therefore labels the figures as a December 7, 2026 research snapshot. Before public launch, verify business identity, service area, contact details, licensing/insurance claims, and current review data. This starter site does not connect to Google's live data or verify Google Place IDs.
