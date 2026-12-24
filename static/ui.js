const $ = (id) => document.getElementById(id);
const paths = {
  lock: "M5 10H19V21H5ZM8 10V7A4 4 0 0 1 16 7V10M12 15V17",
  check: "M4 12L9 17L20 6",
  info: "M12 3A9 9 0 1 1 12 21A9 9 0 0 1 12 3M12 8V9M12 12V16",
  shop: "M3 10L5 4H19L21 10Q21 14 17 12L15 11Q12 14 9 11Q6 14 3 11V10M5 13V21H19V13M10 21V16H14V21",
  house: "M2 11L12 3L22 11M5 10V21H19V10M10 21V15H14V21",
  bike: "M8 17A3 3 0 1 1 2 17A3 3 0 0 1 8 17M22 17A3 3 0 1 1 16 17A3 3 0 0 1 22 17M5 17L10 9H16L11 17H5L8 9M19 17L15 5H12M6 6H10",
  chats: "M21 12A9 9 0 1 0 5 18L3 22L9 20.5Q20 22 21 12ZM8 10H16M8 14H13",
  wave: "M3 11V14M7 7V17M11 3V21M15 6V18M19 9V15M22 11V13",
  trash: "M3 6H21M9 6V3H15V6M5 6L6 21H18L19 6M10 10V17M14 10V17",
  stop: "M6 6H18V18H6Z",
  menu: "M4 6H20M4 12H20M4 18H20",
  plus: "M5 12H19M12 5V19",
  tray: "M2 17H22M4 17A8 8 0 0 1 20 17M10 6H14M6 20H18M12 4V6",

  stars: "M10 2Q10 11 2 12Q10 13 10 22Q11 13 19 12Q11 11 10 2ZM19 2V8M16 5H22",
  pin: "M20 10C20 16 12 22 12 22S4 16 4 10A8 8 0 1 1 20 10ZM15 10A3 3 0 1 1 9 10A3 3 0 1 1 15 10",
  down: "M6 9L12 15L18 9",
  right: "M9 6L15 12L9 18",
  arrow: "M6 18L18 6H8M18 6V16",
  mute: "M11 4L5 9H2V15H5L11 20ZM16 9L22 15M22 9L16 15",
  sound: "M11 4L5 9H2V15H5L11 20ZM15 9Q18 12 15 15M18 5Q25 12 18 19",
  user: "M16 8A4 4 0 1 1 8 8A4 4 0 1 1 16 8M4 21Q4 15 12 15T20 21",
  bag: "M4 7H20L21 21H3ZM8 10V6A4 4 0 0 1 16 6V10",
  flame: "M13 2Q14 8 9 11L7 7C-6 24 26 28 19 10L16 13Q18 6 13 2Z",
  leaf: "M20 3C17 6 2 1 4 14C6 24 23 21 20 3ZM3 21L14 10",
  cake: "M3 21H21V12H3ZM3 16Q6 13 9 16T15 16T21 16M8 12V8H16V12M12 8V6M12 2V3",
  clock: "M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12M12 6V12L16 14",
  mic: "M9 5A3 3 0 0 1 15 5V12A3 3 0 0 1 9 12ZM5 11A7 7 0 0 0 19 11M12 18V22M9 22H15",
  send: "M12 20V4M5 11L12 4L19 11",
  shield: "M12 2L21 6Q21 18 12 22Q3 18 3 6ZM8 12L11 15L16 9",
  sliders:
    "M3 7H7M11 7H21M3 17H13M17 17H21M11 7A2 2 0 1 1 7 7A2 2 0 1 1 11 7M17 17A2 2 0 1 1 13 17A2 2 0 1 1 17 17",
  history: "M3 4V10H9M3 10A9 9 0 1 1 4 17M12 7V12L16 15",
  close: "M5 5L19 19M19 5L5 19",
};
function icon(el, name) {
  el.innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
    paths[name] +
    '"/></svg>';
}
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => icon(el, el.dataset.icon));
function make(tag, text, parent, cls = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  parent.append(el);
  return el;
}
function button(label, parent, action, cls = "link") {
  const el = make("button", label, parent, cls);
  el.onclick = action;
  return el;
}
let profile,
  email,
  approval = null,
  checkoutKind = null,
  busy = false,
  spoken = false,
  timer;
