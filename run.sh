#!/bin/bash
# Opens each test page in Safari on an iPhone simulator and takes a screenshot.
# Usage: ./run.sh <output dir> <page>... (page = path + query, e.g. "replica.html?v=1")
set -uo pipefail
OUT=$1; shift
mkdir -p "$OUT"
PORT=8000

python3 server.py $PORT "$OUT/log.jsonl" > "$OUT/server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT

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

# First Safari start is slow: warm it up
xcrun simctl openurl "$UDID" "http://localhost:$PORT/pdfjs/web/viewer.html?file=%2Fpdfjs%2Fweb%2Fcompressed.tracemonkey-pldi-09.pdf"
sleep 30
xcrun simctl io "$UDID" screenshot "$OUT/00-pdfjs-standalone.png"

i=1
for page in "$@"; do
  name=$(printf '%02d-%s' $i "$(echo "$page" | tr -c 'A-Za-z0-9.=-' '_')")
  # A page that POSTs {"page": "<path + query>", ...} to /log counts as done once that line is in
  # the log; other pages get a fixed 15 s. openurl sometimes reports a timeout although Safari
  # opens the page: only open it again when the page did not report within 45 s.
  marker="\"page\":\"$page\""
  for attempt in 1 2 3; do
    xcrun simctl openurl "$UDID" "http://localhost:$PORT/$page" || echo "openurl reported an error for $page (attempt $attempt)"
    if ! grep -qF '"/log"' "${page%%\?*}" 2>/dev/null; then
      sleep 15
      break
    fi
    for _ in $(seq 1 45); do
      grep -qF "$marker" "$OUT/log.jsonl" 2>/dev/null && break 2
      sleep 1
    done
    echo "no report from $page within 45 s (attempt $attempt)"
  done
  sleep 1
  xcrun simctl io "$UDID" screenshot "$OUT/$name.png"
  i=$((i + 1))
done
sleep 2
xcrun simctl shutdown "$UDID" || true
xcrun simctl delete "$UDID" || true
