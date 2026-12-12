#!/bin/bash
# Fails (exit 1) if anything key-like or account-identifying is in the files about to be committed.
cd "$(dirname "$0")/.."
FILES=$(git ls-files -co --exclude-standard)
PAT='mko_tkn_[A-Za-z0-9]|Bearer [A-Za-z0-9._-]{16,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|xox[bp]-|AIza[0-9A-Za-z_-]{30,}'
# account identifiers to block live in a local, uncommitted file (one regex alternation per line)
ACCT=$( [ -f scripts/.scan-local ] && paste -sd'|' scripts/.scan-local || echo 'a^' )
hits=0
for f in $FILES; do
  [ -f "$f" ] || continue
  case "$f" in *.png|*.jpg|*.mp4|*.pdf|*.zip) continue;; esac
  if grep -nEI "$PAT" "$f" >/dev/null 2>&1; then echo "KEY-LIKE: $f"; grep -nEIo "$PAT" "$f" | head -3; hits=1; fi
  if grep -nEI "$ACCT" "$f" >/dev/null 2>&1; then echo "ACCOUNT-ID: $f"; grep -nEIo "$ACCT" "$f" | head -3; hits=1; fi
  if grep -nEIo "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}" "$f" | grep -vE "noreply|example\.(com|io)|@users\.noreply|z@z\.io|a\.b@example|someone@example" >/dev/null 2>&1; then
    echo "EMAIL: $f"; grep -nEIo "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}" "$f" | grep -vE "noreply|example\.(com|io)" | head -3; hits=1; fi
done
# binary docs: scan extracted text of PDFs if pdftotext exists
for f in $(echo "$FILES" | grep -E '\.pdf$'); do command -v pdftotext >/dev/null && pdftotext "$f" - 2>/dev/null | grep -nEI "$PAT|$ACCT" && { echo "IN PDF: $f"; hits=1; }; done
[ $hits = 0 ] && echo "secret scan: clean ($(echo "$FILES" | wc -l) files)" || { echo "secret scan: FAILED"; exit 1; }
