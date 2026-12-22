/* Hermes Portal – Shared site header.
   - Theme-Bootstrap (sofort, ohne defer)
   - Renders unified glassy header markup at <div id="site-header"></div>
   - Renders sidebar (≥1280px) with quick-nav + zuletzt besucht
   - Setzt active Nav-Item basierend auf body[data-page]
   - Brand-Name wird via window.HP_BRAND / window.HP_PORTAL_NAME aus base.html gesetzt.
*/
(function() {
    'use strict';

    var THEME_KEY  = 'theme';
    var RECENT_KEY = 'jtw_recent_pages';

    // ---- Theme helpers (run immediately) ---------------------------
    function getStoredTheme() {
        try { return localStorage.getItem(THEME_KEY); } catch (e) { return null; }
    }
    function preferredTheme() {
        var stored = getStoredTheme();
        if (stored === 'dark' || stored === 'light') return stored;
        if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) return 'light';
        return 'dark';
    }
    function applyTheme(t) {
        document.documentElement.setAttribute('data-theme', t);
        if (document.body) document.body.setAttribute('data-theme', t);
        var btn = document.querySelector('.site-header .theme-toggle');
        if (btn) btn.textContent = t === 'dark' ? '☀️' : '🌙';
    }
    var initialTheme = preferredTheme();
    applyTheme(initialTheme);

    function toggleTheme() {
        var current = document.documentElement.getAttribute('data-theme') || 'dark';
        var next = current === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
        applyTheme(next);
    }
    window.toggleTheme = toggleTheme;

    // ---- Article expand (used in news posts) -------------------------
    window.toggleArticle = function(btn) {
        var item = btn.closest('.news-item');
        if (!item) return;
        var full = item.querySelector('.news-full');
        if (!full) return;
        var open = full.classList.toggle('open');
        btn.textContent = open ? 'Weniger anzeigen' : 'Weiterlesen';
    };

    // ---- Nav configuration -------------------------------------------
    // Labels werden bei navItems() durch t('nav.<key>') übersetzt.
    var NAV_ALL = [
        { key: 'dashboard',i18n: 'nav.dashboard', fallback: 'Dashboard', href: '/',                   icon: '🏠' },
        { key: 'wiki',     i18n: 'nav.wiki',      fallback: 'Wiki',      href: '/wiki/',              icon: '📚' },
        { key: 'news',     i18n: 'nav.news',      fallback: 'News',      href: '/news/',              icon: '📰' },
        { key: 'briefing', i18n: 'nav.briefing',  fallback: 'Briefing',  href: '/briefing/',          icon: '☕' },
        { key: 'aufgaben', i18n: 'nav.aufgaben',  fallback: 'Tasks',     href: '/aufgaben/', icon: '✅' },
        { key: 'kanban',   i18n: 'nav.kanban',    fallback: 'Kanban',    href: '/kanban/',            icon: '🗂️' },
        { key: 'explorer', i18n: 'nav.explorer',  fallback: 'Explorer',  href: '/explorer/',          icon: '📂' },
        { key: 'chat',     i18n: 'nav.chat',      fallback: 'Chat',      href: '/chat/',              icon: '💬' },
        { key: 'activity', i18n: 'nav.activity',  fallback: 'Activity',  href: '/activity/',          icon: '⚡' },
        { key: 'settings', i18n: 'nav.settings',  fallback: 'Settings',  href: '/settings/',          icon: '⚙️' }
    ];
    // HA-Ingress-Prefix (leerer String, wenn standalone)
    var INGRESS = (typeof window !== 'undefined' && window.HP_INGRESS_PATH) || '';
    function withPrefix(p) { return INGRESS + p; }
    function esc(s) {
        return String(s).replace(/[&<>"']/g, function(c) {
            return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
        });
    }

    // Filter + Ingress-Prefix + i18n-Label-Lookup anwenden.
    // Respektiert window.HP_NAV_HIDE = { news: true, briefing: true }
    // Label-Auflösung: window.t(item.i18n) || item.fallback
    function navItems() {
        var hide = window.HP_NAV_HIDE || {};
        var translate = (typeof window.t === 'function') ? window.t : function(k){ return k; };
        return NAV_ALL.filter(function(item) {
            return !hide[item.key];
        }).map(function(item) {
            var label = item.i18n ? translate(item.i18n) : item.fallback;
            // Falls translate() den Key 1:1 zurückgibt (kein Treffer) → Fallback
            if (label === item.i18n) label = item.fallback || item.i18n;
            return { key: item.key, label: label, icon: item.icon, href: withPrefix(item.href) };
        });
    }

    // Wiki-only pages (for sidebar etc.)
    var WIKI_PAGES = { wiki: 1, 'wiki-page': 1, 'wiki-edit': 1, 'wiki-new': 1, 'wiki-search': 1, 'wiki-tags': 1 };

    // ---- Recent pages (localStorage) ---------------------------------
    function getRecent() {
        try {
            var raw = localStorage.getItem(RECENT_KEY);
            if (!raw) return [];
            var arr = JSON.parse(raw);
            return Array.isArray(arr) ? arr : [];
        } catch (e) { return []; }
    }
    function pushRecent() {
        // Nur sinnvolle Seiten in den Recent-Track; nicht jede static-Datei.
        // Unter HA-Ingress liegt der Pfad als /api/hassio_ingress/TOKEN/... vor —
        // den Prefix abziehen, damit die Vergleiche ('/', '/wiki/' etc.) greifen.
        var rawPath = location.pathname;
        var path = (INGRESS && rawPath.indexOf(INGRESS) === 0)
                    ? (rawPath.slice(INGRESS.length) || '/')
                    : rawPath;
        var title = (document.title || path).replace(/\s+[–—\-]\s+.*$/i, '');
        // Skip blog list/index pages (zu viele, zu generisch)
        if (path === '/' || /\/blog\/?$/.test(path) || /\/blog\/page\d+\.html$/.test(path)) return;
        if (path === '/wiki' || path === '/wiki/') return;
        if (path === '/activity' || path === '/activity/') return;
        if (path === '/settings/' || /^\/settings\/?/.test(path)) return;
        if (path === '/new' || path === '/search' || path === '/tags') return;
        try {
            var arr = getRecent();
            // Remove existing entry with same path
            arr = arr.filter(function(e) { return e.path !== path; });
            arr.unshift({ path: path, title: title, ts: Date.now() });
            arr = arr.slice(0, 5);
            localStorage.setItem(RECENT_KEY, JSON.stringify(arr));
        } catch (e) {}
    }

    // ---- Build markup -------------------------------------------------
    function buildHeader(activeKey) {
        var navHtml = navItems().map(function(item) {
            var cls = (item.key === activeKey) ? ' class="active"' : '';
            return '<a href="' + item.href + '"' + cls + '>' + item.label + '</a>';
        }).join('');

        var themeIcon = (document.documentElement.getAttribute('data-theme') === 'dark') ? '☀️' : '🌙';

        var brand = (window.HP_BRAND || window.HP_PORTAL_NAME || 'Hermes Portal');
        return (
            '<div class="header-logo" title="' + brand + '">' +
              '<img class="brand-logo" src="' + withPrefix('/static/portal/logo.png') + '" alt="" aria-hidden="true">' +
              '<span class="live-dot" aria-hidden="true"></span>' +
              '<span>' + brand + '</span>' +
            '</div>' +
            '<nav class="nav">' + navHtml + '</nav>' +
            '<div class="header-right">' +
              '<button type="button" onclick="toggleTheme()" class="theme-toggle" aria-label="Theme umschalten" title="Theme umschalten">' +
                themeIcon +
              '</button>' +
            '</div>'
        );
    }

    function buildSidebar(activeKey) {
        var navHtml = navItems().map(function(item) {
            var cls = (item.key === activeKey) ? 'sb-link active' : 'sb-link';
            return '<a href="' + item.href + '" class="' + cls + '">' +
                       '<span class="ico">' + item.icon + '</span>' +
                       '<span>' + item.label + '</span>' +
                   '</a>';
        }).join('');

        var recent = getRecent();
        var recentHtml = '';
        var _Tsb = (typeof window.t === 'function') ? window.t : function(k){ return k; };
        if (recent.length === 0) {
            recentHtml = '<div class="sb-empty">— ' + _Tsb('sidebar.recent.empty') + ' —</div>';
        } else {
            recentHtml = recent.map(function(r) {
                var label = (r.title || r.path).slice(0, 32);
                return '<a class="sb-recent" href="' + esc(withPrefix(r.path)) + '" title="' + esc(r.title || '') + '">' +
                           esc(label) +
                       '</a>';
            }).join('');
        }

        var version = (window.HP_VERSION || '');
        var versionFooter = version
            ? '<div class="sb-version" title="Hermes Portal Version">' +
                '<a href="https://github.com/jayjojayson/Hermes-Portal/releases/tag/v' + version + '" ' +
                'target="_blank" rel="noopener">v' + version + '</a>' +
                '<span id="sb-update-badge" hidden></span>' +
              '</div>'
            : '';
        return (
            '<div class="sb-group">' +
              '<div class="sb-label">Panel</div>' +
              navHtml +
            '</div>' +
            '<div class="sb-group">' +
              '<div class="sb-label">Zuletzt</div>' +
              recentHtml +
            '</div>' +
            versionFooter
        );
    }

    // ---- Sidebar toggle (separate state for dashboard vs. rest) ----
    var SIDEBAR_KEY_DB = 'wiki_sidebar_db_v2';
    var SIDEBAR_KEY_OT = 'wiki_sidebar_ot_v2';

    function isDashboardPage() {
        // Unter HA-Ingress liegt der Prefix vor dem eigentlichen Pfad
        var p = location.pathname;
        if (INGRESS && p.indexOf(INGRESS) === 0) p = p.slice(INGRESS.length);
        return p === '/' || p === '';
    }

    function getSidebarState() {
        try {
            var key = isDashboardPage() ? SIDEBAR_KEY_DB : SIDEBAR_KEY_OT;
            return localStorage.getItem(key);
        } catch (e) { return null; }
    }

    function setSidebarState(open) {
        try {
            var key = isDashboardPage() ? SIDEBAR_KEY_DB : SIDEBAR_KEY_OT;
            localStorage.setItem(key, open ? 'open' : 'closed');
        } catch (e) {}
    }

    function toggleSidebar() {
        var sb = document.getElementById('site-sidebar');
        if (!sb) return;
        var isCollapsed = sb.classList.contains('collapsed');
        sb.classList.toggle('collapsed');
        document.body.classList.toggle('collapsed');
        // isCollapsed is the state BEFORE toggle:
        //   was collapsed → now open → save open=true
        //   was open → now collapsed → save open=false
        setSidebarState(isCollapsed);

        // Update button icon
        var btn = document.getElementById('sidebar-toggle');
        if (btn) {
            btn.innerHTML = !isCollapsed ? '▶' : '◀';
        }

        // Show/hide floating open-button (replaces hover-strip in v1.1.8
        // — Hover-Strip kollidierte mit Home-Assistant-Sidebar am linken
        // Rand, klick-basierter Button ist eindeutiger)
        var floatBtn = document.getElementById('sidebar-float-open');
        if (floatBtn) {
            floatBtn.style.display = !isCollapsed ? 'flex' : 'none';
        }
    }

    function openSidebar() {
        var sb = document.getElementById('site-sidebar');
        if (!sb || !sb.classList.contains('collapsed')) return;
        sb.classList.remove('collapsed');
        document.body.classList.remove('collapsed');
        setSidebarState(true);
        var btn = document.getElementById('sidebar-toggle');
        if (btn) btn.innerHTML = '◀';
        var floatBtn = document.getElementById('sidebar-float-open');
        if (floatBtn) floatBtn.style.display = 'none';
    }

    function determineActive() {
        var explicit = document.body && document.body.getAttribute('data-page');
        if (explicit) return explicit;
        var p = location.pathname;
        if (p === '/') return 'dashboard';
        if (p.indexOf('/wiki') === 0 || p.indexOf('/entity/') === 0 || p.indexOf('/concept/') === 0 ||
            p.indexOf('/edit/') === 0 || p === '/new' || p === '/search' || p === '/tags') {
            return 'wiki';
        }
        if (p.indexOf('/activity') === 0) return 'activity';
        if (p.indexOf('/explorer') === 0) return 'explorer';
        if (p.indexOf('/briefing') === 0) return 'briefing';
        if (p.indexOf('/blog/briefing') >= 0) return 'briefing';
        if (p.indexOf('/aufgaben') === 0 || p.indexOf('/blog/aufgaben') >= 0) return 'aufgaben';
        if (p.indexOf('/kanban') === 0) return 'kanban';
        if (p.indexOf('/news') === 0) return 'news';
        if (p.indexOf('/blog/categories') >= 0 || p.indexOf('/blog/category-') >= 0) return 'news';
        if (p.indexOf('/settings') === 0) return 'settings';
        if (p.indexOf('/blog/anleitung') >= 0) return 'news';
        if (p.indexOf('/blog') >= 0) return 'news';
        return '';
    }

    function render() {
        var active = determineActive();
        var activeForNav = (active && active.indexOf('wiki') === 0) ? 'wiki' : active;
        var html = buildHeader(activeForNav);

        // ---- Header placeholder
        var placeholder = document.getElementById('site-header');
        if (!placeholder) {
            placeholder = document.createElement('header');
            placeholder.id = 'site-header';
            document.body.insertBefore(placeholder, document.body.firstChild);
        }
        if (placeholder.tagName.toLowerCase() !== 'header') {
            var hdr = document.createElement('header');
            hdr.id = 'site-header';
            placeholder.parentNode.replaceChild(hdr, placeholder);
            placeholder = hdr;
        }
        placeholder.className = 'site-header';
        placeholder.innerHTML = html;

        // Handy: Navigation ist eine waagerecht scrollbare Zeile → aktiven
        // Eintrag in die Mitte holen (v1.4.6)
        try {
            var navEl = placeholder.querySelector('.nav');
            var act = navEl && navEl.querySelector('a.active');
            if (navEl && act && navEl.scrollWidth > navEl.clientWidth) {
                navEl.scrollLeft = act.offsetLeft - (navEl.clientWidth - act.offsetWidth) / 2;
            }
        } catch (e) {}

        // ---- Sidebar (always injected; CSS hides it below 1280px)
        var sb = document.getElementById('site-sidebar');
        if (!sb) {
            sb = document.createElement('aside');
            sb.id = 'site-sidebar';
            sb.className = 'site-sidebar';
            // Sidebar nach dem Header in den Body
            placeholder.parentNode.insertBefore(sb, placeholder.nextSibling);
        }
        document.body.classList.add('has-sidebar');

        // ---- Sidebar content wrapper (so toggle button survives re-renders)
        var sbContent = document.getElementById('sidebar-content');
        if (!sbContent) {
            sbContent = document.createElement('div');
            sbContent.id = 'sidebar-content';
            sb.appendChild(sbContent);
        }
        sbContent.innerHTML = buildSidebar(activeForNav);

        // ---- Sidebar toggle button (right-aligned in Panel label)
        // Always re-position after sbContent re-render
        var firstLabel = sb.querySelector('#sidebar-content .sb-label');
        if (firstLabel) {
            firstLabel.style.display = 'flex';
            firstLabel.style.justifyContent = 'space-between';
            firstLabel.style.alignItems = 'center';
        }
        var toggleBtn = document.getElementById('sidebar-toggle');
        if (!toggleBtn) {
            toggleBtn = document.createElement('button');
            toggleBtn.id = 'sidebar-toggle';
            toggleBtn.className = 'sidebar-toggle-btn';
            toggleBtn.setAttribute('aria-label', 'Sidebar umschalten');
            toggleBtn.setAttribute('title', 'Sidebar ein-/ausklappen');
        }
        // Make sure button is attached to firstLabel (after re-render it may be detached)
        var currentParent = toggleBtn.parentNode;
        if (!currentParent || currentParent === sb) {
            if (firstLabel) firstLabel.appendChild(toggleBtn);
        }

        // ---- Floating open-button (replaces hover-strip in v1.1.8 —
        // sonst öffnete sich die Portal-Sidebar versehentlich, wenn man
        // im Home-Assistant-Frontend zur HA-eigenen Sidebar am linken
        // Rand fuhr. Klick-Button vermeidet das Mouse-Over-Konflikt.
        // Alten Hover-Strip explizit entfernen, falls noch vorhanden
        // (Upgrade-Pfad aus älteren Versionen).
        var legacyStrip = document.getElementById('sidebar-hover-strip');
        if (legacyStrip) legacyStrip.remove();
        var floatBtn = document.getElementById('sidebar-float-open');
        if (!floatBtn) {
            floatBtn = document.createElement('button');
            floatBtn.id = 'sidebar-float-open';
            floatBtn.className = 'sidebar-float-open-btn';
            floatBtn.setAttribute('type', 'button');
            floatBtn.setAttribute('aria-label', 'Sidebar aufklappen');
            floatBtn.setAttribute('title', 'Sidebar aufklappen');
            floatBtn.innerHTML = '▶';
            floatBtn.addEventListener('click', openSidebar);
            document.body.appendChild(floatBtn);
        }

        // Set initial state
        var savedState = getSidebarState();
        var shouldOpen;
        if (isDashboardPage()) {
            // Dashboard: default = open, but respect explicit close
            shouldOpen = (savedState !== 'closed');
        } else {
            // Other pages: default = closed, but respect explicit open
            shouldOpen = (savedState === 'open');
        }

        if (!shouldOpen) {
            sb.classList.add('collapsed');
            document.body.classList.add('collapsed');
            toggleBtn.innerHTML = '▶';
            floatBtn.style.display = 'flex';
        } else {
            sb.classList.remove('collapsed');
            document.body.classList.remove('collapsed');
            toggleBtn.innerHTML = '◀';
            floatBtn.style.display = 'none';
        }
        // Attach click handler
        toggleBtn.onclick = toggleSidebar;

        // Remove legacy <header> elements
        document.querySelectorAll('body > header').forEach(function(h) {
            if (h.id !== 'site-header') h.remove();
        });
        document.querySelectorAll('header').forEach(function(h) {
            if (h.id !== 'site-header' && !h.classList.contains('site-header')) h.remove();
        });

        // Footer auf statischen Blog-Pages mit dem Portal-Footer überschreiben.
        // Erkennung: <footer> ohne class="footer" (das ist der Portal-Footer aus base.html).
        var portalName = (window.HP_PORTAL_NAME || 'Hermes Portal');
        var currentYear = new Date().getFullYear();
        var footerHtml = '<img src="' + withPrefix('/static/portal/logo.png') + '" alt="" class="footer-logo" aria-hidden="true">'
            + '<span>' + portalName + ' &copy; ' + currentYear + '</span>';
        document.querySelectorAll('footer').forEach(function(f) {
            if (f.classList.contains('footer')) return; // Portal-eigener Footer – nicht anfassen
            f.className = 'footer';
            f.innerHTML = footerHtml;
        });

        // Auf statischen Blog-Pages: .hero-links (Anleitungen/Kategorien-Buttons) ausblenden,
        // weil das Portal keine separaten Anleitungs-/Kategorienseiten ausliefert.
        document.querySelectorAll('.hero-links').forEach(function(el) {
            el.style.display = 'none';
        });

        if (document.body) document.body.setAttribute('data-theme',
            document.documentElement.getAttribute('data-theme') || 'dark');

        // Track this page in recent (after render so title is final)
        try { pushRecent(); } catch (e) {}

        // Hermes-Status polling für Live-Dot im Header
        try { startHermesStatusPolling(); } catch (e) {}

        // Update-Check (GitHub Releases) — einmalig nach Render
        try { checkForUpdate(); } catch (e) {}
    }

    // ---- Update-Check ------------------------------------------------
    function checkForUpdate() {
        fetch(withPrefix('/api/version/check'), { cache: 'no-store' })
            .then(function(r){ return r.ok ? r.json() : null; })
            .then(function(d){
                if (!d || !d.update_available) return;
                var badge = document.getElementById('sb-update-badge');
                if (!badge) return;
                badge.hidden = false;
                badge.className = 'sb-update-badge';
                badge.innerHTML = ' · <a href="' + d.url + '" target="_blank" ' +
                                  'rel="noopener" title="Neue Version verfügbar: v' +
                                  d.latest + '">⬆ v' + d.latest + '</a>';
            })
            .catch(function(){ /* offline / rate-limit — ignorieren */ });
    }

    // ---- Hermes-Status für Live-Dot ----------------------------------
    // Einzige Abfrage des Hermes-Status im Portal. Das Dashboard hört auf das
    // Ereignis „hp:hermes-status“, statt selbst noch einmal zu fragen.
    var HERMES_STATUS_STATES = ['online', 'idle', 'offline', 'unknown', 'working'];
    var HERMES_POLL_MS = 10000;
    function applyHermesStatus(hermes) {
        var working = !!(hermes.working && hermes.working.active);
        var state = working ? 'working' : hermes.state;
        if (HERMES_STATUS_STATES.indexOf(state) < 0) state = 'unknown';
        var dot = document.querySelector('.site-header .live-dot');
        if (dot) {
            HERMES_STATUS_STATES.forEach(function(s) { dot.classList.remove('status-' + s); });
            dot.classList.add('status-' + state);
            dot.title = (typeof window.t === 'function') ? window.t('hermes.status.' + state) : 'Hermes: ' + state;
        }
        window.dispatchEvent(new CustomEvent('hp:hermes-status', { detail: hermes }));
    }
    var _hermesPolling = false;
    function pollHermesStatus() {
        if (_hermesPolling || document.hidden) return;
        _hermesPolling = true;
        fetch(withPrefix('/api/hermes/status'), { cache: 'no-store' })
            .then(function(r) { return r.ok ? r.json() : null; })
            .catch(function() { return null; })
            .then(function(d) {
                _hermesPolling = false;
                applyHermesStatus(d || { state: 'unknown' });
            });
    }
    var _hermesStatusInterval = null;
    function startHermesStatusPolling() {
        if (_hermesStatusInterval) return;
        // Erste Abfrage kurz verzögert, damit andere Page-Loads nicht behindert werden
        setTimeout(pollHermesStatus, 300);
        _hermesStatusInterval = setInterval(pollHermesStatus, HERMES_POLL_MS);
        // Im Hintergrund wird nicht abgefragt, beim Zurückkehren sofort
        document.addEventListener('visibilitychange', pollHermesStatus);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', render);
    } else {
        render();
    }
})();
