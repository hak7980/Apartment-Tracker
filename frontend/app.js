/**
 * NYC Apartment Tracker – Frontend Application
 *
 * Communicates with the FastAPI backend at /api/.
 * Uses Leaflet for maps, Bootstrap 5 for UI components.
 */

const API = '/api';

// Reference point: 255 E 55th Street, NYC
const REF = { lat: 40.75742, lng: -73.96621, label: '255 E 55th St' };

// ── State ──────────────────────────────────────────────────────────────────
let allListings = [];       // raw from API
let filtered = [];          // after filter + sort
let currentView = 'grid';
let mainMap = null;         // Leaflet main map instance
let mainMarkers = [];       // markers on main map
let detailMap = null;       // Leaflet map inside modal
let pollTimer = null;

// Source metadata
const SOURCES = {
  craigslist:    { label: 'Craigslist',    short: 'CL',  cls: 'bg-cl' },
  streeteasy:    { label: 'StreetEasy',    short: 'SE',  cls: 'bg-se' },
  apartments_com:{ label: 'Apartments.com',short: 'AC',  cls: 'bg-ac' },
  renthop:       { label: 'RentHop',       short: 'RH',  cls: 'bg-rh' },
};

// ── Bootstrap modal ref ────────────────────────────────────────────────────
let detailModalBS = null;

// ── Init ───────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  detailModalBS = new bootstrap.Modal(document.getElementById('detailModal'));

  // Clean up detail map when modal closes (prevent duplicate map instances)
  document.getElementById('detailModal').addEventListener('hidden.bs.modal', () => {
    if (detailMap) {
      detailMap.remove();
      detailMap = null;
    }
  });

  loadListings();
  loadStats();
  checkScrapeStatus();
});

// ── Data loading ───────────────────────────────────────────────────────────
async function loadListings() {
  try {
    const res = await fetch(`${API}/listings?limit=500`);
    const data = await res.json();
    allListings = data.listings || [];
    updateFilters();
  } catch (e) {
    console.error('Failed to load listings:', e);
  }
}

async function loadStats() {
  try {
    const res = await fetch(`${API}/stats`);
    const data = await res.json();
    document.getElementById('statTotal').textContent = data.total_listings ?? '–';
    document.getElementById('statCoords').textContent = data.with_coordinates ?? '–';
    if (data.last_scraped) {
      const d = new Date(data.last_scraped);
      document.getElementById('lastUpdated').textContent =
        'Updated ' + d.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    }
  } catch (e) {
    console.error('Failed to load stats:', e);
  }
}

// ── Scraping ───────────────────────────────────────────────────────────────
async function triggerScrape() {
  try {
    await fetch(`${API}/scrape`, { method: 'POST' });
    document.getElementById('scrapeBanner').classList.remove('d-none');
    document.getElementById('btnScrape').disabled = true;
    pollScrapeStatus();
  } catch (e) {
    alert('Failed to start scraping: ' + e.message);
  }
}

async function checkScrapeStatus() {
  try {
    const res = await fetch(`${API}/scrape/status`);
    const data = await res.json();
    if (data.is_running) {
      document.getElementById('scrapeBanner').classList.remove('d-none');
      document.getElementById('btnScrape').disabled = true;
      pollScrapeStatus();
    }
  } catch (e) { /* ignore */ }
}

function pollScrapeStatus() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    try {
      const res = await fetch(`${API}/scrape/status`);
      const data = await res.json();
      const progress = data.progress || {};
      const lines = Object.entries(progress)
        .map(([k, v]) => `${SOURCES[k]?.label || k}: ${v}`)
        .join(' · ');
      document.getElementById('scrapeProgress').textContent = lines;

      if (!data.is_running) {
        clearInterval(pollTimer);
        pollTimer = null;
        document.getElementById('scrapeBanner').classList.add('d-none');
        document.getElementById('btnScrape').disabled = false;
        await loadListings();
        await loadStats();
      }
    } catch (e) { /* ignore */ }
  }, 3000);
}

