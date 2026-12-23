(() => {
    const url = document.currentScript.dataset.unreadUrl;
    let checking = false;

    async function refreshBadge() {
        if (!url || checking || document.hidden) return;
        checking = true;
        try {
            const response = await fetch(url, { cache: "no-store" });
            if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) return;
            const { unread } = await response.json();
            document.querySelectorAll(".notification-unread-dot").forEach(dot => {
                dot.hidden = !unread;
            });
            document.querySelectorAll("[data-notification-link]").forEach(link => {
                link.setAttribute("aria-label", unread ? "Notifications, unread updates" : "Notifications");
            });
        } catch {
            // Keep the last known indicator when the connection is unavailable.
        } finally {
            checking = false;
        }
    }

    refreshBadge();
    window.setInterval(refreshBadge, 60000);
    document.addEventListener("visibilitychange", refreshBadge);
})();
