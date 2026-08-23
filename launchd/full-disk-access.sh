#!/usr/bin/env bash
# Grant the assistant permission to read iMessage and WhatsApp notifications.
#
# Both live in databases macOS keeps behind Full Disk Access, and that is the
# one permission that cannot be asked for from code -- it has to be dragged in
# by hand, once. This script only opens the right pane and says what to drag.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/.venv/bin/python"

cat <<TEXT

Full Disk Access dena hai taaki assistant message padh sake.

  1. System Settings khul raha hai -- Privacy & Security > Full Disk Access
  2. '+' dabao
  3. Cmd+Shift+G dabao aur ye path paste karo:

       $PYTHON

  4. Toggle on karo
  5. Phir: $ROOT/launchd/restart.sh

TEXT

open "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles" 2>/dev/null || true
printf '%s' "$PYTHON" | pbcopy 2>/dev/null && echo "(path clipboard pe copy ho gaya hai)"
