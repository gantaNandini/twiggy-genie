// The selected thread is tab-local. The transcript belongs to the authenticated user.
let threadId = sessionStorage.getItem("twiggy-thread");
function setThread(key) {
  threadId = key;
  if (!key) paintMeal(null);
  if (key) sessionStorage.setItem("twiggy-thread", key);
  else sessionStorage.removeItem("twiggy-thread");
}
function dateText(epoch) {
  return (
    new Date(epoch * 1000).toLocaleString("en-IN", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZone: "Asia/Kolkata",
    }) + " IST"
  );
}
function renderSaved(turn) {
  const mine = bubble(turn.prompt, true);
  mine.title = dateText(turn.sent);
  const a = turn.answer,
    box = bubble("");
  make("div", a.message, box, "answer");
  if (a.choices || a.highlight) showChoices(box, a, true);
  if (a.journey) routeSummary(box, a.journey);
  if (a.order_id)
    button(
      "View order " + a.order_id,
      box,
      () => showOrder(a.order_id),
      "link savedOrder",
    );
  make("small", dateText(turn.sent), box, "savedTime");
}
async function restoreThread(id) {
  const data = await api("chats/" + id);
  clearApproval();
  setThread(id);
  $("messages").replaceChildren();
  for (const turn of data.turns) renderSaved(turn);
  paintMeal(data.turns.at(-1)?.answer.meal);
  make(
    "small",
    "Saved conversation · Review the current cart before ordering",
    $("messages"),
    "past",
  );
  scroll();
}
async function showOrder(id) {
  try {
    const o = await api("orders/" + id);
    modal("Order details");
    const section = make("div", "", $("content"), "tracking");
    section.dataset.archive = id;
    paintOrder(section, o);
    make("small", dateText(o.created_at), $("content"));
    for (const line of o.cart.items)
      make(
        "p",
        line.quantity + " × " + line.name + " · ₹" + line.subtotal,
        $("content"),
      );
    follow(o);
  } catch (err) {
    toast(err.message);
  }
}
function library(tab) {
  if (busy) return;
  modal("Your history");
  const root = $("content"),
    nav = make("div", "", root, "tabs");
  for (const [id, name] of [
    ["chats", "Chats"],
    ["purchases", "Orders"],
  ]) {
    const b = button(
      name,
      nav,
      () => library(id),
      tab === id ? "selected" : "",
    );
    b.setAttribute("aria-pressed", String(tab === id));
  }
  if (!email)
    make(
      "small",
      "Guest history stays with this session. Sign in before starting a chat to keep it across devices.",
      root,
      "guestNote",
    );
  const list = make("div", "", root, "archive");
  const more = button("Load more", root, () => load(), "link loadMore");
  const actions = make("div", "", root, "archiveActions");
  if (tab === "chats")
    button(
      "New chat",
      actions,
      () => {
        $("modal").close();
        $("fresh").click();
      },
      "primary",
    );
  let offset = 0;
  async function load() {
    more.hidden = true;
    try {
      const data = await api(tab + "?offset=" + offset);
      if (!root.contains(list)) return;
      const rows = data.items || data.orders;
      if (!rows.length && !offset)
        make(
          "p",
          tab === "chats"
            ? "Your first conversation will appear here."
            : "Your first order will appear here.",
          list,
        );
      for (const row of rows) {
        const card = make("div", "", list, "line archiveCard");
        if (tab === "chats") {
          const open = button(
            "",
            card,
            async () => {
              try {
                await restoreThread(row.id);
                $("modal").close();
                $("sidebar").classList.remove("open");
                $("query").focus();
              } catch (err) {
                $("formError").textContent = err.message;
              }
            },
            "threadOpen",
          );
          make("strong", row.title, open);
          make(
            "small",
            dateText(row.updated) +
              " · " +
              row.count +
              (row.count === 1 ? " exchange" : " exchanges") +
              (row.id === threadId ? " · Current" : ""),
            open,
          );
          const drop = button(
            "",
            card,
            async () => {
              if (
                !confirm(
                  "Permanently delete this conversation? Your orders and cart will stay.",
                )
              )
                return;
              try {
                await api("chats/" + row.id, null, "DELETE");
                if (row.id === threadId) $("fresh").click();
                library("chats");
              } catch (e) {
                $("formError").textContent = e.message;
              }
            },
            "trash",
          );
          icon(drop, "trash");
          drop.setAttribute("aria-label", "Delete conversation");
        } else {
          make("small", dateText(row.created_at) + " · " + row.order_id, card);
          make(
            "strong",
            row.cart.restaurant_name + " · ₹" + row.cart.total,
            card,
          );
          make(
            "small",
            row.cart.items.map((x) => x.quantity + " × " + x.name).join(", "),
            card,
          );
          const bar = make("div", "", card, "archiveBar");
          make(
            "span",
            titles[stages.indexOf(row.status)] || "Cancelled",
            bar,
            "orderBadge",
          );
          if (["PLACED", "ACCEPTED"].includes(row.status))
            button(
              "Cancel order",
              bar,
              () => {
                $("modal").close();
                send("Cancel order " + row.order_id);
              },
              "link",
            );
          button("Details", bar, () => showOrder(row.order_id), "link");
        }
      }
      if (
        tab === "purchases" &&
        !offset &&
        rows.some((o) => o.status !== "CANCELLED")
      )
        button(
          "Repeat my last meal",
          actions,
          () => {
            $("modal").close();
            send("My usual");
          },
          "link",
        );
      offset += rows.length;
      more.hidden = !data.more;
    } catch (err) {
      $("formError").textContent = err.message;
    }
  }
  load();
}
function budgetField(box) {
  const form = make("form", "", box, "budgetField");
  const field = make("input", "", form);
  field.type = "number";
  field.min = 1;
  field.max = 100000;
  field.required = true;
  field.placeholder = "Amount in ₹";
  field.setAttribute("aria-label", "New cart budget in rupees");
  const b = button("Set budget", form, null, "primary");
  b.type = "submit";
  form.onsubmit = (e) => {
    e.preventDefault();
    if (!busy) send("Set cart budget to " + Number(field.value));
  };
}