// ── Filters ────────────────────────────────────────────────────────────────
function updateFilters() {
  const maxPrice = parseInt(document.getElementById('filterMaxPrice').value, 10);
  const minSqft  = parseInt(document.getElementById('filterMinSqft').value, 10);
  const transit  = parseInt(document.getElementById('filterTransit').value, 10);
  const borough  = document.getElementById('filterBorough').value;

  // Update labels
  document.getElementById('filterMaxPriceLabel').textContent = '$' + maxPrice.toLocaleString();
  document.getElementById('filterMinSqftLabel').textContent  = minSqft + ' ft²';
  document.getElementById('filterTransitLabel').textContent  = transit + ' min';

  // Selected beds
  const selectedBeds = Array.from(document.querySelectorAll('#bedFilter .btn-check:checked'))
    .map(el => parseFloat(el.value));

  // Selected sources
  const selectedSources = Array.from(document.querySelectorAll('#sourceFilter input:checked'))
    .map(el => el.value);

  filtered = allListings.filter(l => {
    if (l.price && l.price > maxPrice) return false;
    if (minSqft > 0 && l.sqft && l.sqft < minSqft) return false;
    if (transit < 45 && l.transit_time_transit && l.transit_time_transit > transit) return false;
    if (selectedBeds.length > 0 && l.bedrooms != null) {
      const beds = Math.floor(l.bedrooms);
      if (!selectedBeds.includes(beds)) return false;
    }
    if (selectedSources.length > 0 && !selectedSources.includes(l.source)) return false;
    if (borough && l.borough !== borough) return false;
    return true;
  });

  applySortAndRender();
}

function resetFilters() {
  document.getElementById('filterMaxPrice').value = 5300;
  document.getElementById('filterMinSqft').value  = 750;
  document.getElementById('filterTransit').value  = 30;
  document.getElementById('filterBorough').value  = '';
  document.querySelectorAll('#bedFilter .btn-check').forEach(el => {
    el.checked = (el.value === '1' || el.value === '2');
  });
  document.querySelectorAll('#sourceFilter input').forEach(el => { el.checked = true; });
  document.getElementById('sortBy').value = 'price_asc';
  updateFilters();
}

// ── Sort ───────────────────────────────────────────────────────────────────
function applySortAndRender() {
  const sort = document.getElementById('sortBy').value;
  const sorted = [...filtered];

  sorted.sort((a, b) => {
    switch (sort) {
      case 'price_asc':    return (a.price || 99999) - (b.price || 99999);
      case 'price_desc':   return (b.price || 0) - (a.price || 0);
      case 'distance_asc': return (a.distance_miles ?? 99) - (b.distance_miles ?? 99);
      case 'transit_asc':  return (a.transit_time_transit ?? 99) - (b.transit_time_transit ?? 99);
      case 'sqft_desc':    return (b.sqft || 0) - (a.sqft || 0);
      case 'newest':       return new Date(b.created_at || 0) - new Date(a.created_at || 0);
      default:             return 0;
    }
  });

  filtered = sorted;
  renderCurrentView();
  updateSidebarStats();
}

// ── View switching ─────────────────────────────────────────────────────────
function setView(view) {
  currentView = view;
  ['grid', 'list', 'map'].forEach(v => {
    document.getElementById(`view${cap(v)}`).classList.toggle('d-none', v !== view);
    document.getElementById(`btn${cap(v)}`).classList.toggle('active', v === view);
  });
  renderCurrentView();
}

function cap(s) { return s[0].toUpperCase() + s.slice(1); }

function renderCurrentView() {
  document.getElementById('emptyState').classList.toggle('d-none', filtered.length > 0);
  document.getElementById('countLabel').textContent =
    `${filtered.length} listing${filtered.length !== 1 ? 's' : ''}`;

  if (currentView === 'grid') renderGrid();
  else if (currentView === 'list') renderList();
  else if (currentView === 'map') renderMap();
}

// ── Grid view ──────────────────────────────────────────────────────────────
function renderGrid() {
  const container = document.getElementById('viewGrid');
  container.innerHTML = filtered.map(l => cardHTML(l)).join('');
}

