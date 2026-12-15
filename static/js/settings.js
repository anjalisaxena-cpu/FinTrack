const darkModeButton = document.getElementById("darkModeButton");
const lightModeButton = document.getElementById("lightModeButton");
const settingsStorageKey = "fintrack-settings-v1";

function applyTheme(theme) {
    document.body.classList.toggle("light-mode", theme === "light");
}

function readStoredSettings() {
    try {
        return JSON.parse(localStorage.getItem(settingsStorageKey) || "{}");
    } catch {
        return {};
    }
}

function controlKey(control) {
    return control.dataset.preference
        ? `preference:${control.dataset.preference}`
        : `control:${control.id}`;
}

let savedSettings = readStoredSettings();
const preferenceControls = document.querySelectorAll(
    ".settings-panel input[id], .settings-panel input[data-preference], .settings-panel select[id]"
);

preferenceControls.forEach((control) => {
    const key = controlKey(control);
    if (Object.prototype.hasOwnProperty.call(savedSettings, key)) {
        if (control.type === "checkbox") {
            control.checked = Boolean(savedSettings[key]);
        } else {
            control.value = savedSettings[key];
        }
    }
    control.addEventListener("change", () => {
        savedSettings[key] = control.type === "checkbox" ? control.checked : control.value;
        localStorage.setItem(settingsStorageKey, JSON.stringify(savedSettings));
    });
});

function persistPanel(panel) {
    panel.querySelectorAll("input[id], input[data-preference], select[id]").forEach((control) => {
        savedSettings[controlKey(control)] = control.type === "checkbox" ? control.checked : control.value;
    });
    localStorage.setItem(settingsStorageKey, JSON.stringify(savedSettings));
}

document.querySelectorAll("[data-save]").forEach((button) => {
    button.addEventListener("click", () => {
        const panel = button.closest(".settings-panel");
        if (panel) persistPanel(panel);
    });
});

const compactToggle = document.getElementById("compactToggle");
if (compactToggle) {
    compactToggle.checked = localStorage.getItem("fintrack-compact") === "true";
    document.body.classList.toggle("compact-view", compactToggle.checked);
    compactToggle.addEventListener("change", () => {
        localStorage.setItem("fintrack-compact", String(compactToggle.checked));
        document.body.classList.toggle("compact-view", compactToggle.checked);
        window.showSettingsToast?.("Dashboard view updated.");
    });
}

const animationToggle = document.getElementById("animationToggle");
if (animationToggle) {
    animationToggle.checked = localStorage.getItem("fintrack-animations") !== "off";
    document.body.classList.toggle("reduced-motion", !animationToggle.checked);
    animationToggle.addEventListener("change", () => {
        localStorage.setItem("fintrack-animations", animationToggle.checked ? "on" : "off");
        document.body.classList.toggle("reduced-motion", !animationToggle.checked);
        window.showSettingsToast?.("Animation preference updated.");
    });
}

const topThemeToggle = document.getElementById("topThemeToggle");
function syncThemeButtons() {
    const light = localStorage.getItem("fintrack-theme") === "light";
    darkModeButton?.classList.toggle("selected", !light);
    lightModeButton?.classList.toggle("selected", light);
    if (topThemeToggle) topThemeToggle.textContent = light ? "☀" : "☾";
}

applyTheme(localStorage.getItem("fintrack-theme") || "dark");
syncThemeButtons();
darkModeButton?.addEventListener("click", () => {
    localStorage.setItem("fintrack-theme", "dark");
    applyTheme("dark");
    syncThemeButtons();
});
lightModeButton?.addEventListener("click", () => {
    localStorage.setItem("fintrack-theme", "light");
    applyTheme("light");
    syncThemeButtons();
});
topThemeToggle?.addEventListener("click", () => {
    const nextTheme = document.body.classList.contains("light-mode") ? "dark" : "light";
    localStorage.setItem("fintrack-theme", nextTheme);
    applyTheme(nextTheme);
    syncThemeButtons();
});
window.applyTheme = applyTheme;

const clearHistoryButton = document.querySelector("[data-clear-chat-history]");
clearHistoryButton?.addEventListener("click", async () => {
    clearHistoryButton.disabled = true;
    try {
        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
        const response = await fetch("/settings/chat-history/clear", {
            method: "POST",
            headers: { "X-CSRFToken": csrfToken || "", Accept: "application/json" },
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Could not clear history.");
        window.showSettingsToast?.(`Cleared ${result.deleted} saved assistant item(s).`);
    } catch (error) {
        window.showSettingsToast?.(error.message || "Could not clear history.");
    } finally {
        clearHistoryButton.disabled = false;
    }
});
