// The chips reflect the server's effective search. A form submission only asks for new options.
let activeMeal = null;
function heat(plan) {
  if (plan.max_spice <= 2) return "mild";
  if (plan.min_spice >= 4) return "spicy";
  if (plan.max_spice === 3 && plan.min_spice === 2) return "medium";
  return "any";
}
function capital(s) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
function paintMeal(data) {
  activeMeal = data || null;
  const strip = $("mealStrip"),
    chips = $("mealTags");
  chips.replaceChildren();
  strip.hidden = !data?.active;
  if (strip.hidden) return;
  const p = data.active;
  const tag = (text, locked = false) => {
    const el = button("", chips, () => editMeal(), "mealTag");
    if (locked) icon(make("i", "", el), "lock");
    el.append(text);
    el.title = locked ? "Protected by your preferences" : "Edit your search";
  };
  if (p.query) tag(capital(p.query));
  else if (data.snack) tag("Snack");
  else if (p.cuisine) tag(capital(p.cuisine));
  if (p.diet !== "nonveg") tag(diets[p.diet], profile.diet === p.diet);
  for (const a of p.exclude_allergens) tag("No " + label(a), true);
  if (p.max_total != null)
    tag(
      data.under ? "Under ₹" + (p.max_total + 1) : "₹" + p.max_total + " max",
    );
  if (heat(p) !== "any") tag(capital(heat(p)));
  if (p.max_eta) tag(p.max_eta + " min");
  if (p.quantity > 1) tag("× " + p.quantity);
  if (p.min_rating) tag("★ " + p.min_rating + "+");
  if (!chips.children.length) tag("Any dish");
  chips.scrollLeft = 0;
  const fade = () => {
    const atEnd = chips.scrollLeft + chips.clientWidth >= chips.scrollWidth - 2;
    chips.style.maskImage = atEnd
      ? ""
      : "linear-gradient(to right,black calc(100% - 27px),transparent)";
  };
  chips.onscroll = fade;
  fade();
}
function editMeal() {
  if (busy || !activeMeal) return;
  const prior = activeMeal.plan,
    active = activeMeal.active;
  const form = modal("Edit this meal", "mealTemplate");
  const fields = form.elements;
  const current = {
    max_total: prior.max_total ?? "",
    max_eta: prior.max_eta ?? "",
    quantity: prior.quantity,
    min_rating: prior.min_rating || "",
    spice: heat(prior),
    diet: prior.diet || "",
    focus: "same",
  };
  for (const [k, v] of Object.entries(current)) fields[k].value = v;
  const levels = ["nonveg", "eggetarian", "veg", "jain"];
  for (const val of levels.slice(levels.indexOf(profile.diet))) {
    const opt = make("option", diets[val], fields.diet);
    opt.value = val;
  }
  fields.diet.value = [...fields.diet.options].some(
    (o) => o.value === current.diet,
  )
    ? current.diet
    : "";
  current.diet = fields.diet.value;
  fields.diet.options[0].textContent = diets[profile.diet] + " · profile";
  fields.max_total.placeholder =
    profile.budget != null ? "Profile ₹" + profile.budget : "No meal cap";
  fields.max_total.max = profile.budget ?? 100000;
  if (prior.max_total > profile.budget && profile.budget != null)
    fields.max_total.value = current.max_total = profile.budget;
  $("mealLimit").textContent = activeMeal.under
    ? "Under ₹" +
      (active.max_total + 1) +
      " allows up to ₹" +
      active.max_total +
      "."
    : "Prices apply to the whole meal.";
  for (const val of [
    "peanut",
    "tree_nut",
    "egg",
    "dairy",
    "gluten",
    "soy",
    "shellfish",
  ]) {
    const wrap = make("label", "", $("mealAllergens"));
    const control = make("input", "", wrap);
    control.type = "checkbox";
    control.value = val;
    control.name = "avoid";
    control.checked = control.disabled = active.exclude_allergens.includes(val);
    wrap.append(capital(label(val)));
    if (control.disabled) icon(make("i", "", wrap), "lock");
  }
  form.onsubmit = (e) => {
    e.preventDefault();
    const patch = {},
      changes = [];
    for (const [key, old] of Object.entries(current)) {
      const value = fields[key].value;
      if (String(old) === value) continue;
      if (["max_total", "max_eta", "quantity", "min_rating"].includes(key))
        patch[key] = value ? Number(value) : key === "min_rating" ? 0 : null;
      else patch[key] = value || null;
      changes.push(
        {
          max_total: value ? "up to ₹" + value : "profile budget",
          max_eta: value ? "within " + value + " min" : "any ETA",
          quantity: value + " serving(s)",
          min_rating: value ? "rated " + value + "+" : "any rating",
          spice: value + " spice",
          diet: diets[value] || "use profile diet",
          focus: "other dishes",
        }[key],
      );
    }
    const added = new FormData(form).getAll("avoid");
    if (added.length) {
      patch.exclude_allergens = added;
      changes.push(...added.map((x) => "no " + label(x)));
    }
    $("modal").close();
    send(
      changes.length
        ? "Update my search — " + changes.join(", ")
        : "Refresh these choices",
      false,
      patch,
    );
  };
}
function showWhy(parent, lines) {
  if (!lines?.length) return;
  const d = make("details", "", parent, "why");
  const s = make("summary", "", d);
  icon(make("i", "", s), "stars");
  s.append("Why this pick?");
  const list = make("ul", "", d);
  for (const text of lines) {
    const li = make("li", "", list);
    icon(make("i", "", li), text.startsWith("Alternative") ? "info" : "check");
    li.append(text);
  }
  make(
    "small",
    "Based on menu labels. The kitchen can’t guarantee against cross-contact.",
    d,
  );
  d.ontoggle = () => {
    if (d.open) {
      const item = d.closest(".bubble");
      (item && item.offsetHeight < $("feed").clientHeight - 15
        ? item
        : d
      ).scrollIntoView({ block: "nearest", behavior: "instant" });
    }
  };
}
function showAlternatives(parent, options) {
  if (!options?.length) return;
  const root = make("div", "", parent, "alternatives");
  make("b", "Another way to search", root);
  for (const option of options) {
    const row = button(
      "",
      root,
      () => send(option.title, false, option.patch),
      "adjustOption",
    );
    const words = make("span", "", row);
    make("strong", option.title, words);
    make("small", option.detail, words);
    icon(make("i", "", row), "right");
  }
  make(
    "small",
    "Only the selected limit changes. Your cart stays as it is.",
    root,
  );
}
async function loadTaste() {
  $("personalRow").hidden = true;
  try {
    const t = await api("taste");
    if (!t.enabled || !t.count) return;
    const specific = t.timely[0] || t.favourites[0][0];
    $("personalTitle").textContent = specific + " again?";
    $("personalText").textContent = t.timely.length
      ? "From a previous " + t.period
      : "From your past deliveries";
    $("personalRow").hidden = false;
  } catch {}
}
async function memoryDialog() {
  if (busy) return;
  modal("Your food memory");
  const content = $("content"),
    root = make("div", "", content, "tasteBox");
  async function draw(t) {
    if (!root.isConnected) return;
    root.replaceChildren();
    const row = make("label", "", root, "memorySwitch");
    row.append("Use past meals for suggestions");
    const on = make("input", "", row);
    on.type = "checkbox";
    on.checked = t.enabled;
    on.onchange = async () => {
      on.disabled = true;
      try {
        await draw(await api("taste", { enabled: on.checked }, "PUT"));
        loadTaste();
      } catch (err) {
        on.disabled = false;
        on.checked = !on.checked;
        $("formError").textContent = err.message;
      }
    };
    if (!t.enabled)
      make(
        "p",
        "Personal suggestions are paused. You can turn them back on here.",
        root,
      );
    else if (!t.count)
      make(
        "p",
        "Your first delivered meal will help Genie learn your favourites. Cancelled orders are skipped.",
        root,
      );
    else {
      make(
        "p",
        "Based on " +
          t.count +
          " delivered " +
          (t.count === 1 ? "meal" : "meals") +
          " · " +
          capital(t.period) +
          " in India",
        root,
      );
      const grid = make("div", "", root, "tasteGrid");
      for (const [name, value] of [
        ["Usual spend", "₹" + t.typical],
        ["Usual spice", t.spice + "/5"],
        ["Top cuisine", t.cuisines[0][0]],
        ["Favourite dish", t.favourites[0][0]],
      ]) {
        const box = make("div", "", grid);
        make("small", name, box);
        make("strong", value, box);
      }
      make("h3", "Frequently ordered", root);
      for (const [name, n] of t.favourites) {
        const item = make("div", "", root, "frequent");
        make("span", name, item);
        make("small", n + " ×", item);
      }
      button(
        "Find my favourites",
        root,
        () => {
          $("modal").close();
          send("Suggest from my favourites");
        },
        "primary",
      );
    }
    make(
      "small",
      "Only your last 50 delivered orders can inform these picks. Your current limits always apply.",
      root,
    );
    button(
      "Clear food memory",
      root,
      async () => {
        if (
          !confirm(
            "Forget existing meals for future suggestions? Orders and chat history will stay.",
          )
        )
          return;
        try {
          await draw(await api("taste", null, "DELETE"));
          loadTaste();
        } catch (e) {
          $("formError").textContent = e.message;
        }
      },
      "link forget",
    );
  }
  try {
    await draw(await api("taste"));
  } catch (e) {
    $("formError").textContent = e.message;
  }
}

