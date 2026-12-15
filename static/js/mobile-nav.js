(() => {
    if (window.fintrackMobileNavInitialized) return;
    window.fintrackMobileNavInitialized = true;

    if (!document.querySelector('link[data-fintrack-design-system]')) {
        const stylesheet = document.createElement('link');
        stylesheet.rel = 'stylesheet';
        stylesheet.href = '/static/css/app.css';
        stylesheet.dataset.fintrackDesignSystem = 'true';
        document.head.appendChild(stylesheet);
    }

    const shellSidebar = document.querySelector('.sidebar');
    if (shellSidebar && shellSidebar.dataset.fintrackShell !== 'true') {
        shellSidebar.dataset.fintrackShell = 'true';
        const groups = [
            ['OVERVIEW', [['/dashboard', '⌂', 'Dashboard']]],
            ['MONEY', [['/expenses', '◌', 'Expenses'], ['/goals', '◎', 'Goals']]],
            ['INVESTMENTS', [['/portfolio', '▣', 'Portfolio'], ['/market', '◒', 'Market'], ['/watchlist', '★', 'Watchlist'], ['/risk', '◈', 'Risk Analysis'], ['/trading', '◫', 'Paper Trading']]],
            ['INSIGHTS & TOOLS', [['/reports', '⌁', 'Reports'], ['/learning', '▤', 'Learning Hub'], ['/chatbot', '✦', 'Assistant']]],
            ['ACCOUNT', [['/profile', '●', 'Profile'], ['/settings', '⚙', 'Settings']]],
        ];
        shellSidebar.innerHTML = '<div class="app-brand"><strong>FinTrack</strong></div>';
        groups.forEach(([label, links]) => {
            shellSidebar.insertAdjacentHTML('beforeend', `<div class="nav-section-label">${label}</div>`);
            links.forEach(([href, icon, text]) => shellSidebar.insertAdjacentHTML('beforeend', `<a href="${href}" class="${location.pathname === href ? 'active' : ''}"><span>${icon}</span><span>${text}</span></a>`));
        });
        shellSidebar.insertAdjacentHTML('beforeend', '<a href="/logout" class="app-logout"><span>↪</span><span>Logout</span></a>');
    }

    const main = document.querySelector('.main, .main-content, .market-main');
    if (main && !main.querySelector('.app-topbar')) {
        const topbar = document.createElement('div');
        topbar.className = 'app-topbar';
        topbar.innerHTML = '<strong>FinTrack</strong><div class="app-topbar-actions"><a href="/chatbot" aria-label="Assistant">✦</a><a href="/notifications/all" aria-label="Notifications">🔔</a><button type="button" data-shell-theme aria-label="Change theme">☾</button></div>';
        main.prepend(topbar);
        const theme = topbar.querySelector('[data-shell-theme]');
        if (theme) {
            theme.addEventListener('click', () => {
                const light = document.body.classList.toggle('light-mode');
                localStorage.setItem('fintrack-theme', light ? 'light' : 'dark');
            });
        }
    }

    if (window.innerWidth > 760 || document.getElementById("mobileNavDrawer")) return;

    const sidebar = document.querySelector(".sidebar");
    if (!sidebar) return;

    const links = new Map([...sidebar.querySelectorAll("a")].map((link) => [link.getAttribute("href"), link.textContent.trim()]));
    const groups = [
        { label: "Overview", links: [["/dashboard", "Dashboard"]] },
        { label: "Money", links: [["/expenses", "Expenses"], ["/goals", "Goals"]] },
        { label: "Investments", links: [["/portfolio", "Portfolio"], ["/market", "Market"], ["/watchlist", "Watchlist"], ["/risk", "Risk Analysis"], ["/trading", "Paper Trading"]] },
        { label: "Insights & Tools", links: [["/reports", "Reports"], ["/learning", "Learning Hub"], ["/chatbot", "Assistant"]] },
        { label: "Account", links: [["/profile", "Profile"], ["/settings", "Settings"]] }
    ];

    const style = document.createElement("style");
    style.textContent = `
        @media (max-width: 760px) {
            body { padding-top: 64px !important; overflow-x: hidden; }
            body.drawer-open { overflow: hidden; }
            .mobile-header { position: fixed; inset: 0 0 auto; z-index: 1200; display:flex; align-items:center; justify-content:space-between; height:64px; padding:0 14px; border-bottom:1px solid rgba(255,255,255,.1); background:rgba(7,17,31,.95); backdrop-filter:blur(18px); }
            .mobile-brand { display:inline-flex; align-items:center; gap:8px; color:#f4f7fb; text-decoration:none; font:700 17px 'Segoe UI',sans-serif; }
            .mobile-brand span { display:grid; place-items:center; width:32px; height:32px; border-radius:9px; background:linear-gradient(135deg,#b5f36a,#63d8c2); color:#10200f; font-size:11px; }
            .mobile-menu-button,.mobile-header-icon { display:grid; place-items:center; width:42px; height:42px; min-width:42px; padding:0; margin:0; border:1px solid rgba(255,255,255,.12); border-radius:11px; background:rgba(255,255,255,.07); color:#e9f2f8; cursor:pointer; text-decoration:none; font-size:20px; }
            .mobile-header-actions { display:flex; gap:7px; }
            .mobile-nav-overlay { position:fixed; inset:0; z-index:1300; background:rgba(1,7,15,.68); opacity:0; pointer-events:none; transition:opacity .25s ease; }
            .mobile-nav-overlay.visible { opacity:1; pointer-events:auto; }
            .mobile-nav-drawer { position:fixed; top:0; bottom:0; left:0; z-index:1400; width:min(84vw,340px); padding:19px 15px; overflow-y:auto; background:#0b182a; border-right:1px solid rgba(99,216,194,.22); box-shadow:18px 0 55px rgba(0,0,0,.35); transform:translateX(-102%); transition:transform .25s ease; }
            .mobile-nav-drawer.open { transform:translateX(0); }
            .mobile-drawer-header { display:flex; align-items:center; justify-content:space-between; padding-bottom:22px; border-bottom:1px solid rgba(255,255,255,.1); }
            .mobile-drawer-close { width:40px; height:40px; padding:0; margin:0; border:0; background:transparent; color:#aab8c7; cursor:pointer; font-size:28px; }
            .mobile-nav-groups { display:grid; gap:7px; padding-top:18px; }
            .mobile-nav-link,.mobile-nav-groups summary { display:flex; align-items:center; gap:12px; min-height:46px; padding:0 12px; border-radius:10px; color:#cfdae4; cursor:pointer; text-decoration:none; font:14px 'Segoe UI',sans-serif; list-style:none; }
            .mobile-nav-link:hover,.mobile-nav-groups summary:hover { background:rgba(99,216,194,.1); color:#b5f36a; }
            .mobile-nav-groups summary::-webkit-details-marker { display:none; }
            .mobile-nav-groups summary b { margin-left:auto; color:#8091a6; }
            .mobile-nav-groups details > a { display:block; min-height:42px; padding:11px 12px 11px 45px; border-radius:9px; color:#98a9ba; text-decoration:none; font:13px 'Segoe UI',sans-serif; }
            .mobile-nav-groups details > a:hover { background:rgba(181,243,106,.08); color:#b5f36a; }
            .mobile-logout { margin-top:13px; border-top:1px solid rgba(255,255,255,.1); border-radius:0; color:#ff9aa6; }
            body.light-mode .mobile-header { background:rgba(244,248,252,.96); border-color:rgba(7,17,31,.12); }
            body.light-mode .mobile-header,.light-mode .mobile-brand { color:#0f172a; }
            body.light-mode .mobile-nav-drawer { background:#f4f8fc; border-color:#dce6f0; }
            body.light-mode .mobile-nav-link,body.light-mode .mobile-nav-groups summary { color:#334155; }
            body.light-mode .mobile-nav-groups details > a { color:#64748b; }
        }
    `;
    document.head.appendChild(style);

    const header = document.createElement("header");
    header.className = "mobile-header";
    header.innerHTML = '<button class="mobile-menu-button" aria-label="Open navigation" aria-expanded="false">☰</button><a class="mobile-brand" href="/dashboard">FinTrack</a><div class="mobile-header-actions"><a class="mobile-header-icon" href="/notifications/all" aria-label="Notifications">🔔</a><button class="mobile-header-icon" data-mobile-theme aria-label="Change theme">☾</button></div>';
    document.body.prepend(header);

    const overlay = document.createElement("div");
    overlay.className = "mobile-nav-overlay";
    document.body.appendChild(overlay);

    const drawer = document.createElement("aside");
    drawer.className = "mobile-nav-drawer";
    drawer.innerHTML = '<div class="mobile-drawer-header"><a class="mobile-brand" href="/dashboard">FinTrack</a><button class="mobile-drawer-close" aria-label="Close navigation">×</button></div><nav class="mobile-nav-groups" aria-label="Mobile navigation"></nav>';
    const nav = drawer.querySelector("nav");
    groups.forEach((group, index) => {
        const available = group.links.filter(([href]) => links.has(href) || href === "/dashboard");
        if (!available.length) return;
        if (index === 0) {
            nav.insertAdjacentHTML("beforeend", `<a class="mobile-nav-link" href="${available[0][0]}">⌂ <span>${available[0][1]}</span></a>`);
            return;
        }
        const details = document.createElement("details");
        const active = available.some(([href]) => location.pathname === href);
        details.open = active;
        details.innerHTML = `<summary>◌ <span>${group.label}</span><b>⌄</b></summary>${available.map(([href, label]) => `<a href="${href}">${label}</a>`).join("")}`;
        nav.appendChild(details);
    });
    nav.insertAdjacentHTML("beforeend", '<a class="mobile-nav-link mobile-logout" href="/logout">↪ <span>Logout</span></a>');
    document.body.appendChild(drawer);

    const close = () => { drawer.classList.remove("open"); overlay.classList.remove("visible"); document.body.classList.remove("drawer-open"); header.querySelector(".mobile-menu-button").setAttribute("aria-expanded", "false"); };
    header.querySelector(".mobile-menu-button").addEventListener("click", () => { drawer.classList.add("open"); overlay.classList.add("visible"); document.body.classList.add("drawer-open"); header.querySelector(".mobile-menu-button").setAttribute("aria-expanded", "true"); });
    drawer.querySelector(".mobile-drawer-close").addEventListener("click", close);
    overlay.addEventListener("click", close);
    drawer.querySelectorAll("a").forEach((link) => link.addEventListener("click", close));
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });
    header.querySelector("[data-mobile-theme]").addEventListener("click", () => { const light = document.body.classList.toggle("light-mode"); localStorage.setItem("fintrack-theme", light ? "light" : "dark"); header.querySelector("[data-mobile-theme]").textContent = light ? "☀" : "☾"; });
})();
