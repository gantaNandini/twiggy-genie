// The customer can inspect the real MCP trace, without seeing raw arguments by default.
const activities = {
  view_cart: "Checked your cart",
  search_restaurants: "Searched open restaurants",
  get_menu: "Checked menu availability",
  add_to_cart: "Added your selection",
  edit_cart: "Updated your cart",
  set_constraints: "Applied your preferences",
  preview_order: "Calculated your total",
  place_order: "Checked your confirmation",
  recent_orders: "Looked up your orders",
  track_order: "Checked delivery status",
  cancel_order: "Requested cancellation",
};
function showActivity(panel, name, args) {
  const detail = make("details", "", panel, "trace-step");
  const caption = activities[name] || name;
  make("summary", caption, detail);
  const entries = Object.entries(args)
    .map(([k, v]) => k + "=" + JSON.stringify(v))
    .join(", ");
  make("code", name + "(" + entries + ")", detail);
}
function showChoices(box, data, saved = false) {
  const group = make("div", "", box, "picks");
  const j = (data.choices?.[0] || data.highlight)?.journey;
  if (j)
    make(
      "small",
      j.centre
        ? "Distances from " + j.city + " city centre"
        : "Distances from your delivery pin",
      group,
      "originNote",
    );
  if (data.criteria?.length)
    make("small", data.criteria.join("   ·   "), group, "limits");
  for (const [index, d] of (data.choices || [data.highlight]).entries()) {
    const line = make("div", "", group, "dishOption");
    const main = make("div", "", line);
    const title = make("strong", "", main);
    const veg = make("i", "", title, "foodmark " + d.veg_type);
    veg.title =
      d.veg_type === "veg"
        ? "Vegetarian"
        : d.veg_type === "egg"
          ? "Contains egg"
          : "Non-vegetarian";
    veg.setAttribute("aria-label", veg.title);
    title.append((data.quantity > 1 ? data.quantity + " × " : "") + d.name);
    make(
      "small",
      d.venue +
        (d.journey ? " · " + place(d.journey) : " · " + d.eta_minutes + " min"),
      main,
      "venue",
    );
    if (d.journey) routeSummary(main, d.journey, false);
    make(
      "small",
      "Spice " +
        d.spice_level +
        "/5 · " +
        (d.allergens.length
          ? "Contains " + d.allergens.map(label).join(", ")
          : "No listed allergens"),
      main,
      "labels",
    );
    showWhy(main, d.why);
    const right = make("div", "", line, "pickAction");
    make("strong", "₹" + d.price * data.quantity, right);
    make("small", "★ " + d.rating.toFixed(1) + " dish", right, "dishScore");
    if (!saved && data.choices) {
      const pick = button(
        "Review",
        right,
        () => send("Review " + d.name),
        "choose",
      );
      pick.setAttribute("aria-label", "Review " + d.name);
    }
    line.style.setProperty("--delay", index * 60 + "ms");
  }
}
const stages = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];
const titles = [
  "Order placed",
  "Order accepted",
  "Being prepared",
  "On the way",
  "Delivered",
];
const captions = [
  "Waiting for the restaurant to accept your order.",
  "The restaurant has confirmed your order.",
  "The kitchen is making your meal.",
  "Your meal has left the restaurant.",
  "Enjoy your meal!",
];
function paintOrder(el, order) {
  if (el.dataset.state === order.status) return;
  el.dataset.state = order.status;
  const step = stages.indexOf(order.status);
  el.replaceChildren();
  const head = make("div", "", el, "trackingHeader");
  const badge = make("i", "", head, "statusIcon");
  icon(
    badge,
    step === 2
      ? "flame"
      : step === 3
        ? "pin"
        : step < 0
          ? "close"
          : step === 4
            ? "bag"
            : "tray",
  );
  const heading = make("div", "", head);
  make("strong", titles[step] || "Order cancelled", heading, "statusName");
  make(
    "small",
    order.cart.restaurant_name + " · ₹" + order.cart.total,
    heading,
  );
  if (order.cart.journey) {
    const j = order.cart.journey;
    make(
      "small",
      place(j) +
        " · ★ " +
        j.rating.toFixed(1) +
        " · " +
        j.distance_km +
        " km · " +
        j.eta_minutes +
        " min estimate",
      el,
      "locNote",
    );
    if (step >= 0) plot(el, j, order);
  }
  if (step >= 0) {
    const track = make("ol", "", el, "progressTrack");
    track.setAttribute("aria-label", "Order progress");
    ["Placed", "Accepted", "Preparing", "On its way", "Delivered"].forEach(
      (title, i) => {
        const node = make(
          "li",
          "",
          track,
          i < step ? "passed" : i === step ? "current" : "",
        );
        if (i === step) node.setAttribute("aria-current", "step");
        make("i", "", node);
        make("span", title, node);
      },
    );
    make("div", captions[step], el, "statusNote");
  }
  const meta = make("div", "", el, "row trackMeta");
  make("small", order.order_id, meta);
  if (step >= 0 && step < 4) make("small", "Live updates", meta, "live");
  else make("small", step < 0 ? "Cancelled" : "Complete", meta);
}
function orderPanel(order, parent) {
  const id = "order-" + order.order_id;
  let el = $(id);
  if (!el) {
    const root = parent || bubble("");
    el = make("section", "", root, "tracking");
    el.id = id;
    el.setAttribute("aria-live", "polite");
  }
  paintOrder(el, order);
  return el;
}