const follows = new Map();
function toast(message) {
  clearTimeout(timer);
  $("toast").hidden = false;
  $("toast").textContent = message;
  timer = setTimeout(() => ($("toast").hidden = true), 4000);
}
async function request(path, body, method, signal) {
  const headers = { "Content-Type": "application/json" };
  headers["X-Twiggy-Web"] = TwiggySession.tag;
  const response = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    headers,
    body: body ? JSON.stringify(body) : null,
    signal,
  });
  if (response.status === 401) TwiggySession.refresh();
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const message = Array.isArray(error.detail)
      ? error.detail[0].msg
      : error.detail;
    const failure = new Error(message || "Could not connect. Try again.");
    failure.status = response.status;
    throw failure;
  }
  return response;
}
async function api(...args) {
  return (await request(...args)).json();
}
async function events(response, handler) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    pending += value;
    const blocks = pending.split("\n\n");
    pending = blocks.pop();
    for (const block of blocks) {
      const [type, data] = block.split("\n");
      handler(type.slice(7), JSON.parse(data.slice(6)));
    }
  }
}
const diets = {
  veg: "Vegetarian",
  nonveg: "Non-veg",
  eggetarian: "Eggetarian",
  jain: "Jain",
};
const label = (a) => a.replace("_", " ");
function renderProfile() {
  $("city").querySelector("span").textContent = profile.city;
  $("tags").replaceChildren();
  for (const text of [
    diets[profile.diet],
    ...profile.allergens.map((a) => "No " + label(a)),
    profile.budget == null ? "No budget cap" : "₹" + profile.budget + " budget",
  ])
    make("span", text, $("tags"), "tag");
  $("address").textContent = profile.address + ", " + profile.city;
}
async function renderCart() {
  const cart = await api("cart");
  const lines = $("lines"),
    budget = $("budget");
  lines.replaceChildren();
  budget.replaceChildren();
  const count = cart.items.reduce((n, x) => n + x.quantity, 0);
  $("count").textContent = $("mobileCart").querySelector("b").textContent =
    count;
  $("clear").hidden = !count;
  $("invite").hidden = !count;
  if (
    !count &&
    (cart.exclusions.length > profile.allergens.length ||
      cart.requested_diet ||
      cart.eta_limit ||
      cart.budget !== profile.budget)
  ) {
    $("clear").hidden = false;
  }
  if (!count) {
    lines.innerHTML =
      '<div class="empty"><i id="emptyIcon"></i><strong>Your cart is empty</strong><small>Ask Genie or browse a menu to add your first dish.</small></div>';
    icon($("emptyIcon"), "tray");
  } else {
    make("small", cart.restaurant_name, lines);
    if (cart.journey) routeSummary(lines, cart.journey);
    for (const x of cart.items) {
      const line = make("div", "", lines, "line");
      make("strong", x.name, line);
      make(
        "small",
        "Spice " +
          x.spice_level +
          "/5 · " +
          (x.allergens.length
            ? "Contains " + x.allergens.map(label).join(", ")
            : "No listed allergens"),
        line,
      );
      const row = make("div", "", line, "row"),
        counter = make("span", "", row);
      button("−", counter, () => edit(x, -1));
      make("strong", x.quantity, counter);
      button("+", counter, () => edit(x, 1));
      make("strong", "₹" + x.subtotal, row);
    }
  }
  const extra = cart.exclusions
    .filter((x) => !profile.allergens.includes(x))
    .map((x) => "No " + label(x));
  if (cart.requested_diet) extra.push(diets[cart.requested_diet]);
  if (cart.eta_limit) extra.push("Within " + cart.eta_limit + " min");
  if (extra.length) make("small", extra.join(" · "), budget, "restrictions");
  const row = make("div", "", budget, "row");
  make("strong", "Total", row);
  make(
    "span",
    "₹" + cart.total + (cart.budget != null ? " of ₹" + cart.budget : ""),
    row,
  );
  if (cart.budget) {
    const meter = make("meter", "", budget);
    meter.max = cart.budget;
    meter.value = cart.total;
    meter.setAttribute("aria-label", "Budget used");
  }
  button(
    "Change budget",
    budget,
    () => send("Change my cart budget"),
    "link changeBudget",
  );
  if (count)
    button("Review cart", budget, () => send("Review cart"), "primary");
}
function clearApproval() {
  approval = null;
  checkoutKind = null;
  heardApproval = null;
  $("orderActions").replaceChildren();
  document
    .querySelector(".footer")
    .insertBefore($("orderActions"), $("shortcuts"));
}
async function edit(x, delta) {
  if (busy) return;
  clearApproval();
  try {
    const cart = await api(
      "cart?dish_id=" + x.id + "&quantity=" + (x.quantity + delta),
      null,
      "PATCH",
    );
    await renderCart();
    if (cart.items.length) await send("Review cart");
  } catch (e) {
    toast(e.message);
  }
}
function scroll() {
  $("feed").scrollTop = $("feed").scrollHeight;
}
function bubble(text, mine = false) {
  $("welcome").hidden = true;
  $("shortcuts").hidden = false;
  const el = make("div", text, $("messages"), mine ? "bubble mine" : "bubble");
  if (!mine) {
    const stamp = make("div", "", el, "stamp");
    make("img", "", stamp).src = "/static/mark.svg";
    make("b", "Genie", stamp);
  }
  scroll();
  return el;
}
async function follow(order) {
  const id = order.order_id;
  if (follows.has(id) || ["DELIVERED", "CANCELLED"].includes(order.status))
    return;
  const control = new AbortController();
  follows.set(id, control);
  try {
    orderPanel(order);
    await events(
      await request("orders/" + id + "/events", null, "GET", control.signal),
      (type, o) => {
        const current = $("order-" + id);
        if (current) paintOrder(current, o);
        const detail = document.querySelector('[data-archive="' + id + '"]');
        if (detail) paintOrder(detail, o);
        updateMap(o);
        if (o.status === "DELIVERED") loadTaste();
      },
    );
  } catch (e) {
    if (e.name !== "AbortError") toast("Tracking paused. Check recent orders.");
  } finally {
    follows.delete(id);
  }
}
async function send(message, fromInput = false, adjust = null) {
  const focusBack = fromInput || document.activeElement === $("query");
  message = message.trim();
  if (busy || !message.trim()) return;
  if (voice.active() && talking && !fromInput) {
    if ($("query").value.trim())
      return toast("End voice or finish your sentence first.");
    stopTalk();
  }
  if (voice.active()) {
    toast("Finish dictation first. Stop to edit, or tap Send.");
    return;
  }
  if (message.length > 1200) {
    toast("Please shorten your message to 1200 characters.");
    return;
  }
  if (talking && !fromInput) stopTalk();
  window.speechSynthesis?.cancel();
  $("toast").hidden = true;
  $("messages")
    .querySelectorAll(".suggestions")
    .forEach((el) => el.remove());
  $("messages")
    .querySelectorAll(".choose,.prefLink,.budgetField,.alternatives")
    .forEach((b) => b.remove());
  $("mic").disabled = true;
  busy = true;
  $("send").disabled = true;
  $("sidebar").classList.remove("open");
  const proof = approval;
  clearApproval();
  if (fromInput) $("query").value = "";
  resizeQuery();
  const previous = $("messages").lastElementChild;
  bubble(message, true);
  if (focusBack && matchMedia("(pointer:fine)").matches)
    $("query").focus({ preventScroll: true });
  const box = bubble(""),
    words = make("div", "", box, "answer"),
    details = make("details", "", box, "activity"),
    summary = make("summary", "How Genie checked this", details);
  details.hidden = true;
  const typing = make("div", "", words, "typing");
  typing.setAttribute("aria-label", "Genie is thinking");
  for (let i = 0; i < 3; i++) make("i", "", typing);
  let card = false;
  let count = 0,
    received = false;
  const control = new AbortController();
  const timeout = setTimeout(() => control.abort(), 30000);
  try {
    await events(
      await request(
        "chat",
        {
          message,
          remember: true,
          adjust,
          thread_id: threadId,
          approval: proof,
          use_model: $("model").checked,
        },
        "POST",
        control.signal,
      ),
      (kind, data) => {
        if (kind === "format") {
          card = data.card;
        } else if (kind === "planner") {
          const provider = $("providerName").textContent;
          const badge = make(
            "small",
            data.used ? provider + " used" : "Local fallback · " + data.mode,
            box,
            "modelBadge" + (data.used ? "" : " fallback"),
          );
          box.querySelector(".stamp").append(badge);
          if (data.used)
            make(
              "small",
              data.model +
                " · " +
                (data.mode === "ask_genie"
                  ? "Menu and order questions"
                  : "Menu search") +
                (data.tokens != null ? " · " + data.tokens + " tokens" : ""),
              details,
            );
        } else if (kind === "tool") {
          count++;
          showActivity(details, data.name, data.args);
        } else if (kind === "delta" && !card) {
          typing.remove();
          words.append(data);
        } else if (kind === "answer") {
          received = true;
          if (!box.querySelector(".modelBadge"))
            make(
              "small",
              "Local planner",
              box.querySelector(".stamp"),
              "modelBadge local",
            );
          if (!count) details.remove();
          else {
            details.hidden = false;
            summary.textContent = data.conflict
              ? "How Genie checked the cart"
              : data.order
                ? "Order details"
                : data.cart
                  ? "How the total was checked"
                  : "How Genie searched";
          }
          words.textContent = data.message;
          if (data.thread_id) setThread(data.thread_id);
          paintMeal(data.meal);
          if (data.conflict) {
            if (
              previous?.dataset.blocked &&
              previous.previousElementSibling?.textContent === message &&
              previous.dataset.blocked === data.message
            ) {
              previous.previousElementSibling.remove();
              previous.remove();
            }
            box.dataset.blocked = data.message;
            renderConflict(words, box, data.conflict);
          }
          showAlternatives(box, data.alternatives);
          if (data.unsaved)
            toast("Reply ready, but this chat could not be saved.");
          if (data.budget_prompt) {
            approval = data.budget_prompt;
            budgetField(box);
          }
          if (data.journey) {
            routeSummary(box, data.journey);
            plot(box, data.journey);
          }
          if (data.highlight || data.choices) showChoices(box, data);
          if (data.preferences)
            button("Edit preferences", box, preferences, "prefLink link");
          if (data.cart && data.kind === "preview") {
            words.replaceChildren();
            const card = make("div", "", words, "receipt");
            const headline = make("div", "", card, "row");
            make("strong", "Review your order", headline);
            make("small", data.cart.eta_minutes + " min", headline);
            make("small", data.cart.restaurant_name, card);
            if (data.cart.journey) {
              routeSummary(card, data.cart.journey);
              plot(card, data.cart.journey);
            }
            for (const line of data.cart.items) {
              const row = make("div", "", card, "row selection");
              make("strong", line.quantity + " × " + line.name, row);
              make("span", "₹" + line.subtotal, row);
              make(
                "small",
                "Spice " +
                  line.spice_level +
                  "/5 · " +
                  (line.allergens.length
                    ? "Contains " + line.allergens.map(label).join(", ")
                    : "No listed allergens"),
                card,
              );
            }
            if (data.cart.items.length === 1)
              showWhy(card, data.cart_why?.[data.cart.items[0].id]);
            const total = make("div", "", card, "row total");
            make("strong", "Total", total);
            make("strong", "₹" + data.cart.total, total);
            make(
              "small",
              "Deliver to " + data.cart.address + ", " + data.cart.city,
              card,
            );
            if (data.cart.extra_confirmation_required)
              make("small", "Over ₹2,000 · Two approvals required", card);
          }
          if (
            data.suggestions?.length ||
            data.retry ||
            (data.kind === "refused" && !data.offer && !data.conflict)
          ) {
            const actions = make("div", "", box, "suggestions");
            if (data.edit_meal) button("Edit meal", actions, () => editMeal());
            for (const prompt of data.suggestions || [])
              button(prompt, actions, () => send(prompt));
            if (data.retry)
              button(data.retry.label, actions, () => send(data.retry.message));
            if (data.kind === "refused" && !data.offer)
              button("Edit request", actions, () => {
                $("query").value = message;
                resizeQuery();
                $("query").focus();
              });
          }
          if (data.offer || data.approval) box.append($("orderActions"));
          if (data.search_prompt) approval = data.search_prompt;
          if (data.choices) approval = data.offer;
          if (data.offer && !data.choices) {
            approval = data.offer;
            button(
              data.option_label || "Yes, review this option",
              $("orderActions"),
              () => send("Yes"),
              "primary",
            );
            button("No thanks", $("orderActions"), () => send("No"));
          }
          if (data.approval) {
            if (data.cart)
              lastPreview = data.cart.items
                .map((i) => i.id + "-" + i.quantity)
                .join();
            approval = data.approval;
            checkoutKind = data.kind;
            button(
              data.kind === "confirm_again"
                ? "Yes, confirm again"
                : "Yes, place order",
              $("orderActions"),
              () => send("Yes"),
              "primary",
            );
            button("No, keep editing", $("orderActions"), () => send("No"));
          }
          if (data.order) {
            if (data.kind === "placed" || !$("order-" + data.order.order_id)) {
              words.replaceChildren();
              orderPanel(data.order, words);
            } else {
              const panel = $("order-" + data.order.order_id);
              if (panel) paintOrder(panel, data.order);
            }
            follow(data.order);
          }
          if (count) box.append(details);
          if (spoken && window.speechSynthesis) {
            if (talking) $("talkState").textContent = "Genie is speaking…";
            const speech = new SpeechSynthesisUtterance(
              talking ? spokenTurn(data) : data.speech || data.message,
            );
            speech.lang = "en-IN";
            if (talking) {
              const run = voiceRun;
              const ticket = data.approval;
              speech.onend = () => {
                if (!talking || run !== voiceRun) return;
                heardApproval = ticket && ticket === approval ? ticket : null;
                // Allow trailing speaker audio to settle before opening the microphone.
                setTimeout(() => resumeTalk(run), 300);
              };
              speech.onerror = () => {
                if (run === voiceRun) stopTalk();
              };
            }
            speechSynthesis.speak(speech);
          }
        }
        if (kind === "answer" || kind === "delta") scroll();
      },
    );
    if (!received)
      throw new Error(
        "The reply was interrupted. Check your cart and orders before trying again.",
      );
    await renderCart();
  } catch (e) {
    if (received)
      toast("The cart could not refresh. Reopen the page to check it.");
    else {
      stopTalk();
      details.remove();
      words.textContent =
        e.status === 401
          ? "Session expired. Refresh to sign in again."
          : e.name === "AbortError"
            ? "That took too long. Check your cart and orders before trying again."
            : e.message;
      if (!$("query").value) {
        $("query").value = message;
        resizeQuery();
      }
    }
  } finally {
    clearTimeout(timeout);
    $("mic").disabled = false;
    busy = false;
    $("send").disabled = false;
    scroll();
    const feed = $("feed");
    if (
      box.querySelector(".alternatives,.choose") &&
      box.offsetHeight > feed.clientHeight - 12
    ) {
      feed.scrollTop +=
        box.getBoundingClientRect().top - feed.getBoundingClientRect().top - 8;
    }
  }
}
function modal(title, template) {
  stopTalk();
  voice.finish("keep");
  window.speechSynthesis?.cancel();
  $("title").textContent = title;
  $("content").replaceChildren();
  $("formError").textContent = "";
  if (template) $("content").append($(template).content.cloneNode(true));
  $("modal").showModal();
  return $("content").querySelector("form");
}
function preferences() {
  if (busy || !profile) return;
  const form = modal("Your preferences", "profileTemplate");
  for (const name of ["city", "address", "lat", "lng", "diet", "budget"])
    form.elements[name].value = profile[name] ?? "";
  for (const item of [
    "peanut",
    "tree_nut",
    "dairy",
    "egg",
    "gluten",
    "soy",
    "shellfish",
  ]) {
    const field = make("label", "", $("checks")),
      check = make("input", "", field);
    check.type = "checkbox";
    check.name = "allergens";
    check.value = item;
    check.checked = profile.allergens.includes(item);
    field.append(label(item));
  }
  $("speechLanguage").value = localStorage.getItem("twiggy-speech") || "en-IN";
  addGeo(form);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const fields = new FormData(form),
      data = Object.fromEntries(fields);
    data.allergens = fields.getAll("allergens");
    for (const key of ["budget", "lat", "lng"])
      data[key] = data[key] === "" ? null : Number(data[key]);
    try {
      profile = await api("profile", data, "PUT");
      localStorage.setItem("twiggy-speech", $("speechLanguage").value);
      clearApproval();
      renderProfile();
      await renderCart();
      $("modal").close();
      $("fresh").click();
      toast("Preferences saved. Cart cleared. Started a new chat.");
      if (inviteCode) await guestMenu();
    } catch (e) {
      $("formError").textContent = e.message;
    }
  };
}
async function start() {
  try {
    const account = await api("profile");
    ({ profile, email } = account);
    $("modelSwitch").hidden = !account.model_available;
    $("providerName").textContent =
      account.model_provider === "Groq" ? "Groq AI" : "AI search";
    $("providerDisclosure").textContent =
      "Shares your message and search context with " +
      (account.model_provider === "Groq" ? "Groq" : "the AI provider");
    $("model").checked = false;
    renderProfile();
    loadTaste();
    await renderCart();
    if (threadId && !inviteCode) {
      try {
        await restoreThread(threadId);
      } catch {
        setThread(null);
      }
    }
    for (const o of (await api("orders")).orders) follow(o);
    if (inviteCode) {
      $("guestBack").hidden = false;
      await guestMenu();
    } else if ((await api("group/status")).live) await watchGroup();
  } catch (e) {
    toast(e.message);
  }
}
$("account").onclick = () => {
  if (busy || !email) return;
  modal("Your account");
  make("p", email, $("content"));
  button("Food memory", $("content"), memoryDialog);
  button(
    "Sign out",
    $("content"),
    async () => {
      try {
        await api("logout", {});
        TwiggySession.changed();
      } catch (err) {
        $("formError").textContent = err.message;
      }
    },
    "primary",
  );
};
$("history").onclick = () => library("purchases");
$("chats").onclick = () => library("chats");
$("city").onclick = $("edit").onclick = preferences;
$("close").onclick = () => $("modal").close();
$("mobileCart").onclick = () => $("sidebar").classList.toggle("open");
$("closeCart").onclick = () => $("sidebar").classList.remove("open");
$("clear").onclick = () => send("Clear cart");
$("composer").onsubmit = (e) => {
  e.preventDefault();
  if (voice.active()) voice.finish("send");
  else send($("query").value, true);
};
const hour = Number(
  new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    hourCycle: "h23",
  }).format(new Date()),
);
const [meal, idea] =
  hour < 11
    ? ["Breakfast", "Mild breakfast"]
    : hour < 16
      ? ["Lunch", "Lunch under ₹350"]
      : hour < 19
        ? ["Tea time", "Evening snack"]
        : ["Dinner", "Dinner under ₹400"];
