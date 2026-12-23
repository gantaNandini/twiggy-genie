"use strict";
const $ = (id) => document.getElementById(id);
const steps = [...document.querySelectorAll("#setup section")];
const diets = {
  veg: ["Vegetarian", "No meat or eggs"],
  jain: ["Jain", "Jain-friendly labels only"],
  eggetarian: ["Eggetarian", "Eggs and vegetarian"],
  nonveg: ["Non-vegetarian", "All menu types"],
};
const allergies = {
  peanut: "Peanut",
  tree_nut: "Tree nuts",
  dairy: "Dairy",
  egg: "Egg",
  gluten: "Gluten",
  soy: "Soy",
  shellfish: "Shellfish",
  none: "None of these",
};
let step = 0,
  prior = null;
function make(tag, text, parent) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  parent.append(el);
  return el;
}
function option(parent, type, key, title, note) {
  const label = make("label", "", parent);
  const input = make("input", "", label);
  input.type = type;
  input.name = type === "radio" ? "diet" : "avoid";
  input.value = key;
  const block = make("span", "", label);
  make("b", title, block);
  if (note) make("small", note, block);
  return input;
}
for (const [k, [name, note]] of Object.entries(diets))
  option($("diets"), "radio", k, name, note);
for (const [k, name] of Object.entries(allergies)) {
  const field = option($("allergyList"), "checkbox", k, name);
  field.onchange = () => {
    if (field.checked)
      for (const other of document.querySelectorAll("[name=avoid]"))
        if ((k === "none") !== (other.value === "none")) other.checked = false;
  };
}
for (const amount of [250, 500, 750, 1000]) {
  const button = make("button", "₹" + amount, $("amounts"));
  button.type = "button";
  button.onclick = () => {
    $("limit").value = amount;
    showAmount();
  };
}
function showAmount() {
  for (const b of $("amounts").children)
    b.setAttribute(
      "aria-pressed",
      String(b.textContent === "₹" + $("limit").value),
    );
}
$("limit").oninput = showAmount;
function values() {
  const selections = new FormData($("setup"));
  const keepPin =
    prior?.city === $("city").value &&
    prior.address === $("address").value.trim();
  return {
    city: $("city").value,
    address: $("address").value.trim(),
    diet: selections.get("diet"),
    allergens: selections.getAll("avoid").filter((v) => v !== "none"),
    budget: $("limit").valueAsNumber,
    lat: keepPin ? prior.lat : null,
    lng: keepPin ? prior.lng : null,
  };
}
function show(i) {
  step = i;
  steps.forEach((section, index) => (section.hidden = index !== i));
  $("progress").textContent = "Step " + (i + 1) + " of 4";
  document
    .querySelectorAll(".meter i")
    .forEach((x, n) => x.classList.toggle("done", n <= i));
  $("back").hidden = i === 0;
  $("nextLabel").textContent = i === 3 ? "Start ordering" : "Continue";
  $("error").textContent = "";
  if (i === 3) {
    const v = values();
    $("where").textContent = v.address + ", " + v.city;
    $("choices").textContent =
      diets[v.diet][0] +
      " · " +
      (v.allergens.length
        ? "Exclude " + v.allergens.map((k) => allergies[k]).join(", ")
        : "No listed allergies");
    showAmount();
  }
  steps[i].querySelector("h1").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
$("back").onclick = () => show(step - 1);
$("edit").onclick = () => show(0);
$("logout").onclick = async () => {
  try {
    await TwiggySession.submit("logout");
    TwiggySession.changed();
  } catch (e) {
    $("error").textContent = e.message;
  }
};
$("setup").onsubmit = async (e) => {
  e.preventDefault();
  if (!prior || $("next").disabled) return;
  const v = values();
  if (step === 0 && (!v.city || !v.address)) {
    $("error").textContent =
      "Choose a city and enter a delivery area or landmark.";
    $(v.city ? "address" : "city").focus();
    return;
  }
  if (step === 1 && !v.diet) {
    $("error").textContent = "Select a diet to continue.";
    return;
  }
  if (step === 2 && !document.querySelector("[name=avoid]:checked")) {
    $("error").textContent = "Select your allergens or choose None of these.";
    return;
  }
  if (step < 3) {
    show(step + 1);
    return;
  }
  if (!Number.isInteger(v.budget) || v.budget < 0 || v.budget > 100000) {
    $("error").textContent = "Enter a whole amount from ₹0 to ₹1,00,000.";
    return;
  }
  $("next").disabled = $("edit").disabled = $("back").disabled = true;
  try {
    await TwiggySession.submit("onboarding", v, "PUT");
    TwiggySession.changed();
  } catch (err) {
    $("error").textContent = err.message;
    $("next").disabled = $("edit").disabled = $("back").disabled = false;
  }
};
(async () => {
  try {
    const account = await TwiggySession.submit("profile", null, "GET");
    if (account.onboarded) {
      TwiggySession.refresh();
      return;
    }
    prior = account.profile;
    if (account.review_saved) {
      $("city").value = prior.city;
      $("address").value = prior.address;
      document.querySelector(
        '[name=diet][value="' + prior.diet + '"]',
      ).checked = true;
      for (const input of document.querySelectorAll("[name=avoid]"))
        input.checked = prior.allergens.includes(input.value);
    }
    $("limit").value = prior.budget ?? 500;
    $("next").disabled = false;
  } catch (err) {
    $("error").textContent = err.message + " Refresh this page to retry.";
  }
})();
