// Talk sends a finalized turn after a configurable pause. Dictation always keeps a draft.
function setupVoice({
  submit,
  notify,
  enableSpeech,
  resize,
  isTalking,
  onFinish,
}) {
  const byId = (id) => document.getElementById(id);
  const query = byId("query"),
    mic = byId("mic"),
    status = byId("voiceStatus");
  const Recognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;
  const hint = byId("hint"),
    usualHint = hint.innerHTML;
  let session = null;
  const delay = byId("pauseLength");
  const savedDelay = localStorage.getItem("twiggy-pause");
  if (["1500", "2500", "4500"].includes(savedDelay)) delay.value = savedDelay;
  function cancelTurn(s) {
    clearTimeout(s.turn);
    s.turn = null;
  }
  function schedule(s) {
    cancelTurn(s);
    status.textContent = "Heard you · keep talking to add more";
    s.turn = setTimeout(() => {
      if (s !== session || s.finishing || !isTalking() || document.hidden)
        return;
      // Recognition can restart on a short pause. Only send if no newer
      // speech, including interim text, has superseded the final result.
      if (query.value.trim() && query.value === s.finalText) reset(s, "send");
    }, Number(delay.value));
  }
  delay.onchange = () => {
    localStorage.setItem("twiggy-pause", delay.value);
    if (session?.turn) schedule(session);
  };
  const errors = {
    "not-allowed":
      "Microphone blocked. Allow microphone access in the site settings, then try again.",
    "service-not-allowed":
      "Speech recognition is blocked by your browser. Try Chrome or use Windows + H.",
    "audio-capture": "No microphone detected. Check your Windows input device.",
    network:
      "Speech recognition needs a connection. Try again or use Windows + H.",
    "language-not-supported":
      "This microphone language is unavailable. Change it in Preferences or try Windows + H.",
  };
  function reset(s, action) {
    if (session !== s) return;
    session = null;
    cancelTurn(s);
    clearTimeout(s.idle);
    clearTimeout(s.retry);
    clearTimeout(s.flush);
    try {
      s.engine?.abort();
    } catch {}
    mic.title = "Start voice input";
    mic.setAttribute("aria-label", mic.title);
    mic.setAttribute("aria-pressed", "false");
    icon(mic, "mic");
    byId("voiceBar").hidden = true;
    byId("composer").classList.remove("recording");
    hint.innerHTML = usualHint;
    query.readOnly = false;
    if (action === "cancel") query.value = s.initial;
    resize();
    onFinish(action);
    if (action === "send" && query.value.trim()) submit(query.value.trim());
    else if (action === "send")
      notify("No words captured. Try the mic again or type a message.");
    else if (action === "edit") query.focus();
  }
  function finish(action = "edit") {
    const s = session;
    if (!s) return;
    if (action === "cancel" || action === "keep") return reset(s, action);
    if (s.finishing) return;
    cancelTurn(s);
    s.finishing = action;
    status.textContent = "Finishing…";
    if (!s.engine) return reset(s, action);
    // Wait briefly for the final transcript before sending.
    s.flush = setTimeout(() => reset(s, action), 1500);
    try {
      s.engine.stop();
    } catch {
      reset(s, action);
    }
  }
  function renew(s) {
    clearTimeout(s.idle);
    s.idle = setTimeout(() => {
      if (session !== s) return;
      finish("edit");
      notify("Paused after 45 seconds of silence. Your draft is saved.");
    }, 45000);
  }
  function listen(s) {
    if (session !== s || s.finishing) return;
    const base = query.value.trim();
    let engine;
    try {
      engine = new Recognition();
      s.engine = engine;
      engine.lang = localStorage.getItem("twiggy-speech") || "en-IN";
      engine.continuous = true;
      engine.interimResults = true;
      engine.maxAlternatives = 1;
      const valid = () => session === s && s.engine === engine;
      engine.onstart = () => {
        if (valid() && !s.finishing && !s.turn)
          status.textContent = isTalking()
            ? "Listening · pause for a reply"
            : "Listening · pause anytime";
      };
      engine.onspeechstart = () => {
        if (!valid() || s.finishing) return;
        cancelTurn(s);
        renew(s);
        status.textContent = "Listening…";
      };
      engine.onresult = (e) => {
        if (!valid()) return;
        cancelTurn(s);
        status.textContent = "Listening…";
        // Each event contains the entire current cycle, including corrections.
        const words = Array.from(e.results, (r) => r[0].transcript.trim())
          .filter(Boolean)
          .join(" ");
        if (!words) return;
        let value = [base, words].filter(Boolean).join(" ");
        const final = Array.from(e.results).every((r) => r.isFinal);
        const command = isTalking() && final && /\bsend it[.!?]*$/i.test(value);
        if (command) value = value.replace(/\bsend it[.!?]*$/i, "").trim();
        query.value = value;
        resize();
        query.scrollTop = query.scrollHeight;
        if (
          isTalking() &&
          final &&
          !s.finishing &&
          value &&
          value.length <= 1200
        ) {
          if (
            /^(?:end voice|stop listening|exit voice|stop talking|बंद करो|ఆపు)[.!?।]*$/i.test(
              value,
            )
          ) {
            reset(s, "cancel");
            return;
          }
          s.finalText = value;
          if (command) return reset(s, "send");
          schedule(s);
        }
        s.empty = 0;
        renew(s);
        if (value.length > 1200) {
          reset(s, "edit");
          notify(
            "Please shorten the message to 1200 characters before sending.",
          );
        }
      };
      engine.onerror = (e) => {
        if (
          !valid() ||
          e.error === "no-speech" ||
          (e.error === "aborted" && s.finishing)
        )
          return;
        reset(s, "edit");
        notify(
          errors[e.error] ||
            "Dictation ended. Check your draft or try Windows + H.",
        );
      };
      engine.onend = () => {
        if (!valid()) return;
        s.engine = null;
        if (s.finishing) return reset(s, s.finishing);
        if (query.value.trim() === base) s.empty++;
        // Chrome can stop on a pause even in continuous mode. Preserve text.
        if (!s.turn) status.textContent = "Listening · continue speaking";
        s.retry = setTimeout(
          () => listen(s),
          Math.min(1500, 150 + 250 * s.empty),
        );
      };
      engine.start();
    } catch {
      reset(s, "edit");
      notify(
        "Couldn’t start the microphone. Check permissions or try Windows + H.",
      );
    }
  }
  mic.onclick = () => {
    if (session) return finish();
    if (byId("send").disabled) return;
    if (!Recognition || !window.isSecureContext) {
      query.focus();
      notify(
        "Use Chrome on localhost or HTTPS, or press Windows + H to dictate.",
      );
      return;
    }
    window.speechSynthesis?.cancel();
    enableSpeech();
    session = { initial: query.value, empty: 0 };
    query.readOnly = true;
    byId("voiceBar").hidden = false;
    byId("composer").classList.add("recording");
    status.textContent = "Starting microphone…";
    mic.title = "Stop and edit";
    mic.setAttribute("aria-label", mic.title);
    mic.setAttribute("aria-pressed", "true");
    icon(mic, "stop");
    hint.textContent = isTalking()
      ? "Say “stop listening” to end. Orders need explicit confirmation."
      : "Stop to edit, or send when you’re ready. Silence won’t send.";
    renew(session);
    listen(session);
  };
  byId("discard").onclick = () => finish("cancel");
  document.addEventListener("keydown", (e) => {
    if (session && e.key === "Escape") finish("edit");
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) finish("keep");
  });
  window.addEventListener("pagehide", () => finish("keep"));
  return { active: () => !!session, finish };
}
