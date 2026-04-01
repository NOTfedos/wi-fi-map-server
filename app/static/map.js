const map = L.map("map", {
  zoomControl: false,
  preferCanvas: true,
});

L.control.zoom({ position: "bottomright" }).addTo(map);

L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/">CARTO</a>',
  subdomains: "abcd",
  maxZoom: 20,
}).addTo(map);

const aggregateLayer = L.layerGroup().addTo(map);
const observationLayer = L.layerGroup().addTo(map);
const coverageLayer = L.layerGroup().addTo(map);

const state = {
  allNetworks: [],
  filteredNetworks: [],
  activeBssid: null,
};

const elements = {
  searchInput: document.getElementById("searchInput"),
  minObservationsInput: document.getElementById("minObservationsInput"),
  minObservationsValue: document.getElementById("minObservationsValue"),
  maxAccuracyInput: document.getElementById("maxAccuracyInput"),
  maxAccuracyValue: document.getElementById("maxAccuracyValue"),
  refreshButton: document.getElementById("refreshButton"),
  networkCount: document.getElementById("networkCount"),
  observationCount: document.getElementById("observationCount"),
  visibleCount: document.getElementById("visibleCount"),
  listMeta: document.getElementById("listMeta"),
  networkList: document.getElementById("networkList"),
  selectionCard: document.getElementById("selectionCard"),
};

