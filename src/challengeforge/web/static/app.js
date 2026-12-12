const CF = {
  currentUser: null,
  esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  },
  banner(message, isError = false) {
    const el = document.getElementById("banner");
    if (!el) return;
    el.hidden = !message;
    el.classList.toggle("error", Boolean(isError));
    el.textContent = message || "";
  },
  async api(path, options = {}) {
    const { form, headers: extraHeaders, ...rest } = options;
    const headers = { ...(extraHeaders || {}) };
    if (!form) {
      headers["Content-Type"] = headers["Content-Type"] || "application/json";
    }
    const response = await fetch(path, { ...rest, headers, credentials: "same-origin" });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const message = data.error?.message || `Request failed (${response.status})`;
      this.banner(message, true);
      throw new Error(message);
    }
    return data;
  },
};

async function signIn(userId) {
  const response = await fetch("/api/v1/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify({ user_id: userId, password: "dev" }),
  });
  if (!response.ok) {
    throw new Error("Sign-in failed");
  }
  localStorage.setItem("cf_user_id", userId);
}

async function boot() {
  const users = await fetch("/api/v1/dev/users").then((r) => r.json());
  const select = document.getElementById("user-switcher");
  const stored = localStorage.getItem("cf_user_id") || users[0]?.id;
  select.innerHTML = users
    .map(
      (u) =>
        `<option value="${u.id}" ${u.id === stored ? "selected" : ""}>${CF.esc(u.display_name)} (${u.role})</option>`
    )
    .join("");
  select.addEventListener("change", () => {
    signIn(select.value)
      .then(() => location.reload())
      .catch((error) => CF.banner(error.message, true));
  });
  try {
    CF.currentUser = await CF.api("/api/v1/me");
  } catch {
    if (stored) {
      try {
        await signIn(stored);
        CF.currentUser = await CF.api("/api/v1/me");
      } catch {
        CF.currentUser = null;
      }
    } else {
      CF.currentUser = null;
    }
  }
  document.dispatchEvent(new Event("cf:ready"));
}

boot();