function cardHTML(l) {
  const src    = SOURCES[l.source] || { label: l.source, short: l.source.slice(0,2).toUpperCase(), cls: 'bg-secondary' };
  const price  = l.price ? `$${l.price.toLocaleString()}` : 'Price N/A';
  const beds   = l.bedrooms != null ? `${l.bedrooms} BR` : '–';
  const baths  = l.bathrooms != null ? `${l.bathrooms} BA` : '';
  const sqft   = l.sqft ? `${l.sqft.toLocaleString()} ft²` : '';
  const hood   = [l.neighborhood, l.borough].filter(Boolean).join(', ') || '';
  const transit = transitBadge(l.transit_time_transit, 'subway2');
  const walk    = transitBadge(l.transit_time_walk, 'walking');

  const imgHTML = l.images && l.images.length > 0
    ? `<img class="card-img" src="${escHtml(l.images[0])}" alt="Apartment" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">`
    : '';
  const placeholderStyle = (l.images && l.images.length > 0) ? 'display:none' : '';

  return `
    <div class="listing-card" onclick="openDetail(${l.id})">
      <div class="card-img-wrap">
        ${imgHTML}
        <div class="card-img-placeholder" style="${placeholderStyle}"><i class="bi bi-building"></i></div>
        <span class="card-source-badge badge ${src.cls}">${src.short}</span>
      </div>
      <div class="card-body">
        <div class="card-price">${price}<span>/mo</span></div>
        <div class="card-meta">
          <span><i class="bi bi-door-open"></i> ${beds}</span>
          ${baths ? `<span><i class="bi bi-droplet"></i> ${baths}</span>` : ''}
          ${sqft  ? `<span><i class="bi bi-arrows-angle-expand"></i> ${sqft}</span>` : ''}
        </div>
        ${hood ? `<div class="card-neighborhood"><i class="bi bi-geo-alt text-muted"></i> ${escHtml(hood)}</div>` : ''}
        <div class="card-transit">
          ${transit}
          ${walk}
        </div>
      </div>
    </div>`;
}

function transitBadge(minutes, icon) {
  if (!minutes && minutes !== 0) return `<span class="transit-badge"><i class="bi bi-${icon}"></i> –</span>`;
  const cls = minutes <= 10 ? 'green' : minutes <= 20 ? 'yellow' : 'red';
  return `<span class="transit-badge ${cls}"><i class="bi bi-${icon}"></i> ${minutes} min</span>`;
}

// ── List view ──────────────────────────────────────────────────────────────
function renderList() {
  const tbody = document.getElementById('listBody');
  tbody.innerHTML = filtered.map(l => {
    const src = SOURCES[l.source] || { label: l.source, short: l.source.slice(0,2).toUpperCase(), cls: 'bg-secondary' };
    const thumb = l.images && l.images.length > 0
      ? `<img class="list-thumb" src="${escHtml(l.images[0])}" alt="" loading="lazy">`
      : `<div class="list-thumb-placeholder"><i class="bi bi-building"></i></div>`;
    const beds  = l.bedrooms != null ? `${l.bedrooms} BR` : '–';
    const baths = l.bathrooms != null ? `${l.bathrooms} BA` : '–';
    const hood  = [l.neighborhood, l.borough].filter(Boolean).join(', ') || '–';

    return `
      <tr onclick="openDetail(${l.id})" style="cursor:pointer">
        <td>${thumb}</td>
        <td class="fw-bold">${l.price ? '$' + l.price.toLocaleString() : '–'}</td>
        <td>${beds} · ${baths}</td>
        <td>${l.sqft ? l.sqft.toLocaleString() + ' ft²' : '–'}</td>
        <td class="text-muted">${escHtml(hood)}</td>
        <td>${l.transit_time_transit != null ? l.transit_time_transit + ' min' : '–'}</td>
        <td>${l.transit_time_walk != null ? l.transit_time_walk + ' min' : '–'}</td>
        <td><span class="badge ${src.cls}">${src.short}</span></td>
        <td>
          <a href="${escHtml(l.url)}" target="_blank" rel="noopener noreferrer"
             onclick="event.stopPropagation()" class="btn btn-sm btn-outline-secondary">
            <i class="bi bi-box-arrow-up-right"></i>
          </a>
        </td>
      </tr>`;
  }).join('');
}

