let businesses = [];
let maxReviews = 1; // Recalculated from the loaded directory in prepareData().
const $ = (id) => document.getElementById(id);

function calculateScore(b) {
  if (b.rating == null || b.reviewCount == null) return null;
  const ratingScore = (b.rating / 5) * 100;
  const reviewScore = Math.log1p(b.reviewCount) / Math.log1p(maxReviews) * 100;
  return ratingScore * 0.63 + reviewScore * 0.37;
}

// Runs once after the data loads: finds the highest review count, scores every
// listing, and assigns a permanent overall rank (#1 = best score). The rank does
// not change when the visitor searches, filters, or sorts by something else.
function prepareData() {
  maxReviews = Math.max(1, ...businesses.filter(b => b.reviewCount != null).map(b => b.reviewCount));
  businesses.forEach(b => { b.score = calculateScore(b); b.rank = null; });
  businesses
    .filter(b => b.score != null)
    .sort((a, b) => b.score - a.score || b.reviewCount - a.reviewCount || a.company.localeCompare(b.company))
    .forEach((b, i) => { b.rank = i + 1; });
}
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function areaMatches(areas, selected) {
  if (selected === "all") return true;
  return (areas || []).includes(selected);
}
// The spreadsheet uses "Address not returned" when there is no address. Never show that to visitors.
function realAddress(b) {
  return b.address && !/not (returned|provided|listed)/i.test(b.address) ? b.address : "";
}
function areaLine(b) {
  return b.areas && b.areas.length ? `Listed for ${b.areas.join(", ")}` : "Charleston area";
}
function mapsUrl(b) {
  const where = realAddress(b) || `${(b.areas && b.areas[0]) || "Charleston"}, SC`;
  const id = b.placeId ? `&query_place_id=${encodeURIComponent(b.placeId)}` : "";
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${b.company} ${where}`)}${id}`;
}
function render() {
  const q = $("search").value.trim().toLowerCase();
  const service = $("service-filter").value;
  const area = $("area-filter").value;
  const sort = $("sort").value;
  let list = businesses.filter(b => {
    const haystack = [b.company,b.serviceType,b.telephone,realAddress(b),...(b.areas || [])].join(" ").toLowerCase();
    return (!q || haystack.includes(q)) &&
      (service === "all" || b.serviceType === service) &&
      areaMatches(b.areas, area);
  });
  list.sort((a,b) => {
    if (sort === "name") return a.company.localeCompare(b.company);
    if (sort === "rating") return (b.rating ?? -1) - (a.rating ?? -1);
    if (sort === "reviews") return (b.reviewCount ?? -1) - (a.reviewCount ?? -1);
    return (b.score ?? -1) - (a.score ?? -1);
  });
  $("result-count").textContent = `Showing ${list.length} ${list.length === 1 ? "company" : "companies"}`;
  $("hero-count").textContent = businesses.length;
  $("company-list").innerHTML = list.map((b) => {
    const score = b.score == null ? null : b.score.toFixed(1);
    const phone = (b.telephone || "").replace(/[^\d+]/g, "");
    const website = b.website && /^https?:\/\//i.test(b.website) ? `<a href="${esc(b.website)}" target="_blank" rel="noopener noreferrer">Website ↗</a>` : "";
    const maps = esc(mapsUrl(b));
    const yelpOk = b.yelpRating != null && b.yelpMatch === "confirmed";
    const yelpChip = yelpOk ? `<span class="chip">Yelp ${b.yelpRating.toFixed(1)} ★${b.yelpReviews != null ? ` (${b.yelpReviews.toLocaleString()})` : ""}</span>` : "";
    const yelpLink = yelpOk && b.yelpUrl && /^https?:\/\//i.test(b.yelpUrl) ? `<a href="${esc(b.yelpUrl)}" target="_blank" rel="noopener noreferrer">Yelp ↗</a>` : "";
    return `<article class="company-card ${score == null ? "unranked" : ""}">
      <div class="rank" title="${score == null ? "Not ranked" : "Overall rank"}">${score == null ? "—" : `#${b.rank}`}</div>
      <div class="company-main">
        <h3>${esc(b.company)}</h3>
        <div class="meta">${esc(realAddress(b) || areaLine(b))}</div>
        <div class="chips"><span class="chip">${esc(b.serviceType)}</span><span class="chip">${b.reviewCount == null ? "Review count unavailable" : `${b.reviewCount.toLocaleString()} Google reviews`}</span>${yelpChip}</div>
      </div>
      <div class="score-block">
        <div class="score">${score == null ? "Unranked" : score}</div>
        <div class="score-label">${score == null ? "Missing data" : "Directory score"}</div>
        <div class="rating">${b.rating == null ? "No rating" : `<b>★</b> ${b.rating.toFixed(1)} / 5`}</div>
      </div>
      <div class="card-actions">${phone ? `<a href="tel:${esc(phone)}">Call ${esc(b.telephone)}</a>` : ""}${website}${yelpLink}<a href="${maps}" target="_blank" rel="noopener noreferrer">Google Maps ↗</a></div>
    </article>`;
  }).join("");
  $("empty-state").hidden = list.length !== 0;
}
["search","service-filter","area-filter","sort"].forEach(id => $(id).addEventListener(id === "search" ? "input" : "change", render));
fetch("businesses.json").then(r => { if (!r.ok) throw new Error("Could not load business data"); return r.json(); })
  .then(data => { businesses = data; prepareData(); render(); })
  .catch(() => { $("company-list").innerHTML = '<div class="empty-state">The business data could not be loaded. Please make sure businesses.json is in the same folder as index.html.</div>'; });