$("greeting").textContent =
  hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
$("timelyText").textContent = meal + " picks";
make("small", idea, $("timelyText"));
$("timely").dataset.say = idea;
document
  .querySelectorAll("[data-say]")
  .forEach((el) => (el.onclick = () => send(el.dataset.say)));
function resizeQuery() {
  const box = $("query");
  const feed = $("feed");
  const pinned = feed.scrollHeight - feed.clientHeight - feed.scrollTop < 24;
  box.style.height = "auto";
  const h = box.scrollHeight;
  box.style.height = Math.min(h, 150) + "px";
  box.style.overflowY = h > 150 ? "auto" : "hidden";
  if (pinned) scroll();
}
$("query").oninput = resizeQuery;
$("query").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
    e.preventDefault();
    $("composer").requestSubmit();
  }
};
let speakerChoice = false;
function audioMode(on) {
  spoken = !!(window.speechSynthesis && on);
  icon($("audio"), spoken ? "sound" : "mute");
  $("audio").classList.toggle("enabled", spoken);
  $("audio").setAttribute("aria-pressed", String(spoken));
  $("audio").title = spoken ? "Mute spoken replies" : "Read replies aloud";
  $("audio").setAttribute("aria-label", $("audio").title);
  if (!spoken) window.speechSynthesis?.cancel();
}
$("audio").onclick = () => {
  if (!window.speechSynthesis)
    return toast("This browser does not support spoken replies.");
  if (talking) {
    stopTalk();
    audioMode(false);
    speakerChoice = true;
    return;
  }
  speakerChoice = true;
  audioMode(!spoken);
  toast(spoken ? "Spoken replies on" : "Spoken replies off");
};
let talking = false,
  voiceRun = 0,
  oldAudio = false,
  heardApproval = null;
