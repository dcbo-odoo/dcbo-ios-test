// Added to Odoo pages by proxy.py: once the Documents PDF preview has loaded (or after 60 s),
// POST what is on the screen to /__log.
(function () {
    if (window.top !== window) {
        return;
    }
    const start = Date.now();

    function describe(el) {
        if (!el) return null;
        return el.tagName.toLowerCase() + (el.className && typeof el.className === "string"
            ? "." + el.className.trim().split(/\s+/).slice(0, 4).join(".") : "");
    }
    function rect(sel) {
        const el = document.querySelector(sel);
        if (!el) return null;
        const r = el.getBoundingClientRect();
        return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)];
    }
    function pdfApp() {
        try {
            return document.querySelector(".o-FileViewer iframe")?.contentWindow?.PDFViewerApplication || null;
        } catch {
            return null;
        }
    }
    function report(timedOut) {
        const iframe = document.querySelector(".o-FileViewer iframe");
        let pdf = {};
        try {
            const w = iframe?.contentWindow, d = iframe?.contentDocument;
            pdf = {
                app: Boolean(w?.PDFViewerApplication),
                pages: w?.PDFViewerApplication?.pagesCount ?? null,
                abortSignalAny: typeof w?.AbortSignal?.any,
                editorButtonsHidden: d?.getElementById("editorModeButtons")?.classList.contains("hidden") ?? null,
                toolbarRect: (() => { const r = d?.getElementById("toolbarContainer")?.getBoundingClientRect(); return r && [Math.round(r.top), Math.round(r.height)]; })(),
            };
        } catch (e) {
            pdf = { error: String(e) };
        }
        const renderer = document.querySelector(".o_documents_view");
        const hits = {};
        for (const y of [10, 30, 60, 100, 140, 200, 400]) {
            hits[y] = describe(document.elementFromPoint(window.innerWidth / 2, y));
        }
        const data = {
            page: "odoo", timedOut, seconds: Math.round((Date.now() - start) / 1000),
            ua: navigator.userAgent, viewport: [window.innerWidth, window.innerHeight],
            bodyClasses: document.body.className,
            fullscreenClass: Boolean(document.querySelector(".o_wc_fullscreen")),
            documentsInList: document.querySelectorAll(".o_documents_view .o_kanban_record, .o_documents_view .o_data_row").length,
            listScrolls: renderer ? renderer.scrollHeight > renderer.clientHeight : null,
            rects: { fullscreen: rect(".o_wc_fullscreen"), header: rect(".o-FileViewer-header"),
                     iframe: rect(".o-FileViewer iframe"), navbar: rect(".o_main_navbar"),
                     controlPanel: rect(".o_control_panel"), list: rect(".o_documents_view") },
            elementFromPoint: hits, pdf,
        };
        fetch("/__log", { method: "POST", body: JSON.stringify(data) });
    }
    function tick() {
        if (pdfApp()?.pagesCount) {
            setTimeout(() => report(false), 4000);
        } else if (Date.now() - start > 60000) {
            report(true);
        } else {
            setTimeout(tick, 1000);
        }
    }
    window.addEventListener("load", tick);
})();
