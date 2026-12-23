(() => {
    const storageKey = "smart-campus-theme";
    const root = document.documentElement;

    function readTheme() {
        try {
            return localStorage.getItem(storageKey) === "dark" ? "dark" : "light";
        } catch {
            return "light";
        }
    }

    function applyTheme(theme) {
        root.dataset.theme = theme;
        const toggle = document.querySelector(".theme-toggle");
        if (toggle) {
            const dark = theme === "dark";
            toggle.setAttribute("aria-pressed", String(dark));
            toggle.title = dark ? "Switch to light mode" : "Switch to dark mode";
        }
    }

    applyTheme(readTheme());

    document.addEventListener("DOMContentLoaded", () => {
        applyTheme(root.dataset.theme);
        const toggle = document.querySelector(".theme-toggle");
        if (!toggle) return;
        toggle.addEventListener("click", () => {
            const theme = root.dataset.theme === "dark" ? "light" : "dark";
            applyTheme(theme);
            try {
                localStorage.setItem(storageKey, theme);
            } catch {
                // The current page can still switch themes if storage is unavailable.
            }
        });
    });

    window.addEventListener("storage", event => {
        if (event.key === storageKey || event.key === null) applyTheme(readTheme());
    });
})();
