(() => {
    const card = document.currentScript.parentElement;
    const form = card.querySelector("form");
    function record(kind) {
        const data = new FormData(form);
        data.set("kind", kind);
        fetch(form.action, {method: "POST", body: data, keepalive: true,
            mode: "same-origin", referrerPolicy: "strict-origin"}).catch(() => {});
    }
    card.querySelector("a").addEventListener("click", () => record("click"), {once: true});
    if (!window.IntersectionObserver) return;
    let timer;
    let visible = false;
    function update() {
        clearTimeout(timer);
        if (!visible || document.hidden) return;
        timer = setTimeout(() => {
            observer.disconnect();
            document.removeEventListener("visibilitychange", update);
            record("impression");
        }, 1000);
    }
    const observer = new IntersectionObserver(entries => {
        visible = entries[entries.length - 1].intersectionRatio >= 0.5;
        update();
    }, {threshold: 0.5});
    document.addEventListener("visibilitychange", update);
    observer.observe(card);
})();
