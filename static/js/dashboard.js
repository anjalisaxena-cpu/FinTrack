document.addEventListener("DOMContentLoaded", async () => {
    const stocksContainer = document.getElementById("stocks");
    if (!stocksContainer) return;

    try {
        const response = await fetch("/api/market");
        if (!response.ok) throw new Error("Market data request failed");

        const payload = await response.json();
        const stocks = Array.isArray(payload?.stocks)
            ? payload.stocks
            : Object.values(payload?.stocks || {});
        stocksContainer.replaceChildren();

        if (!stocks.length) {
            const emptyMessage = document.createElement("p");
            emptyMessage.textContent = "No market quotes are available right now.";
            stocksContainer.append(emptyMessage);
            drawChart([]);
            return;
        }

        for (const stock of stocks) {
            const row = document.createElement("div");
            row.className = "stock";

            const name = document.createElement("span");
            name.className = "stock-name";
            name.textContent = stock.name || stock.symbol || "Unknown company";

            const price = document.createElement("span");
            price.className = "stock-price";
            const numericPrice = Number(stock.price);
            price.textContent = Number.isFinite(numericPrice) && numericPrice > 0
                ? "₹" + numericPrice.toLocaleString("en-IN")
                : "N/A";

            const movement = document.createElement("span");
            const percent = Number(stock.change_percent);
            if (Number.isFinite(percent) && Number.isFinite(numericPrice) && numericPrice > 0) {
                movement.className = percent >= 0 ? "positive" : "negative";
                movement.textContent = (percent >= 0 ? "+" : "") + percent.toFixed(2) + "%";
            } else {
                movement.textContent = "N/A";
            }

            row.append(name, price, movement);
            stocksContainer.append(row);
        }

        drawChart(stocks.filter((stock) => Number.isFinite(Number(stock.price)) && Number(stock.price) > 0));
    } catch (error) {
        const message = document.createElement("p");
        message.className = "market-error";
        message.textContent = "Market data could not be loaded. Please refresh the page.";
        stocksContainer.replaceChildren(message);
    }
});

// Mobile navigation drawer
const mobileMenuButton = document.getElementById("mobileMenuButton");
const mobileNavDrawer = document.getElementById("mobileNavDrawer");
const mobileNavOverlay = document.getElementById("mobileNavOverlay");
const mobileNavClose = document.getElementById("mobileNavClose");
const mobileThemeToggle = document.getElementById("mobileThemeToggle");

function setMobileDrawer(open) {
    if (!mobileNavDrawer || !mobileNavOverlay) return;
    mobileNavDrawer.classList.toggle("open", open);
    mobileNavOverlay.classList.toggle("visible", open);
    mobileNavOverlay.hidden = !open;
    mobileNavDrawer.setAttribute("aria-hidden", String(!open));
    mobileMenuButton?.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("drawer-open", open);
}

mobileMenuButton?.addEventListener("click", () => {
    setMobileDrawer(!mobileNavDrawer.classList.contains("open"));
});
mobileNavClose?.addEventListener("click", () => setMobileDrawer(false));
mobileNavOverlay?.addEventListener("click", () => setMobileDrawer(false));
mobileNavDrawer?.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => setMobileDrawer(false));
});
document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setMobileDrawer(false);
});

mobileThemeToggle?.addEventListener("click", () => {
    const isLight = document.body.classList.toggle("light-mode");
    localStorage.setItem("fintrack-theme", isLight ? "light" : "dark");
    mobileThemeToggle.textContent = isLight ? "☀" : "☾";
    if (themeToggle) themeToggle.textContent = isLight ? "☀️" : "🌙";
});