function formatSsid(ssid) {
  return ssid && ssid.trim() ? ssid : "Hidden SSID";
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function getSignalColor(rssi) {
  const normalized = clamp(((rssi ?? -100) + 100) / 45, 0, 1);
  const hue = 14 + normalized * 120;
  const saturation = 78;
  const lightness = 48 - normalized * 8;
  return `hsl(${hue}, ${saturation}%, ${lightness}%)`;
}

function getMarkerRadius(network) {
  const signalBoost = clamp(((network.strongest_rssi ?? -100) + 100) / 8, 0, 7);
  return 7 + Math.min(network.observation_count, 8) + signalBoost;
}

function formatSignalValue(rssi) {
  return rssi == null ? "n/a" : `${rssi} dBm`;
}

function formatSignalRange(strongestRssi, weakestRssi) {
  if (strongestRssi == null && weakestRssi == null) {
    return "n/a";
  }
  if (strongestRssi == null || weakestRssi == null) {
    return formatSignalValue(strongestRssi ?? weakestRssi);
  }
  return `${strongestRssi} to ${weakestRssi} dBm`;
}

function createPopupHtml(network) {
  return `
    <div class="popup-card">
      <h3>${formatSsid(network.ssid)}</h3>
      <p>${network.bssid}</p>
      <div class="popup-grid">
        <div><span>Observations</span><strong>${network.observation_count}</strong></div>
        <div><span>Avg RSSI</span><strong>${formatSignalValue(network.avg_rssi)}</strong></div>
        <div><span>Spread</span><strong>${Math.round(network.spread_radius_m ?? 0)} m</strong></div>
        <div><span>Last seen</span><strong>${network.last_seen_phone_time ?? "n/a"}</strong></div>
      </div>
    </div>
  `;
}

function renderSelection(network) {
  if (!network) {
    elements.selectionCard.className = "selection-card is-empty";
    elements.selectionCard.innerHTML =
      "<p>Select a network on the map or in the list to inspect its signal history.</p>";
    return;
  }

  elements.selectionCard.className = "selection-card";
  elements.selectionCard.innerHTML = `
    <div class="selection-title">
      <div>
        <h3>${formatSsid(network.ssid)}</h3>
        <div class="selection-bssid">${network.bssid}</div>
      </div>
      <span class="badge">${network.observation_count} sightings</span>
    </div>
    <div class="selection-grid">
      <div class="selection-metric">
        <span>Estimated point</span>
        <strong>${network.estimated_latitude.toFixed(6)}, ${network.estimated_longitude.toFixed(6)}</strong>
      </div>
      <div class="selection-metric">
        <span>Signal range</span>
        <strong>${formatSignalRange(network.strongest_rssi, network.weakest_rssi)}</strong>
      </div>
      <div class="selection-metric">
        <span>Spread radius</span>
        <strong>${Math.round(network.spread_radius_m ?? 0)} m</strong>
      </div>
      <div class="selection-metric">
        <span>Last seen</span>
        <strong>${network.last_seen_phone_time ?? "n/a"}</strong>
      </div>
    </div>
  `;
}

function focusNetwork(network) {
  state.activeBssid = network.bssid;
  renderSelection(network);
  renderList();
  renderMapLayers();
}

function renderObservationOverlay(network) {
  observationLayer.clearLayers();
  coverageLayer.clearLayers();

  if (!network) {
    return;
  }

  const estimatedLatLng = [network.estimated_latitude, network.estimated_longitude];

  L.circle(estimatedLatLng, {
    radius: Math.max(20, network.spread_radius_m ?? 20),
    color: getSignalColor(network.avg_rssi),
    weight: 1.5,
    opacity: 0.5,
    fillOpacity: 0.08,
    dashArray: "6 8",
  }).addTo(coverageLayer);

  const bounds = [];
  network.points.forEach((point) => {
    const pointLatLng = [point.latitude, point.longitude];
    bounds.push(pointLatLng);

    L.circleMarker(pointLatLng, {
      radius: 5,
      color: "#17352a",
      weight: 1,
      fillColor: getSignalColor(point.rssi),
      fillOpacity: 0.7,
      opacity: 0.9,
    })
      .bindTooltip(
        `${formatSsid(point.ssid)}<br>${point.rssi ?? "n/a"} dBm<br>${point.phone_readable_time ?? "unknown time"}`
      )
      .addTo(observationLayer);

    L.polyline([estimatedLatLng, pointLatLng], {
      color: "rgba(22, 49, 38, 0.24)",
      weight: 1,
      dashArray: "4 10",
    }).addTo(observationLayer);
  });

  bounds.push(estimatedLatLng);
  if (bounds.length) {
    map.fitBounds(bounds, { padding: [48, 48], maxZoom: 18 });
  }
}

function renderMapLayers() {
  aggregateLayer.clearLayers();

  state.filteredNetworks.forEach((network) => {
    const marker = L.circleMarker(
      [network.estimated_latitude, network.estimated_longitude],
      {
        radius: getMarkerRadius(network),
        color: state.activeBssid === network.bssid ? "#17352a" : "#ffffff",
        weight: state.activeBssid === network.bssid ? 2.5 : 1.2,
        fillColor: getSignalColor(network.strongest_rssi),
        fillOpacity: 0.84,
      }
    );

    marker.bindPopup(createPopupHtml(network));
    marker.on("click", () => focusNetwork(network));
    marker.addTo(aggregateLayer);
  });

  const activeNetwork = state.filteredNetworks.find(
    (network) => network.bssid === state.activeBssid
  );
  renderObservationOverlay(activeNetwork || null);
}

function renderList() {
  const list = elements.networkList;
  list.innerHTML = "";

  if (!state.filteredNetworks.length) {
    list.innerHTML = '<div class="empty-state">No networks match the current filters.</div>';
    return;
  }

  state.filteredNetworks.forEach((network) => {
    const card = document.createElement("article");
    card.className = "network-card";
    if (state.activeBssid === network.bssid) {
      card.classList.add("is-active");
    }

    card.innerHTML = `
      <header>
        <div>
          <h3>${formatSsid(network.ssid)}</h3>
          <p>${network.bssid}</p>
        </div>
        <span class="badge">${network.observation_count}x</span>
      </header>
      <div class="network-meta">
        <span class="meta-pill">Peak ${formatSignalValue(network.strongest_rssi)}</span>
        <span class="meta-pill">Avg ${formatSignalValue(network.avg_rssi)}</span>
        <span class="meta-pill">Spread ${Math.round(network.spread_radius_m ?? 0)} m</span>
      </div>
    `;

    card.addEventListener("click", () => focusNetwork(network));
    list.appendChild(card);
  });
}

function updateStats(payload) {
  elements.networkCount.textContent = payload.total_networks;
  elements.observationCount.textContent = payload.total_observations;
  elements.visibleCount.textContent = state.filteredNetworks.length;
  elements.listMeta.textContent = `${state.filteredNetworks.length} shown`;
}

function applyFilters() {
  const query = elements.searchInput.value.trim().toLowerCase();
  state.filteredNetworks = state.allNetworks.filter((network) => {
    if (!query) {
      return true;
    }

    return (
      formatSsid(network.ssid).toLowerCase().includes(query) ||
      network.bssid.toLowerCase().includes(query)
    );
  });

  if (
    state.activeBssid &&
    !state.filteredNetworks.some((network) => network.bssid === state.activeBssid)
  ) {
    state.activeBssid = null;
  }

  renderList();
  renderMapLayers();
  elements.visibleCount.textContent = state.filteredNetworks.length;
}

async function loadData() {
  const minObservations = Number(elements.minObservationsInput.value);
  const maxAccuracy = Number(elements.maxAccuracyInput.value);
  elements.minObservationsValue.textContent = String(minObservations);
  elements.maxAccuracyValue.textContent = String(maxAccuracy);
  elements.listMeta.textContent = "Loading...";

  const response = await fetch(
    `/api/wifi-aggregated-networks?min_observations=${minObservations}&limit=500&include_points=true&max_accuracy_m=${maxAccuracy}`
  );

  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`);
  }

  const payload = await response.json();
  state.allNetworks = payload.networks;
  state.filteredNetworks = payload.networks;

  updateStats(payload);
  renderSelection(null);
  renderList();
  renderMapLayers();

  if (payload.center_latitude && payload.center_longitude) {
    map.setView([payload.center_latitude, payload.center_longitude], 17);
  } else {
    map.setView([55.751244, 37.618423], 11);
  }
}

elements.searchInput.addEventListener("input", applyFilters);
elements.minObservationsInput.addEventListener("input", () => {
  elements.minObservationsValue.textContent = elements.minObservationsInput.value;
});
elements.maxAccuracyInput.addEventListener("input", () => {
  elements.maxAccuracyValue.textContent = elements.maxAccuracyInput.value;
});
elements.refreshButton.addEventListener("click", async () => {
  try {
    await loadData();
  } catch (error) {
    elements.listMeta.textContent = error.message;
  }
});

loadData().catch((error) => {
  elements.listMeta.textContent = error.message;
  elements.networkList.innerHTML =
    '<div class="empty-state">Failed to load map data from the API.</div>';
  map.setView([55.751244, 37.618423], 11);
});