// ── Map view ───────────────────────────────────────────────────────────────
function renderMap() {
  if (!mainMap) {
    mainMap = L.map('map').setView([REF.lat, REF.lng], 13);
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; <a href="https://carto.com/">CartoDB</a>',
      subdomains: 'abcd',
      maxZoom: 19,
    }).addTo(mainMap);

    // Reference point marker
    const refIcon = L.divIcon({
      className: '',
      html: '<div style="background:#f59e0b;width:18px;height:18px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 8px rgba(245,158,11,0.8);"></div>',
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });
    L.marker([REF.lat, REF.lng], { icon: refIcon })
      .addTo(mainMap)
      .bindPopup(`<strong>${REF.label}</strong><br><em>Your reference point</em>`)
      .openPopup();
  }

  // Clear old markers
  mainMarkers.forEach(m => m.remove());
  mainMarkers = [];

  const withCoords = filtered.filter(l => l.lat && l.lng);

  withCoords.forEach(l => {
    const src = SOURCES[l.source] || { cls: 'bg-secondary' };
    const color = srcColor(l.source);
    const icon = L.divIcon({
      className: '',
      html: `<div style="background:${color};width:14px;height:14px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 6px ${color}66;"></div>`,
      iconSize: [14, 14],
      iconAnchor: [7, 7],
    });

    const price = l.price ? '$' + l.price.toLocaleString() : 'N/A';
    const beds  = l.bedrooms != null ? l.bedrooms + ' BR' : '';
    const transit = l.transit_time_transit != null ? l.transit_time_transit + ' min transit' : '';
    const hood  = l.neighborhood || l.borough || '';

    const marker = L.marker([l.lat, l.lng], { icon })
      .addTo(mainMap)
      .bindPopup(`
        <div class="map-popup-price">${price}/mo</div>
        <div class="map-popup-meta">${[beds, l.sqft ? l.sqft + ' ft²' : ''].filter(Boolean).join(' · ')}</div>
        <div class="map-popup-meta">${escHtml(hood)}</div>
        ${transit ? `<div class="map-popup-meta"><i class="bi bi-subway2"></i> ${transit}</div>` : ''}
        <button class="map-popup-btn" onclick="openDetail(${l.id})">View Details</button>
      `);

    mainMarkers.push(marker);
  });

  if (withCoords.length > 0) {
    const bounds = L.latLngBounds(withCoords.map(l => [l.lat, l.lng]));
    bounds.extend([REF.lat, REF.lng]);
    mainMap.fitBounds(bounds, { padding: [40, 40] });
  }

  // Leaflet needs a size refresh after being shown
  setTimeout(() => mainMap.invalidateSize(), 100);
}

function srcColor(source) {
  const map = {
    craigslist: '#ff5500',
    streeteasy: '#00a4e4',
    apartments_com: '#7c3aed',
    renthop: '#059669',
  };
  return map[source] || '#4f80ff';
}

// ── Detail modal ───────────────────────────────────────────────────────────
async function openDetail(id) {
  let listing = allListings.find(l => l.id === id);
  if (!listing) {
    try {
      const res = await fetch(`${API}/listings/${id}`);
      listing = await res.json();
    } catch (e) {
      console.error('Failed to load listing detail:', e);
      return;
    }
  }

  const src = SOURCES[listing.source] || { label: listing.source, cls: 'bg-secondary' };

  // Title
  document.getElementById('modalTitle').textContent = listing.title || 'Apartment Details';

  // Stats
  document.getElementById('dPrice').textContent   = listing.price ? '$' + listing.price.toLocaleString() : '–';
  document.getElementById('dBeds').textContent    = listing.bedrooms != null ? listing.bedrooms + ' BR' : '–';
  document.getElementById('dBaths').textContent   = listing.bathrooms != null ? listing.bathrooms + ' BA' : '–';
  document.getElementById('dSqft').textContent    = listing.sqft ? listing.sqft.toLocaleString() + ' ft²' : '–';
  document.getElementById('dDist').textContent    = listing.distance_miles != null ? listing.distance_miles + ' mi' : '–';
  document.getElementById('dTransit').textContent = listing.transit_time_transit != null ? listing.transit_time_transit + ' min' : '–';
  document.getElementById('dWalk').textContent    = listing.transit_time_walk != null ? listing.transit_time_walk + ' min' : '–';

  // Location
  document.getElementById('dAddress').textContent = listing.address || 'Address not available';
  document.getElementById('dNeighborhood').textContent = [listing.neighborhood, listing.borough].filter(Boolean).join(', ') || '–';

  // Available
  document.getElementById('dAvailable').textContent = listing.available_date || 'Contact listing for availability';

  // Amenities
  const amenities = listing.amenities || [];
  const amenDiv = document.getElementById('dAmenities');
  if (amenities.length > 0) {
    amenDiv.innerHTML = amenities.map(a => `<span class="amenity-tag">${escHtml(a)}</span>`).join('');
    document.getElementById('amenitiesBlock').style.display = '';
  } else {
    document.getElementById('amenitiesBlock').style.display = 'none';
  }

  // Description
  const desc = (listing.description || '').trim();
  document.getElementById('dDescription').textContent = desc || 'No description available.';

  // Source badge
  const srcBadge = document.getElementById('dSource');
  srcBadge.className = `badge ${src.cls}`;
  srcBadge.textContent = src.label;

  // Original link
  document.getElementById('dOriginalLink').href = listing.url || '#';

  // Photo gallery
  buildGallery(listing.images || []);

  // Open modal first so the map container is visible
  detailModalBS.show();

  // Build detail map after modal is shown
  setTimeout(() => buildDetailMap(listing), 300);
}

