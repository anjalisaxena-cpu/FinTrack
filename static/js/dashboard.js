document.addEventListener("DOMContentLoaded", async () => {
    const stocksContainer = document.getElementById("stocks");

    try {
        const response = await fetch("/api/market");
        if (!response.ok) {
            throw new Error("Market data request failed");
        }

        const stocks = await response.json();
        stocksContainer.innerHTML = stocks.map((stock) => {
            const changeClass = stock.change >= 0 ? "positive" : "negative";
            const changeSign = stock.change >= 0 ? "+" : "";

            return `
                <div class="stock">
                    <span class="stock-name">${stock.name}</span>
                    <span class="stock-price">${Number(stock.price) > 0 ? `₹${Number(stock.price).toLocaleString("en-IN")}` : "N/A"}</span>
                    <span class="${changeClass}">${changeSign}${stock.change}%</span>
                </div>
            `;
        }).join("");

        drawChart(stocks.filter((stock) => Number(stock.price) > 0));
    } catch (error) {
        stocksContainer.innerHTML = "<p class=\"market-error\">Market data could not be loaded. Please refresh the page.</p>";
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
    if (!chartCanvas || typeof Chart === "undefined") {
        return;
    }

    new Chart(chartCanvas, {
        type: "line",
        data: {
            labels: stocks.map((stock) => stock.name),
            datasets: [{
                label: "Market Price",
                data: stocks.map((stock) => stock.price),
                borderColor: "#00ff88",
                backgroundColor: "rgba(0, 255, 136, 0.14)",
                fill: true,
                tension: 0.35,
                pointBackgroundColor: "#00e5ff"
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { labels: { color: "#ffffff" } }
            },
            scales: {
                x: { ticks: { color: "#d7edf8" }, grid: { color: "rgba(255,255,255,0.1)" } },
                y: { ticks: { color: "#d7edf8" }, grid: { color: "rgba(255,255,255,0.1)" } }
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