function spokenTurn(data) {
  if (data.kind === "preview") {
    const cart = data.cart;
    const lines = cart.items
      .map((d) => d.quantity + " " + d.name)
      .join(" and ");
    return (
      "Let’s review. " +
      lines +
      " from " +
      cart.restaurant_name +
      ", " +
      cart.total +
      " rupees in total. Delivery to " +
      cart.address +
      ", " +
      cart.city +
      ", in about " +
      cart.eta_minutes +
      " minutes. " +
      (cart.extra_confirmation_required
        ? "I’ll ask twice for this amount. "
        : "") +
      "Say “Yes, place my order” or tell me what to change."
    );
  }
  if (data.kind === "confirm_again")
    return "This order exceeds two thousand rupees. For the second approval, say “Yes, confirm again”.";
  if (data.kind === "placed")
    return "Your simulated order is placed. You can ask me to track it.";
  if (data.kind === "suggestion" && data.choices?.length > 1) {
    const [first, ...more] = data.choices,
      j = first.journey;
    const quantity = data.quantity || 1;
    const cost = (d) => d.price * quantity + " rupees";
    if (j)
      return (
        "I found " +
        data.choices.length +
        " options. First, " +
        first.name +
        " from " +
        j.name +
        ", rated " +
        j.rating +
        ". It’s " +
        j.distance_km +
        " kilometres away, about " +
        j.eta_minutes +
        " minutes, and costs " +
        cost(first) +
        ". " +
        more
          .map(
            (d, i) =>
              (i ? "Third, " : "Second, ") + d.name + " for " + cost(d) + ".",
          )
          .join(" ") +
        " Which would you like to review?"
      );
  }
  return (data.speech || data.message)
    .replace(/₹([0-9,]+)/g, "$1 rupees")
    .replace(/\bmin\b/g, "minutes");
}
function submitSpoken(message) {
  if (!talking) return send(message, true);
  const words = message
    .toLowerCase()
    .replace(/[,.!?।]/g, " ")
    .trim()
    .replace(/\s+/g, " ");
  const order = [
    "yes place my order",
    "yes place order",
    "हाँ ऑर्डर करो",
    "అవును ఆర్డర్ చేయి",
  ].includes(words);
  const again = [
    "yes confirm again",
    "हाँ फिर से पुष्टि करो",
    "అవును మళ్ళీ నిర్ధారించు",
  ].includes(words);
  if (order || again) {
    if (
      approval &&
      heardApproval === approval &&
      checkoutKind === (again ? "confirm_again" : "preview")
    ) {
      return send("Yes", true);
    }
    $("query").value = "";
    return send("Review cart", true);
  }
  const yes =
    /^(yes|yes please|confirm|haan|han|haan ji|ji haan|हाँ|అవును)$/.test(words);
  if (yes && checkoutKind && heardApproval === approval) {
    $("query").value = "";
    const repeat = new SpeechSynthesisUtterance(
      checkoutKind === "confirm_again"
        ? "Please say “Yes, confirm again” for the second approval."
        : "To approve this order, say “Yes, place my order”.",
    );
    const run = voiceRun;
    repeat.lang = "en-IN";
    repeat.onend = () => setTimeout(() => resumeTalk(run), 300);
    repeat.onerror = () => {
      if (run === voiceRun) stopTalk();
    };
    $("talkState").textContent = "Waiting for confirmation";
    return speechSynthesis.speak(repeat);
  }
  if (
    (yes && checkoutKind) ||
    /^(?:cancel|delete|remove|clear|empty|start over|start again|cart khali|cart clear)\b/.test(
      words,
    )
  ) {
    stopTalk();
    toast("Check this action on screen, then tap Send.");
    return;
  }
  // A general automatic utterance never carries a checkout credential.
  if (checkoutKind) clearApproval();
  return send(message, true);
}
function stopTalk() {
  if (!talking) return;
  talking = false;
  heardApproval = null;
  voiceRun++;
  $("talkBar").hidden = true;
  $("talk").setAttribute("aria-pressed", "false");
  window.speechSynthesis?.cancel();
  audioMode(oldAudio);
  if (voice.active()) voice.finish("edit");
}
function resumeTalk(run) {
  if (run !== voiceRun || !talking) return;
  if (
    document.hidden ||
    $("modal").open ||
    $("routeDialog").open ||
    $("query").value.trim()
  ) {
    stopTalk();
    return;
  }
  if (busy) {
    setTimeout(() => resumeTalk(run), 250);
    return;
  }
  $("talkState").textContent = "Hands-free";
  $("mic").click();
}
$("endTalk").onclick = stopTalk;
$("talk").onclick = () => {
  if (talking) {
    stopTalk();
    return;
  }
  if (busy || voice.active() || $("query").value.trim())
    return toast("Finish the current message first.");
  if (
    !window.speechSynthesis ||
    !(window.SpeechRecognition || window.webkitSpeechRecognition) ||
    !window.isSecureContext
  )
    return toast("Open in Chrome on localhost or HTTPS to use voice mode.");
  oldAudio = spoken;
  talking = true;
  audioMode(true);
  $("talkBar").hidden = false;
  $("talk").setAttribute("aria-pressed", "true");
  $("talkState").textContent = "Hands-free";
  voiceRun++;
  $("mic").click();
};
document.addEventListener("visibilitychange", () => {
  if (document.hidden) stopTalk();
});
$("tune").onclick = editMeal;
$("memory").onclick = memoryDialog;
$("personalRow").onclick = () => send("Suggest from my favourites");
const voice = setupVoice({
  submit: submitSpoken,
  isTalking: () => talking,
  onFinish: (action) => {
    if (action !== "send" || !$("query").value.trim()) stopTalk();
    else if (talking) $("talkState").textContent = "Checking your request…";
  },
  notify: toast,
  resize: resizeQuery,
  enableSpeech: () => {
    if (!speakerChoice) audioMode(true);
  },
});
$("fresh").onclick = () => {
  if (busy) return;
  stopTalk();
  voice.finish("cancel");
  window.speechSynthesis?.cancel();
  clearApproval();
  setThread(null);
  $("messages").replaceChildren();
  $("welcome").hidden = false;
  $("shortcuts").hidden = true;
  $("query").value = "";
  resizeQuery();
  $("feed").scrollTop = 0;
  if (Number($("count").textContent)) toast("New chat. Your cart is saved.");
};
$("browse").onclick = $("browseAgain").onclick = async () => {
  if (busy) return;
  modal("Menus in " + profile.city);
  const content = $("content");
  const search = make("input", "", content, "menuSearch");
  search.type = "search";
  search.placeholder = "Search dishes, cuisines or restaurants";
  search.setAttribute("aria-label", search.placeholder);
  if ($("model").checked) {
    const askRow = make("div", "", content, "askRow");
    make("small", "For preferences or a full question", askRow);
    const ask = button(
      "Ask Genie",
      askRow,
      () => {
        const message = search.value.trim();
        if (!message || busy || search.disabled) return;
        $("modal").close();
        send(message);
      },
      "link",
    );
    ask.disabled = true;
    search.addEventListener("input", () => {
      ask.disabled = !search.value.trim();
    });
    search.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        ask.click();
      }
    });
  }
  const sortBar = make("div", "", content, "menuSort");
  const orderBy = make("select", "", sortBar);
  orderBy.setAttribute("aria-label", "Sort menu results");
  for (const [id, title] of [
    ["rating", "Top rated"],
    ["distance_km", "Nearest"],
    ["eta_minutes", "Fastest"],
    ["price", "Lowest price"],
  ]) {
    const option = make("option", title, orderBy);
    option.value = id;
  }
  make(
    "small",
    profile.lat == null ? "From city centre" : "From your pin",
    sortBar,
  );
  const list = make("div", "Loading menus…", content, "menuList");

  try {
    const cart = await api("cart");
    const [result, vocab] = await Promise.all([
      api("restaurants?include_dishes=true"),
      api("search-vocabulary"),
    ]);
    const foods = new Set(vocab.foods);
    const venues = result.restaurants.filter(
      (r) => !cart.items.length || r.id === cart.items[0].restaurant_id,
    );
    const room = cart.budget == null ? Infinity : cart.budget - cart.total;
    if (cart.items.length) {
      const note = make("div", "", content, "group-filter");
      content.insertBefore(note, list);
      make(
        "span",
        cart.restaurant_name +
          (Number.isFinite(room) ? " · ₹" + room + " remaining" : "") +
          " · One restaurant per cart",
        note,
      );
      button("Clear the cart", note, () => {
        $("modal").close();
        send("Clear cart");
      });
    }
    const menus = venues.map((r) => ({
      place: r,
      dishes: r.matching_dishes.filter((d) => d.price <= room),
    }));
    function draw() {
      list.replaceChildren();
      const raw = search.value
        .toLowerCase()
        .trim()
        .replace(/\s+/g, " ")
        .replace(/\b[a-z]+\b/g, (word) =>
          Object.hasOwn(vocab.aliases, word) ? vocab.aliases[word] : word,
        )
        .replace(/\bras[ -]+malai\b/g, "rasmalai")
        .replace(/\bgol[ -]+gapp(?:a|e|as)\b/g, "pani puri")
        .replace(/[-,]+/g, " ")
        .replace(
          /బిర్యానీ|బిర్యాని|బిరియాని|బిరియానీ|बिरयानी|बिरियानी/g,
          "biryani",
        );
      const terms = raw.split(" ");
      const family = terms.includes("biryani");
      const q =
        family && profile.city === "Hyderabad"
          ? terms
              .filter(
                (t) => !["hyderabadi", "hyderabad", "hyd", "in"].includes(t),
              )
              .join(" ")
          : raw;
      const sorted = menus
        .map(({ place, dishes }) => {
          const restaurant = place.name.toLowerCase();
          const picks = dishes.filter((d) => {
            if (q === restaurant || q === place.id.toLowerCase()) return true;
            const name = d.name.toLowerCase().split(" (")[0];
            const words = name.split(" ");
            return q.split(" ").every((term) => {
              if (Object.hasOwn(vocab.categories, term))
                return vocab[vocab.categories[term]].includes(name);
              if (foods.has(term)) return words.includes(term);
              return (restaurant + " " + place.cuisine + " " + d.name)
                .toLowerCase().includes(term);
            });
          });
          const by = orderBy.value;
          if (by === "eta_minutes" || by === "price")
            picks.sort((a, b) => a[by] - b[by]);
          return {
            r: place,
            picks,
            rank:
              by === "rating"
                ? -place.rating
                : by === "distance_km"
                  ? place.distance_km
                  : picks[0]?.[by],
          };
        })
        .filter((row) => row.picks.length)
        .sort((a, b) => a.rank - b.rank);
      for (const { r, picks } of sorted) {
        const section = make("details", "", list);
        const heading = make("summary", r.name + " · " + r.cuisine, section);
        make(
          "small",
          r.rating +
            " ★  ·  " +
            r.distance_km +
            " km  ·  From " +
            Math.min(...picks.map((d) => d.eta_minutes)) +
            " min  ·  From ₹" +
            Math.min(...picks.map((d) => d.price)),
          heading,
        );
        section.open = !!q;
        for (const dish of picks) {
          const item = make("div", "", section, "line");
          const row = make("div", "", item, "row");
          make("strong", dish.name, row);
          const add = button("+ ₹" + dish.price, row, async () => {
            if (busy || add.disabled) return;
            list.querySelectorAll("button").forEach((b) => (b.disabled = true));
            search.disabled = true;
            try {
              await api("cart?dish_id=" + dish.id, {});
              clearApproval();
              $("modal").close();
              await send("Review cart");
            } catch (e) {
              $("formError").textContent = e.message;
              list
                .querySelectorAll("button")
                .forEach((b) => (b.disabled = false));
              search.disabled = false;
            }
          });
          make(
            "small",
            dish.veg_type +
              " · " +
              dish.eta_minutes +
              " min · ★ " +
              dish.rating +
              " dish · Spice " +
              dish.spice_level +
              "/5 · " +
              (dish.allergens.length
                ? "Contains " + dish.allergens.map(label).join(", ")
                : "No listed allergens"),
            item,
          );
          button(
            "View delivery map",
            item,
            async () => {
              try {
                const route = await api("dishes/" + dish.id + "/journey");
                if (item.isConnected && $("modal").open) openMap(route);
              } catch (e) {
                $("formError").textContent = e.message;
              }
            },
            "link menuMap",
          );
        }
      }
      if (!list.children.length)
        make(
          "p",
          room === 0
            ? "You’ve used the full budget. Remove an item or clear the cart to explore other dishes."
            : cart.items.length
              ? "No matches for this restaurant and your remaining budget. Clear your cart to switch restaurants."
              : $("model").checked
                ? "No exact menu matches. Try Ask Genie to search by preference."
                : "No matches. Check your spelling, city or budget.",
          list,
        );
    }
    search.oninput = draw;
    orderBy.onchange = draw;
    draw();
    search.focus();
  } catch (e) {
    list.textContent = e.message;
  }
};
const inviteCode = new URLSearchParams(location.hash.slice(1)).get("join");
let groupTimer;
async function watchGroup() {
  clearInterval(groupTimer);
  let state = await api("group/status");
  $("invite").textContent = "Manage group invitation";
  groupTimer = setInterval(async () => {
    if (busy || document.hidden) return;
    try {
      const next = await api("group/status");
      if (next.revision !== state.revision) {
        await renderCart();
        if (next.live && !busy && approval) {
          // The old ticket is already invalid server-side after any edit.
          const cart = await api("cart");
          if (
            cart.items.map((i) => i.id + "-" + i.quantity).join() !==
            lastPreview
          ) {
            clearApproval();
            bubble(
              "The group cart changed. Review the updated total to continue.",
            );
          }
        }
      }
      state = next;
      if (!state.live) {
        clearInterval(groupTimer);
        $("invite").textContent = "Invite friends to this cart";
      }
    } catch {
      clearInterval(groupTimer);
    }
  }, 2500);
}
let lastPreview = "";
$("invite").onclick = async () => {
  if (busy) return;
  modal("Order together");
  const panel = $("content");
  make(
    "p",
    "Share one restaurant with friends. Each guest can add one selection. Only you can place the order.",
    panel,
  );
  make(
    "p",
    "Anyone with this link can add a dish for 15 minutes. Your address and order history stay private.",
    panel,
  );
  const box = make("div", "", panel, "stack");
  const create = button(
    "Create invitation",
    box,
    async () => {
      try {
        const { code } = await api("group/invite", {});
        const link = location.origin + location.pathname + "#join=" + code;
        create.remove();
        const url = make("input", "", box);
        url.readOnly = true;
        url.value = link;
        url.setAttribute("aria-label", "Group invitation");
        button(
          "Copy link",
          box,
          async (e) => {
            url.select();
            try {
              await navigator.clipboard.writeText(link);
              e.currentTarget?.blur();
              e.target.textContent = "Link copied";
            } catch {
              $("formError").textContent =
                "Select the link and copy it manually.";
            }
          },
          "primary",
        );
        await watchGroup();
      } catch (err) {
        $("formError").textContent = err.message;
      }
    },
    "primary",
  );
  const status = await api("group/status");
  if (status.live) create.textContent = "Replace current invitation";
  button("Close invitation", box, async () => {
    await api("group/invite", null, "DELETE");
    clearInterval(groupTimer);
    $("invite").textContent = "Invite friends to this cart";
    $("modal").close();
    toast("Invitation closed.");
  });
};
async function guestMenu() {
  modal("Join a group order");
  const panel = $("content");
  try {
    const info = await api("group/menu", { code: inviteCode });
    make("p", info.restaurant + " · " + info.city, panel);
    make(
      "p",
      "You can add one selection. It goes to the host’s address. The host reviews and places the order.",
      panel,
    );
    const filters = make("div", "", panel, "group-filter");
    make(
      "span",
      [
        diets[profile.diet],
        ...profile.allergens.map((x) => "No " + label(x)),
      ].join(" · "),
      filters,
    );
    button("Edit my preferences", filters, preferences);
    if (!info.choices.length)
      make("p", "No dishes fit both sets of limits.", panel);
    for (const dish of info.choices) {
      const item = make("div", "", panel, "line");
      const line = make("div", "", item, "row");
      make("strong", dish.name, line);
      button("Add ₹" + dish.price, line, async (e) => {
        const btn = e.currentTarget;
        btn.disabled = true;
        try {
          const done = await api("group/add", {
            code: inviteCode,
            dish_id: dish.id,
          });
          panel.replaceChildren();
          make(
            "p",
            done.added +
              " added to the host’s cart for ₹" +
              done.subtotal +
              ". The host will confirm the final order.",
            panel,
          );
          button("Done", panel, () => $("modal").close());
        } catch (err) {
          btn.disabled = false;
          $("formError").textContent = err.message;
        }
      });
      make(
        "small",
        dish.veg_type +
          " · spice " +
          dish.spice_level +
          "/5 · " +
          (dish.allergens.length
            ? "Contains " + dish.allergens.map(label).join(", ")
            : "No listed allergens"),
        item,
      );
    }
  } catch (e) {
    $("formError").textContent = e.message;
  }
}
$("guestBack").onclick = guestMenu;
start();
