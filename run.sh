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
WARMUP=${WARMUP:-/pdfjs/web/viewer.html?file=%2Fpdfjs%2Fweb%2Fcompressed.tracemonkey-pldi-09.pdf}
PAGE_TIMEOUT=${PAGE_TIMEOUT:-60}
mkdir -p "$OUT"
touch "$LOG"

$SERVER_CMD $PORT "$LOG" > "$OUT/server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 1 30); do
  curl -s -o /dev/null "http://localhost:$PORT/" && break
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
xcrun simctl bootstatus "$UDID" -b > /dev/null
xcrun simctl ui "$UDID" appearance light || true

# The first Safari start is slow, and openurl then times out: start Safari on its own first,
# then open the warm-up page (retried, it only has to show up once)
xcrun simctl launch "$UDID" com.apple.mobilesafari > /dev/null
sleep 20
for attempt in 1 2 3; do
  xcrun simctl openurl "$UDID" "http://localhost:$PORT$WARMUP" 2> "$OUT/openurl-warmup.err" && break
  echo "warm-up: openurl timed out (attempt $attempt)"
  sleep 10
done
sleep 15
xcrun simctl io "$UDID" screenshot "$OUT/00-warmup.png" > /dev/null 2>&1

i=1
while read -r label path; do
  [ -z "$label" ] && continue
  name=$(printf '%02d-%s' $i "$(echo "$label" | tr -c 'A-Za-z0-9.=-' '_')")
  for attempt in 1 2 3; do
    before=$(wc -l < "$LOG")
    # openurl can time out although Safari opens the page: the page's report decides
    xcrun simctl openurl "$UDID" "http://localhost:$PORT$path" > /dev/null 2>> "$OUT/openurl.err" \
      || echo "$label: openurl timed out, waiting for the page's report (attempt $attempt)"
    for _ in $(seq 1 "$PAGE_TIMEOUT"); do
      [ "$(wc -l < "$LOG")" -gt "$before" ] && break 2
      sleep 1
    done
    echo "$label: no report within $PAGE_TIMEOUT s (attempt $attempt)"
  done
  sleep 1
  xcrun simctl io "$UDID" screenshot "$OUT/$name.png" > /dev/null 2>&1
  echo "$label: $name.png"
  i=$((i + 1))
done < "$PAGES"
sleep 2
xcrun simctl shutdown "$UDID" || true
xcrun simctl delete "$UDID" || true
