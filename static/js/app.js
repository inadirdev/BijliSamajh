document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.getElementById("primaryNav");
  const toggle = document.getElementById("sidebarToggle");
  const closeButton = document.getElementById("sidebarClose");
  const backdrop = document.getElementById("navBackdrop");
  if (!sidebar || !toggle || !backdrop) return;

  const mobile = () => window.matchMedia("(max-width: 991.98px)").matches;
  const setOpen = (open, restoreFocus = false) => {
    const isOpen = Boolean(open && mobile());
    sidebar.classList.toggle("is-open", isOpen);
    sidebar.setAttribute("aria-hidden", String(!isOpen && mobile()));
    toggle.setAttribute("aria-expanded", String(isOpen));
    toggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
    backdrop.hidden = !isOpen;
    document.body.classList.toggle("nav-open", isOpen);
    if (isOpen && closeButton) closeButton.focus();
    if (!isOpen && restoreFocus) toggle.focus();
  };

  toggle.addEventListener("click", () => {
    setOpen(toggle.getAttribute("aria-expanded") !== "true");
  });
  if (closeButton) closeButton.addEventListener("click", () => setOpen(false, true));
  backdrop.addEventListener("click", () => setOpen(false, true));
  sidebar.querySelectorAll(".sidebar-nav a").forEach((link) => {
    link.addEventListener("click", () => setOpen(false));
  });
  setOpen(false);
  document.addEventListener("keydown", (event) => {
    if (!mobile() || toggle.getAttribute("aria-expanded") !== "true") return;
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false, true);
      return;
    }
    if (event.key === "Tab") {
      const focusable = Array.from(sidebar.querySelectorAll("a[href], button:not([disabled])"));
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });
  window.addEventListener("resize", () => {
    if (!mobile()) setOpen(false);
    else sidebar.setAttribute("aria-hidden", String(toggle.getAttribute("aria-expanded") !== "true"));
  });
});
