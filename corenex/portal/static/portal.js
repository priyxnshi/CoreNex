import { workspace } from "./workspace.js";

const root = document.documentElement;
root.dataset.enhanced = "true";
const get = (key, fallback) => {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
};
const save = (key, value) => {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* The current page still reflects the setting. */
  }
};
const announce = (message) => {
  document.querySelector("#global-status").textContent = message;
};
const hi = root.lang === "hi";
let scale = Math.max(-1, Math.min(5, Number(get("corenex-text-size", 0)) || 0));
root.dataset.scale = scale;
for (const button of document.querySelectorAll("[data-text-size]")) {
  button.addEventListener("click", () => {
    const step = Number(button.dataset.textSize);
    scale = step === 0 ? 0 : Math.max(-1, Math.min(5, scale + step));
    root.dataset.scale = scale;
    save("corenex-text-size", scale);
    announce(hi ? "पाठ का आकार बदल गया।" : "Text size updated.");
  });
}
const contrast = document.querySelector("#contrast");
function contrastMode(on) {
  root.dataset.contrast = on ? "high" : "normal";
  contrast?.setAttribute("aria-pressed", String(on));
}
contrastMode(get("corenex-contrast", "normal") === "high");
contrast?.addEventListener("click", () => {
  contrastMode(root.dataset.contrast !== "high");
  save("corenex-contrast", root.dataset.contrast);
  announce(hi ? "कंट्रास्ट सेटिंग बदली गई।" : "Contrast setting updated.");
});

const toggle = document.querySelector("#menu-toggle");
const menu = document.querySelector("#primary-nav");
function setMenu(open) {
  menu.classList.toggle("open", open);
  toggle.setAttribute("aria-expanded", String(open));
}
toggle?.addEventListener("click", () =>
  setMenu(toggle.getAttribute("aria-expanded") !== "true"),
);
menu?.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.classList.contains("open")) {
    setMenu(false);
    toggle.focus();
  }
});
document
  .querySelector(".skip-link")
  ?.addEventListener("click", () =>
    document.querySelector("#main-content").focus(),
  );

const login = document.querySelector("#login-form");
login?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  const status = document.querySelector("#login-status");
  const payload = Object.fromEntries(new FormData(login));
  button.disabled = true;
  status.classList.remove("error");
  status.textContent = "Signing in…";
  try {
    const response = await fetch("/portal-api/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok)
      throw new Error(
        {
          401: "The username or password was not accepted.",
          429: "Too many sign-in attempts. Try again later.",
          503: "The sign-in service is unavailable.",
        }[response.status] || "Sign-in could not be completed.",
      );
    const result = await response.json();
    if (
      !/^\/workspace\/(student|institution|policymaker|administrator)$/.test(
        result.workspace,
      )
    )
      throw new Error("Workspace unavailable.");
    location.assign(result.workspace);
  } catch (error) {
    status.classList.add("error");
    status.textContent =
      error instanceof TypeError
        ? "Could not reach the sign-in service."
        : error.message;
    login.elements.password.value = "";
    login.elements.password.focus();
  } finally {
    button.disabled = false;
  }
});

document
  .querySelector("#sign-out")
  ?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      const result = await fetch("/portal-api/session", { method: "DELETE" });
      if (!result.ok) throw new Error("Sign-out request failed.");
      location.assign("/sign-in");
    } catch {
      announce("Sign-out failed. Please try again.");
      button.disabled = false;
    }
  });

const current = document.querySelector("#workspace");
if (current) workspace(current.dataset.role);
