(() => {
    const input = document.querySelector('form[role="search"] input[name="q"]');
    if (!input) return;
    const endpoint = document.currentScript.dataset.index;
    const genre = input.form.elements.namedItem("genre");
    const type = input.form.elements.namedItem("type");
    const list = document.createElement("div");
    list.id = "title-suggestions";
    list.hidden = true;
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", "Matching titles");
    document.body.append(list);
    input.autocomplete = "off";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-expanded", "false");

    const normalize = text => text.normalize("NFKD").toLowerCase()
        .replace(/\p{M}|['’]/gu, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    let dismissed = false;
    let active = -1;
    let items = [];
    let loadedGenre;
    let request;

    function close() {
        list.hidden = true;
        active = -1;
        input.setAttribute("aria-expanded", "false");
        input.removeAttribute("aria-activedescendant");
    }

    function position() {
        if (list.hidden) return;
        const rect = input.getBoundingClientRect();
        const width = Math.min(innerWidth - 24, Math.max(340, rect.width));
        const above = rect.bottom > innerHeight * 0.6;
        Object.assign(list.style, {
            width: width + "px",
            left: Math.max(12, Math.min(rect.left, innerWidth - width - 12)) + "px",
            top: above ? "auto" : rect.bottom + 9 + "px",
            bottom: above ? innerHeight - rect.top + 9 + "px" : "auto",
            maxHeight: Math.max(72, (above ? rect.top : innerHeight - rect.bottom) - 24) + "px"
        });
    }

    function show() {
        close();
        const query = normalize(input.value);
        if (dismissed || !query || document.activeElement !== input) return;
        const words = query.split(" ");
        const matches = [];
        for (const item of items) {
            if (type?.value && type.value !== item.type) continue;
            const name = item.normalized;
            if (!words.every(word => name.includes(word))) continue;
            const rank = name === query ? 0 : name.startsWith(query) ? 1 :
                name.includes(" " + query) ? 2 : name.includes(query) ? 3 : 4;
            matches.push({item, rank});
        }
        list.replaceChildren();
        matches.sort((a,b) => a.rank - b.rank).slice(0, 6).forEach(({item}, i) => {
            const link = document.createElement("a");
            link.id = "suggestion-" + i;
            link.href = item.url;
            link.tabIndex = -1;
            link.setAttribute("role", "option");
            link.setAttribute("aria-selected", "false");
            const name = document.createElement("strong");
            name.textContent = item.name;
            const meta = document.createElement("small");
            meta.textContent = [item.type === "movie" ? "Movie" : "Series", item.year]
                .filter(Boolean).join(" · ");
            link.append(name, meta);
            list.append(link);
        });
        if (!list.childElementCount) return;
        list.hidden = false;
        list.scrollTop = 0;
        input.setAttribute("aria-expanded", "true");
        position();
    }

    async function load() {
        dismissed = false;
        const filter = genre?.value || "";
        if (filter === loadedGenre) return show();
        request?.abort();
        request = new AbortController();
        const {signal} = request;
        loadedGenre = filter;
        items = [];
        close();
        try {
            const url = new URL(endpoint, location.origin);
            if (filter) url.searchParams.set("genre", filter);
            const response = await fetch(url, {signal});
            if (!response.ok) throw Error();
            const data = await response.json();
            if (signal.aborted) return;
            items = data.titles.map(item => ({...item, normalized: normalize(item.name)}));
            show();
        } catch {
            if (!signal.aborted) loadedGenre = undefined;
        }
    }

    input.addEventListener("focus", load);
    input.addEventListener("input", () => { dismissed = false; show(); });
    input.addEventListener("blur", () => setTimeout(close, 160));
    list.addEventListener("mousedown", e => e.preventDefault());
    input.addEventListener("keydown", e => {
        if (e.isComposing) return;
        if (e.key === "Escape") {
            dismissed = true;
            e.preventDefault();
            close();
            return;
        }
        if (e.key === "Enter" && active >= 0) {
            e.preventDefault();
            list.children[active].click();
            return;
        }
        if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
        dismissed = false;
        if (list.hidden) show();
        if (list.hidden) return;
        e.preventDefault();
        const n = list.childElementCount;
        const down = e.key === "ArrowDown";
        active = active < 0 ? (down ? 0 : n - 1) : (active + (down ? 1 : -1) + n) % n;
        Array.from(list.children).forEach((row, i) => row.setAttribute("aria-selected", i === active));
        const row = list.children[active];
        input.setAttribute("aria-activedescendant", row.id);
        row.scrollIntoView({block: "nearest"});
    });
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, {passive: true});
})();
