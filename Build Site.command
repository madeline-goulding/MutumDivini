#!/bin/bash
# Double-click to rebuild the site from your Obsidian vault.
cd "$(dirname "$0")" || exit 1

# First run only: ask where the vault is
if [ ! -f .build_canvas.json ]; then
  echo "Drag your Obsidian vault folder into this window, then press Enter:"
  read -r VAULT
  VAULT=$(printf '%s' "$VAULT" | sed -e 's/\\//g' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e "s/^'//" -e "s/'$//" -e 's/^"//' -e 's/"$//')
  python3 build_canvas.py "$VAULT" || { echo; echo "That didn't work. Press Enter to close."; read -r; exit 1; }
else
  python3 build_canvas.py || { echo; echo "That didn't work. Press Enter to close."; read -r; exit 1; }
fi

# Open the site, then keep rebuilding whenever a note or the canvas changes
command -v open >/dev/null && open index.html
echo
echo "Site built and opened. Leave this window open and it rebuilds when you save in Obsidian"
echo "(refresh the browser to see changes). Close the window to stop."
python3 build_canvas.py --watch
