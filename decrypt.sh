#!/bin/bash
# Decrypts the staging results: ./decrypt.sh [key] [output dir]
set -euo pipefail
KEY=${1:-$HOME/.config/dcbo-ios-test/key.pem}
OUT=${2:-results/staging/latest}
rm -rf "$OUT" && mkdir -p "$OUT"
openssl cms -decrypt -binary -inform DER -in results/staging/latest.cms -inkey "$KEY" | tar xzf - -C "$OUT"
ls "$OUT"
