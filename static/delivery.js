// North-up, pre-rendered city maps. The customer coordinates stay on this service.
const atlasReady = fetch("/static/maps/atlas.json")
  .then((res) => res.json())
  .catch(() => ({}));
const sheets = new Map();
function place(j) {
  return j.area === j.city ? j.city : j.area + ", " + j.city;
}
function sourceLink(parent, text, url) {
  const a = make("a", text, parent);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
}
function plot(parent, j, order = null, large = false) {
  const view = make("div", "", parent, "mapView" + (large ? " expanded" : ""));
  const canvas = make("canvas", "", view);
  canvas.setAttribute("role", "img");
  canvas.setAttribute(
    "aria-label",
    j.name +
      " to delivery point, " +
      j.distance_km +
      " km. Simulated direct line.",
  );
  if (!sheets.has(j.city)) {
    const img = new Image();
    img.src = "/static/maps/" + encodeURIComponent(j.city) + ".webp";
    sheets.set(j.city, img);
  }
  const img = sheets.get(j.city);
  const home = make("i", "", view, "point drop"),
    kitchen = make("i", "", view, "point start");
  kitchen.title = j.name;
  home.title = j.centre ? "City centre" : "Delivery point";
  icon(home, "house");
  icon(kitchen, "shop");
  const moving = order?.status === "OUT_FOR_DELIVERY";
  const rider = moving ? make("i", "", view, "courier") : null;
  if (rider) icon(rider, "bike");
  const attribution = make("div", "", view, "attribution");
  sourceLink(attribution, "OpenFreeMap", "https://openfreemap.org/");
  sourceLink(attribution, "© OpenMapTiles", "https://openmaptiles.org/");
  sourceLink(
    attribution,
    "© OpenStreetMap",
    "https://www.openstreetmap.org/copyright",
  );
  const scaleNote = make("small", "Simulated · direct line", view, "simNote");
  let atlas = null;
  function draw() {
    const w = view.clientWidth,
      h = view.clientHeight;
    if (!w || !h) return;
    const c = canvas.getContext("2d"),
      ratio = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = w * ratio;
    canvas.height = h * ratio;
    c.scale(ratio, ratio);
    const [a, b] = j.start,
      [d, e] = j.end;
    const inside = [a, b, d, e].every((n) => n >= 0 && n <= 2400);
    const zoom = Math.min(
      (w - 65) / Math.max(1, Math.abs(d - a)),
      (h - 83) / Math.max(1, Math.abs(b - e)),
      large ? 1.9 : 1,
    );
    const x = w / 2 - ((a + d) * zoom) / 2,
      y = h / 2 + 4 - ((b + e) * zoom) / 2;
    if (inside && img.naturalWidth)
      c.drawImage(img, x, y, 2400 * zoom, 2400 * zoom);
    else if (!inside || img.complete)
      scaleNote.textContent = "Schematic · simulated";
    const ax = x + a * zoom,
      ay = y + b * zoom,
      bx = x + d * zoom,
      by = y + e * zoom;
    if (atlas && inside && img.naturalWidth) {
      c.font = "600 11px DM, sans-serif";
      c.textAlign = "center";
      const placed = [
        [ax, ay, 40],
        [bx, by, 40],
      ];
      for (const [sx, sy, name] of atlas.labels) {
        const px = x + sx * zoom,
          py = y + sy * zoom,
          r = c.measureText(name).width / 2;
        if (
          px < r + 5 ||
          px > w - r - 5 ||
          py < h * 0.04 + 25 ||
          py > h - 17 ||
          placed.some(
            ([qx, qy, qr]) =>
              Math.abs(qx - px) < qr + r + 12 && Math.abs(qy - py) < 27,
          )
        )
          continue;
        placed.push([px, py, r]);
        c.lineWidth = 3;
        c.strokeStyle = "#fffff9f5";
        c.strokeText(name, px, py);
        c.fillStyle = "#5c6966";
        c.fillText(name, px, py);
      }
    }
    c.beginPath();
    c.moveTo(ax, ay);
    c.lineTo(bx, by);
    c.lineCap = "round";
    c.lineWidth = 7;
    c.strokeStyle = "#ffffff";
    c.stroke();
    c.strokeStyle = "#185b41";
    c.lineWidth = 3.5;
    c.setLineDash([6, 5]);
    c.stroke();
    function position(node, s, t) {
      node.style.left = s + "px";
      node.style.top = t + "px";
    }
    position(kitchen, ax, ay);
    position(home, bx, by);
    if (Math.hypot(ax - bx, ay - by) < 34) {
      position(kitchen, ax - 16, ay);
      position(home, bx + 16, by);
    }
    if (rider) {
      const t = Math.min(
        1,
        Math.max(0, (Date.now() / 1000 - order.created_at - 45) / 15),
      );
      position(rider, ax + t * (bx - ax), ay + t * (by - ay));
      rider.getAnimations().forEach((a) => a.cancel());
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
        rider.animate(
          [
            { left: rider.style.left, top: rider.style.top },
            { left: bx + "px", top: by + "px" },
          ],
          { duration: (1 - t) * 15000, fill: "forwards" },
        );
    }
  }
  const observer = new ResizeObserver(draw);
  observer.observe(view);
  view._cleanup = () => observer.disconnect();
  atlasReady.then((data) => {
    atlas = data[j.city];
    draw();
  });
  img.decode().then(draw).catch(draw);
  draw();
  if (!large) {
    const expand = button(
      "Expand map",
      view,
      () => openMap(j, order),
      "expandMap",
    );
    expand.setAttribute("aria-label", "Expand delivery map");
  }
  return view;
}
// Disconnect observers for cards discarded by navigation, tracking updates or sign out.
new MutationObserver((records) => {
  for (const r of records)
    for (const n of r.removedNodes) {
      if (n.nodeType !== 1 || n.isConnected) continue;
      n._cleanup?.();
      n.querySelectorAll(".mapView").forEach((el) => el._cleanup?.());
    }
}).observe(document.body, { childList: true, subtree: true });
function mapLink(parent, j) {
  const b = button("", parent, () => openMap(j), "mapLink");
  icon(make("i", "", b), "pin");
  b.append("Map");
  b.title = "Delivery map for " + j.name;
}
function routeSummary(parent, j, showCity = true) {
  const root = make("div", "", parent, "routeSummary");
  if (showCity) make("small", place(j), root, "locality");
  const stats = make("div", "", root, "routeStats");
  make("span", "★ " + j.rating.toFixed(1), stats, "score").title =
    "Restaurant rating out of 5";
  make("span", j.distance_km + " km", stats).title = j.centre
    ? "From the city centre"
    : "From your delivery point";
  make("span", j.eta_minutes + " min", stats).title =
    j.prep_minutes + " min preparation + " + j.travel_minutes + " min travel";
  mapLink(stats, j);
}
function renderMapBody(node, j, order) {
  node.replaceChildren();
  make("h3", j.name, node);
  make("small", place(j) + " · ★ " + j.rating.toFixed(1), node);
  plot(node, j, order, true);
  const dest = make("div", "", node, "routeStops");
  make("b", "From " + j.name, dest);
  make(
    "span",
    "To " +
      (j.centre ? j.city + " city centre" : "your delivery pin in " + j.city),
    dest,
  );
  make(
    "strong",
    j.distance_km + " km · " + j.eta_minutes + " min estimated",
    node,
  );
  make(
    "small",
    j.prep_minutes + " min preparation + " + j.travel_minutes + " min travel",
    node,
  );
  if (order)
    make(
      "p",
      titles[stages.indexOf(order.status)] || "Cancelled",
      node,
      "liveStage",
    );
  make(
    "p",
    "The line shows straight-line distance. This demo simulates delivery in 60 seconds. Area names are approximate.",
    node,
    "mapNotice",
  );
}
function openMap(j, order = null) {
  stopTalk();
  voice.finish("keep");
  const dialog = $("routeDialog");
  dialog.dataset.order = order?.order_id || "";
  renderMapBody($("routeContent"), j, order);
  dialog.showModal();
}
function updateMap(order) {
  if (
    $("routeDialog").open &&
    $("routeDialog").dataset.order === order.order_id &&
    order.cart.journey
  )
    renderMapBody($("routeContent"), order.cart.journey, order);
}
document.getElementById("mapClose").onclick = () => $("routeDialog").close();
document.getElementById("routeDialog").onclose = () =>
  $("routeContent").replaceChildren();
