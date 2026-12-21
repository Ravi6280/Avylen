(() => {
    const snow = document.getElementById("snow");
    const toggle = document.getElementById("snow-toggle");
    const gift = document.getElementById("gift");
    const picks = document.querySelectorAll("#holiday-picks .movie-card");
    if (!snow || !toggle || !gift || !picks.length) return;
    gift.hidden = false;
    gift.addEventListener("click", () => {
        location.assign(picks[Math.floor(Math.random() * picks.length)].href);
    });

    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const key = "avylen-snow";
    function update() {
        let enabled = !motion.matches;
        try { enabled = enabled && localStorage.getItem(key) !== "off"; } catch {}
        if (enabled && !snow.childElementCount) {
            for (let i = 0; i < 52; i++) {
                const dot = document.createElement("i");
                dot.style.left = Math.random() * 100 + "%";
                dot.style.animationDelay = -Math.random() * 18 + "s";
                dot.style.animationDuration = 8 + Math.random() * 10 + "s";
                snow.append(dot);
            }
        }
        setSnow(enabled);
        toggle.hidden = motion.matches;
    }
    function setSnow(enabled) {
        snow.hidden = !enabled;
        toggle.setAttribute("aria-pressed", String(enabled));
        document.getElementById("snow-label").textContent = enabled ? "Snow on" : "Snow off";
    }
    toggle.addEventListener("click", () => {
        const enable = snow.hidden;
        try { localStorage.setItem(key, enable ? "on" : "off"); } catch {}
        if (enable && !snow.childElementCount) update();
        setSnow(enable);
    });
    motion.addEventListener?.("change", update);
    update();
})();
