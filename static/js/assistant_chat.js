document.addEventListener("DOMContentLoaded", () => {
  const widget = document.getElementById("assistantWidget");
  const launcher = document.getElementById("assistantLauncher");
  const panel = document.getElementById("assistantPanel");
  const closeButton = document.getElementById("assistantClose");
  const newChatButton = document.getElementById("assistantNewChat");
  const messages = document.getElementById("assistantMessages");
  const suggestions = document.getElementById("assistantSuggestions");
  const form = document.getElementById("assistantCompose");
  const input = document.getElementById("assistantInput");
  const sendButton = document.getElementById("assistantSend");
  const availability = document.getElementById("assistantAvailability");
  if (!widget || !launcher || !panel || !messages || !form || !input || !sendButton) return;

  const storageKey = "bijlisamajh-chat-history";
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.content : "";
  let history = [];
  let pending = false;

  const timestampLabel = (iso) => {
    const value = new Date(iso);
    return Number.isNaN(value.getTime()) ? "Just now" : value.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };

  const persist = () => {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(history));
    } catch (_error) {
      availability.textContent = "Local chat storage unavailable; history may not persist between pages.";
    }
  };

  const addMessage = (role, text, timestamp = new Date().toISOString(), isError = false, save = true) => {
    const article = document.createElement("article");
    article.className = `chat-message chat-message-${role}${isError ? " chat-message-error" : ""}`;
    if (isError) article.setAttribute("role", "alert");
    const content = document.createElement("p");
    content.textContent = text;
    const time = document.createElement("time");
    time.dateTime = timestamp;
    time.textContent = timestampLabel(timestamp);
    article.append(content, time);
    messages.append(article);
    messages.scrollTop = messages.scrollHeight;
    if (save && !isError) {
      history.push({ role, text, timestamp });
      history = history.slice(-40);
      persist();
    }
    return article;
  };

  const showWelcome = () => addMessage(
    "assistant",
    "Hi, I'm Bijli Dost AI. I can explain bill terms and the review screen, and help interpret your verified usage, comparisons, meter readings, and alerts. I use local records only; I cannot access utility systems or verify official overbilling.",
    new Date().toISOString(),
    false,
    false,
  );

  const renderHistory = () => {
    messages.replaceChildren();
    showWelcome();
    for (const item of history) addMessage(item.role, item.text, item.timestamp, false, false);
  };

  try {
    const stored = JSON.parse(sessionStorage.getItem(storageKey) || "[]");
    if (Array.isArray(stored)) {
      history = stored.filter((item) =>
        item && ["user", "assistant"].includes(item.role) &&
        typeof item.text === "string" && item.text.length <= 4000 &&
        typeof item.timestamp === "string"
      ).slice(-40);
    }
  } catch (_error) {
    availability.textContent = "Previous chat history could not be read; starting a new local chat.";
  }
  renderHistory();

  const setOpen = (open) => {
    const mobileOpen = Boolean(open && window.matchMedia("(max-width: 575.98px)").matches);
    panel.hidden = !open;
    panel.setAttribute("aria-modal", String(mobileOpen));
    launcher.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("assistant-mobile-open", mobileOpen);
    if (open) input.focus();
    else launcher.focus();
  };
  launcher.addEventListener("click", () => setOpen(panel.hidden));
  closeButton.addEventListener("click", () => setOpen(false));
  newChatButton.addEventListener("click", () => {
    history = [];
    persist();
    renderHistory();
    input.focus();
  });
  window.addEventListener("resize", () => {
    document.body.classList.toggle(
      "assistant-mobile-open",
      Boolean(!panel.hidden && window.matchMedia("(max-width: 575.98px)").matches),
    );
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) setOpen(false);
  });

  const showTyping = () => {
    const typing = document.createElement("div");
    typing.className = "assistant-typing";
    typing.setAttribute("role", "status");
    typing.textContent = "Assistant is thinking…";
    messages.append(typing);
    messages.scrollTop = messages.scrollHeight;
    return typing;
  };

  const send = async (rawText) => {
    const question = rawText.trim();
    if (!question || pending) return;
    pending = true;
    sendButton.disabled = true;
    addMessage("user", question);
    input.value = "";
    const typing = showTyping();
    try {
      const response = await fetch(widget.dataset.chatUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ question }),
      });
      const result = await response.json();
      typing.remove();
      if (!response.ok) {
        addMessage("assistant", result.error || "The assistant could not answer. Please try again.", new Date().toISOString(), true, false);
        return;
      }
      if (typeof result.answer !== "string") {
        addMessage("assistant", "The assistant returned an invalid response. Please try again.", new Date().toISOString(), true, false);
        return;
      }
      if (result.status && availability) availability.textContent = result.status.label;
      addMessage("assistant", result.answer, result.timestamp || new Date().toISOString());
    } catch (_error) {
      typing.remove();
      addMessage("assistant", "The local assistant is temporarily unavailable. Check your connection to this app and try again.", new Date().toISOString(), true, false);
    } finally {
      pending = false;
      sendButton.disabled = false;
      input.focus();
    }
  };

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    send(input.value);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  if (suggestions) {
    suggestions.querySelectorAll("[data-question]").forEach((button) => {
      button.addEventListener("click", () => send(button.dataset.question || ""));
    });
  }
});
