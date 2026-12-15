(() => {
    if (window.fintrackShellInitialized) return;
    window.fintrackShellInitialized = true;

    if (!document.querySelector('link[data-fintrack-design-system]')) {
        const stylesheet = document.createElement('link');
        stylesheet.rel = 'stylesheet';
        stylesheet.href = '/static/css/app.css';
        stylesheet.dataset.fintrackDesignSystem = 'true';
        document.head.appendChild(stylesheet);
    }

    const sidebar = document.querySelector('.sidebar');
    if (sidebar) {
        if (sidebar.dataset.fintrackShellInitialized === 'true') return;
        sidebar.dataset.fintrackShellInitialized = 'true';

        const groups = [
            ['OVERVIEW', [['/dashboard', '⌂', 'Dashboard']]],
            ['MONEY', [['/expenses', '◌', 'Expenses'], ['/goals', '◎', 'Goals']]],
            ['INVESTMENTS', [['/portfolio', '▣', 'Portfolio'], ['/market', '◒', 'Market'], ['/watchlist', '★', 'Watchlist'], ['/risk', '◈', 'Risk Analysis'], ['/trading', '◫', 'Paper Trading']]],
            ['INSIGHTS & TOOLS', [['/reports', '⌁', 'Reports'], ['/learning', '▤', 'Learning Hub'], ['/chatbot', '✦', 'Assistant']]],
            ['ACCOUNT', [['/profile', '●', 'Profile'], ['/settings', '⚙', 'Settings']]],
        ];

        sidebar.innerHTML = '<div class="app-brand"><strong>FinTrack</strong></div>';
        groups.forEach(([label, links]) => {
            const heading = document.createElement('div');
            heading.className = 'nav-section-label';
            heading.textContent = label;
            sidebar.appendChild(heading);
            links.forEach(([href, icon, text]) => {
                const link = document.createElement('a');
                link.href = href;
                link.innerHTML = `<span aria-hidden="true">${icon}</span><span>${text}</span>`;
                const isActive = location.pathname === href || (href === '/market' && location.pathname === '/trading') || (href === '/dashboard' && location.pathname === '/');
                if (isActive) link.classList.add('active');
                sidebar.appendChild(link);
            });
        });

        const logout = document.createElement('a');
        logout.href = '/logout';
        logout.className = 'app-logout';
        logout.innerHTML = '<span aria-hidden="true">↪</span><span>Logout</span>';
        sidebar.appendChild(logout);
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
                theme.textContent = light ? '☀' : '☾';
            });
        }
    }
})();