function renderConflict(words, box, detail) {
  words.replaceChildren();
  const panel = make("section", "", words, "cartBlock");
  make("strong", "Review paused", panel, "blockTitle");
  for (const reason of detail.reasons) make("p", reason, panel, "blockReason");
  const lines = make("div", "", panel, "blockLines");
  for (const item of detail.items) {
    const row = make("div", "", lines, "row");
    make("span", item.quantity + " × " + item.name, row);
    make("b", "₹" + item.subtotal, row);
  }
  const total = make("div", "", lines, "row");
  make("b", "Cart total", total);
  make("b", "₹" + detail.total, total);
  make("small", "Your cart is unchanged. No order has been placed.", panel);
  if (detail.alternatives.length) {
    const list = make("details", "", panel, "replacementList");
    make("summary", "Compare alternatives", list);
    make(
      "small",
      "Different dishes within your limits. Prices are for a replacement meal.",
      list,
    );
    for (const pick of detail.alternatives) {
      const line = make("div", "", list, "replacement");
      const row = make("div", "", line, "row");
      make("strong", pick.quantity + " × " + pick.name, row);
      make("b", "₹" + pick.total, row);
      make(
        "small",
        pick.restaurant + " · " + pick.rating + " ★ · " + pick.minutes + " min",
        line,
      );
      make(
        "small",
        pick.allergens.length
          ? "Contains " + pick.allergens.map(label).join(", ")
          : "No listed allergens",
        line,
      );
    }
    list.ontoggle = () => {
      if (list.open) list.scrollIntoView({ block: "nearest" });
    };
  } else make("small", "No replacement found within these limits.", panel);
  const actions = make("div", "", box, "suggestions conflictActions");
  button("Edit meal", actions, editMeal);
  button("Adjust cart", actions, () => {
    $("sidebar").classList.add("open");
    const first = $("lines").querySelector("button");
    first?.focus();
  });
  button("Clear cart", actions, () => {
    modal("Clear your cart?");
    const content = $("content");
    make(
      "p",
      "This removes the current items and temporary cart limits. Your saved preferences stay in place.",
      content,
    );
    const row = make("div", "", content, "row");
    button("Keep cart", row, () => $("modal").close());
    button(
      "Yes, clear cart",
      row,
      () => {
        $("modal").close();
        send("Clear cart");
      },
      "primary",
    );
  });
}
