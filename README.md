# dcbo-ios-test

Screenshots of web pages in Safari on an iPhone simulator, on a GitHub macOS runner: for testing
layout bugs that only show on iOS, without an iPhone or a Mac. Results are committed back to the
repository by the workflow (`git pull` to get them).

## Static pages (`ios-safari.yml`)

- `pages.txt`: one `<label> <path>` per line, served from this repository by `server.py`
- Results in `results/latest/`: a screenshot per page, `log.jsonl` (what the pages measured), `run.log`
- Runs on every push to `main` (outside `results/` and the staging files), or by hand

`replica.html` is a replica of the Odoo 18 Documents view on a phone with the PDF preview in full
screen (dcbo_walbers_customization); see the comment at its top for `?v=` and `?n=`.
`pdfjs/` is the pdf.js 4.8.69 build shipped with Odoo 18 (Apache 2.0, see `pdfjs/LICENSE`).

## Odoo database (`ios-staging.yml`)

Opens PDFs of a real Odoo database in Documents, through `proxy.py`: it logs in as the test user
from the repository secrets `ODOO_URL`, `ODOO_LOGIN`, `ODOO_PASSWORD` (through the login form, so
no database name is needed), so Safari never has to, and adds `probe.js` to Odoo's pages (it reports what is on the screen once the PDF has loaded).
The test documents are the ones listed in `staging-documents.txt` (document ids, one per line, `#`
for comments; the proxy looks up their links at run time, so no links end up in this public
repository). With an empty list they are picked automatically: a PDF up to 4 MB, one in the folder
with the most documents and one in a small folder.

The screenshots show customer data, so the results are **encrypted** (`results/staging/latest.cms`,
for the key that belongs to `results-cert.pem`) and the document links are masked in the job log.
Decrypt with `./decrypt.sh` (key: `~/.config/dcbo-ios-test/key.pem`) into `results/staging/latest/`.

Runs on a push that changes `proxy.py`, `probe.js`, `run.sh`, the certificate or the workflow, or by
hand (Actions > iOS Safari on the Odoo staging database > Run workflow). `ODOO_URL` is the custom
address https://walberstest.odoo.com, which follows the staging build; the test user `ios-test`
has to be created again when a rebuild resets the staging database.

## Files

- `run.sh <output dir> <pages file>`: boots the newest iPhone simulator, opens each page in Safari,
  waits for its report (or `$PAGE_TIMEOUT` s) and takes a screenshot
- `server.py`: static server with `POST /log`; `proxy.py`: logged-in proxy to Odoo with `POST /__log`
- `check.py`: fails the job when a page did not report, a PDF did not load or had pdf.js errors, the
  preview header is not at the top, the edit buttons are hidden, or the server logged an exception
  (the results are committed anyway)

## Cancelled runs

A run that ends as "cancelled" with the annotation *"The job was not acquired by Runner of type
hosted even after multiple attempts"* never started: GitHub had no free macOS arm64 runner. Push
again or use Re-run jobs.
