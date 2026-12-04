"""Checks a run's results; exits 1 (failing the job) when something is wrong.

    python3 check.py <output dir> <pages file>

Prints only labels and measurements (no URLs or document content), so it is safe for the public
job log. Checked: every page reported; for Odoo pages (proxy.py + probe.js): the PDF loaded without
pdf.js errors, the full-screen preview header is at the top of the screen and the pdf.js edit
buttons are shown; the server log has no exceptions.
"""
import json
import sys
from pathlib import Path

out, pages_file = Path(sys.argv[1]), Path(sys.argv[2])
labels = [line.split()[0] for line in pages_file.read_text().splitlines() if line.strip()]
log = out / "log.jsonl"
reports = [json.loads(line) for line in log.read_text().splitlines() if line.strip()] if log.exists() else []
problems = []

if len(reports) < len(labels):
    problems.append(f"{len(labels) - len(reports)} of {len(labels)} pages did not report")

for label, report in zip(labels, reports):
    if report.get("page") != "odoo":
        print(f"{label}: reported")
        continue
    pdf = report.get("pdf") or {}
    header = (report.get("rects") or {}).get("header")
    issues = []
    if report.get("timedOut"):
        issues.append(f"no PDF after {report.get('seconds')} s")
    if not pdf.get("documentLoaded"):
        issues.append(f"PDF not loaded ({pdf.get('loadingPercent')}%)")
    if pdf.get("errors"):
        issues.append(f"pdf.js errors: {pdf['errors']}")
    if pdf.get("editorButtonsHidden") is not False:
        issues.append("edit buttons hidden or missing")
    if report.get("fullscreenClass") and (not header or header[1] != 0):
        issues.append(f"preview header not at the top: {header}")
    status = "; ".join(issues) or "OK"
    print(f"{label}: {status} — {pdf.get('pages')} page(s) in {report.get('seconds')} s, "
          f"{report.get('documentsInList')} documents in the list (scrolls: {report.get('listScrolls')}), "
          f"preview in: {report.get('previewIn')} (body = 18.0.0.7.3)")
    if issues:
        problems.append(f"{label}: {status}")

if not (out / "safari-ready").exists():
    problems.append("Safari did not open the warm-up page")

server_log = out / "server.log"
if server_log.exists():
    text = server_log.read_text(errors="replace")
    if "Traceback" in text or "Exception occurred" in text:
        problems.append("server log has an exception (see server.log in the results)")
    if "did not answer" in text:
        problems.append("Odoo did not answer some requests (see server.log in the results)")

if problems:
    print("\nPROBLEMS:\n- " + "\n- ".join(problems))
    sys.exit(1)
print("\nAll checks passed")