function buildGallery(images) {
  const inner = document.getElementById('carouselInner');
  const noPhotos = document.getElementById('noPhotos');
  const carousel = document.getElementById('photoCarousel');

  if (!images || images.length === 0) {
    carousel.style.display = 'none';
    noPhotos.classList.remove('d-none');
    return;
  }

  carousel.style.display = '';
  noPhotos.classList.add('d-none');
  inner.innerHTML = images.map((src, i) => `
    <div class="carousel-item ${i === 0 ? 'active' : ''}">
      <img src="${escHtml(src)}" alt="Photo ${i + 1}"
           onerror="this.parentElement.style.display='none'">
    </div>
  `).join('');
}

function buildDetailMap(listing) {
  const container = document.getElementById('detailMap');

  if (detailMap) {
    detailMap.remove();
    detailMap = null;
  }

  if (!listing.lat || !listing.lng) {
    container.innerHTML = '<div class="d-flex align-items-center justify-content-center h-100 text-muted"><i class="bi bi-geo-alt-fill me-2"></i>Location not available</div>';
    return;
  }

  detailMap = L.map(container).setView([listing.lat, listing.lng], 14);
  L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; CartoDB',
    subdomains: 'abcd',
    maxZoom: 19,
  }).addTo(detailMap);

  // Apartment marker
  const aptIcon = L.divIcon({
    className: '',
    html: `<div style="background:${srcColor(listing.source)};width:16px;height:16px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 8px rgba(0,0,0,0.5);"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8],
  });
  L.marker([listing.lat, listing.lng], { icon: aptIcon })
    .addTo(detailMap)
    .bindPopup('<strong>This Apartment</strong>')
    .openPopup();

  // Reference point
  const refIcon = L.divIcon({
    className: '',
    html: '<div style="background:#f59e0b;width:14px;height:14px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 8px rgba(245,158,11,0.8);"></div>',
    iconSize: [14, 14],
    iconAnchor: [7, 7],
  });
  L.marker([REF.lat, REF.lng], { icon: refIcon })
    .addTo(detailMap)
    .bindPopup(`<strong>${REF.label}</strong><br>Your reference point`);

  // Draw a line between the two points
  L.polyline([[listing.lat, listing.lng], [REF.lat, REF.lng]], {
    color: '#4f80ff',
    weight: 2,
    dashArray: '6 6',
    opacity: 0.7,
  }).addTo(detailMap);

  // Fit both markers
  detailMap.fitBounds(
    [[listing.lat, listing.lng], [REF.lat, REF.lng]],
    { padding: [30, 30] }
  );

  detailMap.invalidateSize();
}

// ── Sidebar stats update ───────────────────────────────────────────────────
function updateSidebarStats() {
  document.getElementById('statShowing').textContent = filtered.length;
  const prices = filtered.map(l => l.price).filter(Boolean);
  if (prices.length > 0) {
    const avg = Math.round(prices.reduce((a, b) => a + b, 0) / prices.length);
    document.getElementById('statAvgPrice').textContent = '$' + avg.toLocaleString();
  } else {
    document.getElementById('statAvgPrice').textContent = '–';
  }
}

// ── Helpers ────────────────────────────────────────────────────────────────
function escHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
