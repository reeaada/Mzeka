#!/usr/bin/env bash
# Convenience installer for the extracted Mint ZIP. No system-wide Python changes.
set -euo pipefail
cd -- "$(dirname -- "$0")"
if (( EUID == 0 )); then echo "Run bash install.sh without sudo." >&2; exit 1; fi
if [[ "$(uname -s)" != Linux ]]; then echo "This installer is for Linux Mint." >&2; exit 1; fi
deps=(python3 python3-venv ffmpeg libxcb-cursor0 libxcb-xinerama0 libxkbcommon-x11-0 libgl1 libegl1 libpulse0 libdbus-1-3 libfontconfig1 libx11-xcb1 libxcb-icccm4 libxcb-keysyms1 libxcb-randr0 libxcb-shape0 libxcb-xfixes0 libxcb-image0 libxcb-render-util0 libxcb-sync1 libxcb-xkb1 libsm6 zenity util-linux)
missing=()
for dep in "${deps[@]}"; do
    if ! dpkg-query -W -f='${Status}' "$dep" 2>/dev/null | grep -q 'ok installed'; then missing+=("$dep"); fi
done
if (( ${#missing[@]} )); then
    echo "Mint packages needed: ${missing[*]}"
    read -rp "Install these with the system package manager? [y/N] " answer
    if [[ "$answer" != y && "$answer" != Y ]]; then echo "Setup stopped. You can run it again later."; exit 1; fi
    sudo apt-get update
    sudo apt-get install "${missing[@]}"
fi
data="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$data/mzeka-desktop/mint-0.0.23"
mkdir -p "$dest/app/assets" "$dest/app/fonts" "$data/applications"
cp -f main.py requirements.txt start.sh Guide.md README.md "$dest/"
cp -f app/*.py "$dest/app/"
cp -f app/assets/*.png app/assets/*.jpg "$dest/app/assets/"
cp -f app/fonts/*.otf app/fonts/LICENSE.txt "$dest/app/fonts/"
bash "$dest/start.sh" --prepare
python3 - "$dest" "$data/applications/mzeka-desktop.desktop" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
def quote(value):
    s=str(value).replace('%','%%')
    for ch in ('\\','"','$',chr(96)):
        s=s.replace(ch,'\\'+ch)
    return '"'+s.replace('\\','\\\\')+'"'
if any(ch in str(root) for ch in '\n\r'):
    raise SystemExit("Cannot create a shortcut with a newline in the path.")
Path(sys.argv[2]).write_text('[Desktop Entry]\nType=Application\nName=Mzeka\nComment=Play music and manage playlists\nExec=/bin/bash '+quote(root/'start.sh')+'\nIcon='+str(root/'app/assets/app_icon.png')+'\nCategories=AudioVideo;Audio;Player;\nTerminal=false\nStartupWMClass=Mzeka\n',encoding='utf8')
PY
echo "Mzeka Desktop is ready. Find Mzeka in the application menu."
