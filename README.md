# dcbo-ios-test

Screenshots of web pages in Safari on an iPhone simulator, on a GitHub macOS runner: for testing
layout bugs that only show on iOS, without an iPhone or a Mac.

- `pages.txt`: the pages to open, one per line (path + query, served from this repository)
- `run.sh`: starts the server, boots the newest iPhone simulator, opens each page in Safari and
  takes a screenshot
- `server.py`: static server; pages can `POST /log` a JSON line with what they measured. A page
  that posts `{"page": "<path + query as in pages.txt>", ...}` is screenshotted as soon as it has
  reported (and opened again if it doesn't within 45 s); other pages get 15 s
- Results: the workflow commits them to `results/latest/` (screenshots, `log.jsonl`, `run.log`)

Every push to `main` (outside `results/`) runs the workflow; it can also be started by hand.

## replica.html

Replica of the Odoo 18 Documents view on a phone with the PDF preview in full screen
(dcbo_walbers_customization), to test fixes for the preview being cut off on iOS. See the comment at
the top of the file for the variants (`?v=`).

`pdfjs/` is the pdf.js 4.8.69 build shipped with Odoo 18 (Apache 2.0, see `pdfjs/LICENSE`).
