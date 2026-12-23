"use strict";
const $ = (id) => document.getElementById(id);
const invited = new URLSearchParams(location.hash.slice(1)).has("join");
let signup = false;
function display() {
  $("welcome").textContent = signup
    ? "Create account"
    : invited
      ? "Join a group order"
      : "Welcome back";
  document.title = $("welcome").textContent + " · Twiggy Genie";
  $("intro").textContent = signup
    ? "Set up your account, then tell us what you like."
    : invited
      ? "Log in to open your invitation."
      : "Log in to your Twiggy Genie account.";
  $("password").autocomplete = signup ? "new-password" : "current-password";
  $("password").placeholder = signup
    ? "At least 8 characters"
    : "Your password";
  $("again").hidden = $("confirm").disabled = !signup;
  $("confirm").required = signup;
  $("action").textContent = signup ? "Create account" : "Log in";
  $("prompt").textContent = signup
    ? "Already have an account?"
    : "New to Twiggy?";
  $("mode").textContent = signup ? "Log in" : "Create account";
  $("error").textContent = "";
}
function reveal(visible) {
  $("password").type = $("confirm").type = visible ? "text" : "password";
  $("reveal").setAttribute(
    "aria-label",
    visible ? "Hide password" : "Show password",
  );
  $("reveal").setAttribute("aria-pressed", String(visible));
}
$("reveal").onclick = () => reveal($("password").type === "password");
$("mode").onclick = () => {
  signup = !signup;
  $("password").value = $("confirm").value = "";
  reveal(false);
  display();
  $("email").focus();
};
$("credentials").onsubmit = async (e) => {
  e.preventDefault();
  if (signup && $("confirm").value !== $("password").value) {
    $("error").textContent = "Passwords don’t match. Try again.";
    $("confirm").focus();
    return;
  }
  if (!$("password").value.trim()) {
    $("error").textContent =
      "Enter a password with at least one visible character.";
    return;
  }
  $("submit").disabled = $("mode").disabled = true;
  $("action").textContent = signup ? "Creating account…" : "Logging in…";
  $("error").textContent = "";
  try {
    await TwiggySession.submit(signup ? "signup" : "login", {
      email: $("email").value.trim(),
      password: $("password").value,
    });
    TwiggySession.changed();
  } catch (err) {
    display();
    $("error").textContent = err.message;
    $("submit").disabled = $("mode").disabled = false;
  }
};
display();