function addGeo(form) {
  const geo = button(
    "Use my current location",
    form.querySelector(".coords").parentNode,
    () => {
      if (!navigator.geolocation) {
        $("formError").textContent =
          "Location unavailable. Enter delivery coordinates below.";
        return;
      }
      geo.disabled = true;
      geo.textContent = "Locating…";
      navigator.geolocation.getCurrentPosition(
        async (loc) => {
          const a = await atlasReady;
          const [lat, lng] = a[form.elements.city.value]?.origin || [];
          const { latitude: y, longitude: x } = loc.coords;
          geo.disabled = false;
          geo.textContent = "Use my current location";
          if (!lat || Math.hypot(y - lat, x - lng) > 0.22) {
            $("formError").textContent =
              "Your location is outside the selected city area. Choose the right city or use the city centre.";
            return;
          }
          form.elements.lat.value = y.toFixed(5);
          form.elements.lng.value = x.toFixed(5);
          $("formError").textContent = "";
          geo.textContent = "Location captured · save to apply";
          form.querySelector(".coords").open = true;
        },
        () => {
          geo.disabled = false;
          geo.textContent = "Use my current location";
          $("formError").textContent =
            "Location unavailable. Enter coordinates manually or leave blank for city centre.";
        },
        { timeout: 9000 },
      );
    },
    "link geo",
  );
  geo.type = "button";
  form.querySelector(".coords").before(geo);
  const note = make(
    "small",
    "Distance uses the city centre unless you set a pin. The address label alone does not move it.",
    form,
  );
  geo.before(note);
  form.elements.city.onchange = () => {
    form.elements.lat.value = form.elements.lng.value = "";
    geo.textContent = "Use my current location";
  };
}
