#!/bin/bash
# Opens pages in Safari on an iPhone simulator and takes a screenshot of each.
#
#   ./run.sh <output dir> <pages file>
#
# Pages file: one "<label> <path>" per line (path + query on the server). The server is started
# with $SERVER_CMD (default: the static server.py), with the port and the log file as arguments.
# A page that POSTs a JSON line to the log (replica.html, Odoo pages through proxy.py) is
# screenshotted once that line arrived; it is opened again when it did not report within
# $PAGE_TIMEOUT s (default 60). openurl sometimes reports a timeout although Safari opened the page.
set -uo pipefail
OUT=$1
PAGES=$2
PORT=8000
LOG="$OUT/log.jsonl"
SERVER_CMD=${SERVER_CMD:-python3 server.py}
PAGE_TIMEOUT=${PAGE_TIMEOUT:-60}
mkdir -p "$OUT"
touch "$LOG"

# Runs a command with a time limit (macOS has no timeout(1)): a hanging simctl call then fails
# with exit code 124 instead of blocking the job.
limited() {
  local secs=$1; shift
  "$@" &
  local pid=$!
  ( sleep "$secs"; kill -9 "$pid" ) > /dev/null 2>&1 &
  local watcher=$!
  { wait "$pid"; } 2>/dev/null  # no "Killed" notice in the log
  local rc=$?
  { kill "$watcher"; wait "$watcher"; } 2>/dev/null  # no "Terminated" notice in the log
  [ $rc -eq 137 ] && return 124
  return $rc
}

$SERVER_CMD $PORT "$LOG" > "$OUT/server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 1 30); do
  curl -s -m 20 -o /dev/null "http://localhost:$PORT/" && break
  sleep 1
done

# Newest iOS runtime and the newest plain iPhone it supports
read -r RUNTIME DEVICE < <(xcrun simctl list -j runtimes | python3 -c '
import json, re, sys
rts = [r for r in json.load(sys.stdin)["runtimes"] if r["platform"] == "iOS" and r["isAvailable"]]
rt = max(rts, key=lambda r: [int(x) for x in r["version"].split(".")])
phones = [d for d in rt["supportedDeviceTypes"] if d["productFamily"] == "iPhone" and d["name"].startswith("iPhone")]
plain = [d for d in phones if re.fullmatch(r"iPhone \d+", d["name"])]
newest = max(plain, key=lambda d: int(d["name"].split()[1])) if plain else phones[-1]
print(rt["identifier"], newest["identifier"])
')
echo "runtime=$RUNTIME device=$DEVICE" | tee "$OUT/device.txt"
UDID=$(xcrun simctl create ios-test "$DEVICE" "$RUNTIME")
xcrun simctl boot "$UDID"
limited 600 xcrun simctl bootstatus "$UDID" -b > /dev/null || { echo "simulator did not boot"; exit 1; }
limited 60 xcrun simctl ui "$UDID" appearance light || true

# Right after booting, the simulator is still setting itself up and Safari may not open yet:
# open the server's /__warmup page until Safari calls /__ready, then go on with the real pages.
rm -f "$OUT/safari-ready"
for attempt in 1 2 3 4 5 6; do
  limited 120 xcrun simctl openurl "$UDID" "http://localhost:$PORT/__warmup" > /dev/null 2>> "$OUT/openurl.err"
  for _ in $(seq 1 30); do
    [ -f "$OUT/safari-ready" ] && break 2
    sleep 1
  done
done
if [ -f "$OUT/safari-ready" ]; then
  echo "Safari ready (warm-up attempt $attempt)"
else
  echo "Safari did not open the warm-up page"
fi
limited 60 xcrun simctl io "$UDID" screenshot "$OUT/00-warmup.png" > /dev/null 2>&1

i=1
while read -r label path; do
  [ -z "$label" ] && continue
  name=$(printf '%02d-%s' $i "$(echo "$label" | tr -c 'A-Za-z0-9.=-' '_')")
  for attempt in 1 2 3; do
    before=$(wc -l < "$LOG")
    # openurl can time out although Safari opens the page: the page's report decides
    limited 120 xcrun simctl openurl "$UDID" "http://localhost:$PORT$path" > /dev/null 2>> "$OUT/openurl.err" \
      || echo "$label: openurl did not confirm, waiting for the page's report (attempt $attempt)"
    for _ in $(seq 1 "$PAGE_TIMEOUT"); do
      [ "$(wc -l < "$LOG")" -gt "$before" ] && break 2
      sleep 1
    done
    echo "$label: no report within $PAGE_TIMEOUT s (attempt $attempt)"
  done
  sleep 1
  limited 60 xcrun simctl io "$UDID" screenshot "$OUT/$name.png" > /dev/null 2>&1 || echo "$label: screenshot failed"
  echo "$label: $name.png"
  i=$((i + 1))
done < "$PAGES"
sleep 2
limited 120 xcrun simctl shutdown "$UDID" || true
limited 120 xcrun simctl delete "$UDID" || true