function drawChart(stocks) {
    const chartCanvas = document.getElementById("chart");
    if (!chartCanvas || typeof Chart === "undefined") return;

    Chart.getChart(chartCanvas)?.destroy();
    new Chart(chartCanvas, {
        type: "bar",
        data: {
            labels: stocks.map((stock) => stock.name || stock.symbol),
            datasets: [{
                label: "Latest quote (₹)",
                data: stocks.map((stock) => Number(stock.price)),
                backgroundColor: stocks.map((stock) => Number(stock.change_percent) >= 0
                    ? "rgba(0, 255, 136, 0.58)"
                    : "rgba(255, 99, 132, 0.58)"),
                borderColor: stocks.map((stock) => Number(stock.change_percent) >= 0
                    ? "#00ff88"
                    : "#ff6384"),
                borderWidth: 1,
                borderRadius: 5
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { labels: { color: "#ffffff" } },
                tooltip: { callbacks: { label: (context) => "₹" + Number(context.raw).toLocaleString("en-IN") } }
            },
            scales: {
                x: { ticks: { color: "#d7edf8" }, grid: { color: "rgba(255,255,255,0.1)" } },
                y: {
                    beginAtZero: true,
                    ticks: { color: "#d7edf8", callback: (value) => "₹" + Number(value).toLocaleString("en-IN") },
                    grid: { color: "rgba(255,255,255,0.1)" }
                }
            }
        }
    });
}

// ========================================
// PANEL STATE MANAGEMENT
// ========================================

const notificationBtn = document.getElementById("notificationBtn");
const notificationPanel = document.getElementById("notificationPanel");
const aiWidgetButton = document.getElementById("aiWidgetButton");
const aiQuickChat = document.getElementById("aiQuickChat");

if (!window.fintrackPanelState) {
    window.fintrackPanelState = { active: null, initialized: false };
}

if (window.fintrackPanelState.initialized) {
    console.warn("FinTrack panel state already initialized.");
} else {
    function setPanelState(panelName) {
        const nextPanel = window.fintrackPanelState.active === panelName ? null : panelName;
        window.fintrackPanelState.active = nextPanel;

        const notificationsOpen = nextPanel === "notifications";
        const chatbotOpen = nextPanel === "chatbot";

        if (notificationBtn) {
            notificationBtn.setAttribute("aria-expanded", String(notificationsOpen));
        }

        if (notificationPanel) {
            notificationPanel.classList.toggle("show", notificationsOpen);
            notificationPanel.hidden = !notificationsOpen;
            notificationPanel.setAttribute("aria-hidden", String(!notificationsOpen));
        }

        if (aiWidgetButton) {
            aiWidgetButton.setAttribute("aria-expanded", String(chatbotOpen));
        }

        if (aiQuickChat) {
            aiQuickChat.classList.toggle("open", chatbotOpen);
            aiQuickChat.hidden = !chatbotOpen;
            aiQuickChat.setAttribute("aria-hidden", String(!chatbotOpen));
            if (chatbotOpen) {
                document.getElementById("aiChatInput")?.focus();
            }
        }
    }

    window.fintrackSetPanel = setPanelState;

    if (notificationBtn) {
        notificationBtn.addEventListener("click", (event) => {
            event.stopPropagation();
            setPanelState(window.fintrackPanelState.active === "notifications" ? null : "notifications");
        });
    }

    if (aiWidgetButton && aiQuickChat) {
        aiWidgetButton.addEventListener("click", (event) => {
            event.stopPropagation();
            setPanelState(window.fintrackPanelState.active === "chatbot" ? null : "chatbot");
        });
    }

    document.addEventListener("click", (event) => {
        const clickedNotification = event.target.closest("#notificationBtn") || event.target.closest("#notificationPanel");
        const clickedChatbot = event.target.closest("#aiWidgetButton") || event.target.closest("#aiQuickChat");

        if (!clickedNotification && !clickedChatbot) {
            setPanelState(null);
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            setPanelState(null);
        }
    });

    window.fintrackPanelState.initialized = true;
}

// ========================================
// DARK / LIGHT MODE
// ========================================

const themeToggle =
    document.getElementById("themeToggle");


function applyTheme() {

    const savedTheme =
        localStorage.getItem("fintrack-theme");


    if (savedTheme === "light") {

        document.body.classList.add(
            "light-mode"
        );

        if (themeToggle) {

            themeToggle.textContent = "☀️";

        }

    } else {

        document.body.classList.remove(
            "light-mode"
        );

        if (themeToggle) {

            themeToggle.textContent = "🌙";

        }

    }

}


applyTheme();


if (themeToggle) {

    themeToggle.addEventListener(
        "click",
        function () {

            const isLight =
                document.body.classList.toggle(
                    "light-mode"
                );


            if (isLight) {

                themeToggle.textContent = "☀️";

                localStorage.setItem(
                    "fintrack-theme",
                    "light"
                );

            } else {

                themeToggle.textContent = "🌙";

                localStorage.setItem(
                    "fintrack-theme",
                    "dark"
                );

            }

        }
    );

}