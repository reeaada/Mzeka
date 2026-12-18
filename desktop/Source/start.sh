#!/usr/bin/env bash
# Mzeka Desktop. Run as the signed-in desktop user.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
root="$PWD"
if (( EUID == 0 )); then
    echo "Open Mzeka as your normal user. Only the system package manager needs administrator access." >&2
    exit 1
fi
version=0.0.23
data="${XDG_DATA_HOME:-$HOME/.local/share}/mzeka-desktop"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/mzeka-desktop"
envdir="$data/runtime-$version"
log="$cache/setup.log"
mkdir -p "$cache" "$data"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
unset PYTHONHOME PYTHONPATH QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH
gui=false
if [[ ! -t 1 && -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v zenity >/dev/null; then gui=true; fi
error_message() {
    printf '%s\n' "$1" >&2
    if $gui; then zenity --error --title="Mzeka Desktop" --no-markup --text="$1" || true; fi
    exit 1
}

setup() {
    if python3 -c 'import sys; sys.exit(not (3,11) <= sys.version_info[:2] <= (3,14))'; then
        python3 -m venv "$envdir"
    else
        # Mint 21 ships Python 3.10. Leave the system interpreter untouched.
        python3 -m venv "$data/bootstrap"
        "$data/bootstrap/bin/python" -m pip install --only-binary=:all: uv
        "$data/bootstrap/bin/uv" venv --allow-existing --seed --python 3.12 "$envdir"
    fi
    "$envdir/bin/python" -m pip install --upgrade pip
    "$envdir/bin/python" -m pip install --prefer-binary -r "$root/requirements.txt"
    "$envdir/bin/python" -m pip check
    PATH="$envdir/bin:$PATH" "$envdir/bin/python" -B -c '
import sys
from app import core, window
import mutagen, yt_dlp, yt_dlp_ejs
assert core.ffmpeg_exe(), "Missing FFmpeg"
assert core.js_runtimes(), "Missing JavaScript runtime"
print("Mzeka",core.APP_VERSION,"is ready.")
'
    "$envdir/bin/node" --version
    touch "$envdir/.ready"
}
if [[ ! -f "$envdir/.ready" || ! -x "$envdir/bin/python" ]]; then
    exec 9>"$data/setup.lock"
    flock -n 9 || error_message "Mzeka setup is already running. Please wait for it to finish."
    echo "Preparing Mzeka Desktop. The first run needs internet access and may take several minutes."
    progress_pid=""
    if $gui; then
        zenity --progress --pulsate --no-cancel --auto-close --title="Mzeka Desktop" \
            --text="Installing the player for your account. Keep your internet connection active." \
            < <(while true; do echo 30; sleep 2; done) 2>/dev/null &
        progress_pid=$!
    fi
    set +e
    (set -e; setup) >"$log" 2>&1
    rc=$?
    set -e
    if [[ -n "$progress_pid" ]]; then
        kill "$progress_pid" 2>/dev/null || true
        wait "$progress_pid" 2>/dev/null || true
    fi
    flock -u 9
    exec 9>&-
    if (( rc != 0 )); then
        tail -n 12 "$log" >&2
        error_message "Setup could not finish. Check your connection and free space, then reopen Mzeka. Details in $log"
    fi
fi
if [[ "${1:-}" == --prepare ]]; then exit 0; fi
export PATH="$envdir/bin:$PATH"
if $gui; then
    "$envdir/bin/python" -B "$root/main.py" >"$cache/player.log" 2>&1 || error_message "Mzeka couldn't start. See $cache/player.log"
else
    exec "$envdir/bin/python" -B "$root/main.py"
fi
