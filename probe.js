// Added to Odoo pages by proxy.py: once the Documents PDF preview has loaded (or after 120 s),
// POST what is on the screen to /__log.
(function () {
    if (window.top !== window) {
        return;
    }
    const start = Date.now();
    const LIMIT = 120000;
    // Errors and warnings of pdf.js in the preview iframe (hooked as soon as the iframe exists)
    const pdfErrors = [];
    let hooked = null;
    function hookIframe() {
        const w = document.querySelector(".o-FileViewer iframe")?.contentWindow;
        if (!w || w === hooked) return;
        try {
            for (const level of ["error", "warn"]) {
                const orig = w.console[level].bind(w.console);
                w.console[level] = (...args) => { pdfErrors.push(level + ": " + args.map(String).join(" ").slice(0, 300)); orig(...args); };
            }
            w.addEventListener("error", (e) => pdfErrors.push("error event: " + e.message));
            w.addEventListener("unhandledrejection", (e) => pdfErrors.push("rejection: " + String(e.reason).slice(0, 300)));
            hooked = w;
        } catch {}
    }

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
                loadingPercent: w?.PDFViewerApplication?.loadingBar?.percent ?? null,
                documentLoaded: Boolean(w?.PDFViewerApplication?.pdfDocument),
                errors: pdfErrors.slice(0, 10),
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
            // 18.0.0.7.3 moves the full-screen preview to <body>; up to 7.2 it stays inside the list
            previewIn: (() => { const el = document.querySelector(".o_wc_fullscreen");
                return el ? (el.parentElement === document.body ? "body" : "list") : null; })(),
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
        hookIframe();
        if (pdfApp()?.pagesCount) {
            setTimeout(() => report(false), 4000);
        } else if (Date.now() - start > LIMIT) {
            report(true);
        } else {
            setTimeout(tick, 1000);
        }
    }
    window.addEventListener("load", tick);
})();
