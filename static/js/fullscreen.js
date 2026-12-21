(() => {
    const shell = document.getElementById("player-shell");
    const button = document.getElementById("screen-toggle");
    if (!shell || !button) return;

    const current = () => document.fullscreenElement || document.webkitFullscreenElement;
    const enter = shell.requestFullscreen || shell.webkitRequestFullscreen;
    const leave = document.exitFullscreen || document.webkitExitFullscreen;
    let fallback = false;

    function sync() {
        if (current() === shell) fallback = false;
        const expanded = fallback || current() === shell;
        shell.classList.toggle("expanded", expanded);
        document.documentElement.classList.toggle("player-open", expanded);
        const label = expanded ? "Exit fullscreen" : "Fullscreen";
        button.title = label;
        button.setAttribute("aria-label", label);
    }

    function fillWindow() {
        if (!current()) fallback = true;
        sync();
    }

    button.addEventListener("click", async () => {
        if (fallback) {
            fallback = false;
        } else if (current() === shell) {
            try { await leave.call(document); } finally { sync(); }
        } else if (enter && leave) {
            // The request must run in the user click, before any asynchronous work.
            try { await enter.call(shell); } catch { fillWindow(); }
        } else {
            fillWindow();
        }
        sync();
    });

    for (const event of ["fullscreenchange", "webkitfullscreenchange"]) {
        document.addEventListener(event, sync);
    }
    for (const event of ["fullscreenerror", "webkitfullscreenerror"]) {
        shell.addEventListener(event, e => {
            if (e.target === shell) fillWindow();
        });
    }
    document.addEventListener("keydown", e => {
        if (e.key === "Escape" && fallback) {
            fallback = false;
            sync();
            button.focus();
        }
    });
    button.hidden = false;
})();
