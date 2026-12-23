"use strict";
const TwiggySession = (() => {
  const tag = document.querySelector('meta[name="twiggy-session"]').content;
  sessionStorage.removeItem("twiggy");
  let leaving = false;
  function refresh() {
    if (leaving) return;
    leaving = true;
    sessionStorage.removeItem("twiggy-thread");
    document.body.hidden = true;
    location.reload();
  }
  const updates =
    typeof BroadcastChannel === "function"
      ? new BroadcastChannel("twiggy-auth")
      : null;
  if (updates) updates.onmessage = refresh;
  function changed() {
    updates?.postMessage("changed");
    refresh();
  }
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) refresh();
  });
  async function submit(path, body, method = "POST") {
    const result = await fetch("/api/" + path, {
      method,
      headers: { "Content-Type": "application/json", "X-Twiggy-Web": tag },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (result.status === 401) {
      refresh();
      throw Error("Your session expired. Sign in again.");
    }
    const data = await result.json().catch(() => ({}));
    if (!result.ok)
      throw Error(
        typeof data.detail === "string" ? data.detail : "Please try again.",
      );
    return data;
  }
  return { tag, changed, refresh, submit };
})();
