#!/usr/bin/env bash
# SonicVitals: start everything in one run.
#   1. checks Python and the packages the backend needs
#   2. checks the Wi-Fi band (the ESP32-S3 node only joins 2.4 GHz networks)
#   3. finds the node on the network (TCP 3333) and points the backend at it
#   4. stops an older SonicVitals backend/dashboard (never anything else, never port 3000)
#   5. starts the backend (port 5001, logs in data/server.log) and the dashboard (port 3001)
#   6. waits until both answer, reports the node / camera / microphone status and opens the browser
# Ctrl+C stops both.
#
# Usage: ./start_all.sh [--webcam] [--no-browser] [--node-wait SECONDS]
#   --webcam       use the laptop webcam as the camera (the node's microphone is still used if it is online)
#   --no-browser   do not open the dashboard in the browser
#   --node-wait N  seconds to keep looking for the node before starting anyway (default 30)

set -u
cd "$(dirname "$0")" || exit 1

BACKEND_PORT=5001
FRONTEND_PORT=3001
NODE_PORT=3333
PY="${PYTHON:-python3}"
USE_WEBCAM=0
OPEN_BROWSER=1
NODE_WAIT=30

while [ $# -gt 0 ]; do
    case "$1" in
        --webcam) USE_WEBCAM=1 ;;
        --no-browser) OPEN_BROWSER=0 ;;
        --node-wait) shift; NODE_WAIT="${1:-30}" ;;
        -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $1 (see --help)"; exit 1 ;;
    esac
    shift
done

ok()   { printf '  \033[32m[ok]\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m[!!]\033[0m %s\n' "$*"; }
fail() { printf '  \033[31m[xx]\033[0m %s\n' "$*"; exit 1; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }
json() { "$PY" -c "import json,sys; d=json.load(sys.stdin); print($1)" 2>/dev/null; }

echo "============================================================"
echo " SonicVitals: starting backend, dashboard and hardware link"
echo "============================================================"

# ---------------------------------------------------------------- 1. Python
step "1. Python environment"
command -v "$PY" >/dev/null 2>&1 || fail "python3 not found (set PYTHON=/path/to/python3)"
ok "$("$PY" --version 2>&1) at $(command -v "$PY")"
if ! "$PY" -c "import flask, flask_cors, cv2, numpy, scipy, serial" 2>/dev/null; then
    fail "missing packages. Install them with:  $PY -m pip install flask flask-cors opencv-python numpy scipy pyserial"
fi
ok "flask, opencv, numpy, scipy, pyserial"
"$PY" -c "import torch" 2>/dev/null && ok "torch (deep rPPG models)" || warn "torch missing: deep models (TS-CAN, PhysNet, EfficientPhys) will be skipped"
"$PY" -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('mediapipe') is None)" \
    && ok "mediapipe (blinks, head pose)" || warn "mediapipe missing: blink rate and head pose will be unavailable"
mkdir -p data/sessions
ok "recordings go to data/sessions"

# ---------------------------------------------------------------- 2. stop older SonicVitals servers
step "2. Old SonicVitals processes"
stop_port() {   # stop_port PORT PATTERN: stop the listener on PORT only if its command contains PATTERN
    local pids pid cmd
    pids=$(lsof -ti "tcp:$1" -sTCP:LISTEN 2>/dev/null)
    [ -z "$pids" ] && { ok "port $1 free"; return 0; }
    for pid in $pids; do
        cmd=$(ps -o command= -p "$pid" 2>/dev/null)
        case "$cmd" in
            *"$2"*) kill "$pid" 2>/dev/null; sleep 1; kill -0 "$pid" 2>/dev/null && kill -9 "$pid" 2>/dev/null
                    ok "stopped the previous $2 (PID $pid)" ;;
            *) fail "port $1 is used by another program (PID $pid: ${cmd:0:80}). Close it and run again." ;;
        esac
    done
}
stop_port "$BACKEND_PORT" "usb_streamer.py"
stop_port "$FRONTEND_PORT" "serve_frontend.py"

# ---------------------------------------------------------------- 3. hardware: Wi-Fi band and node
step "3. ESP32-S3 node"
if [[ "$OSTYPE" == darwin* ]]; then
    channel=$(system_profiler SPAirPortDataType 2>/dev/null | awk '/Current Network Information:/{f=1} f && /Channel:/{print; exit}')
    case "$channel" in
        *2GHz*) ok "Mac is on 2.4 GHz Wi-Fi (${channel#*Channel: })" ;;
        *5GHz*|*6GHz*) warn "Mac is on 5 GHz Wi-Fi (${channel#*Channel: }). The node only joins 2.4 GHz:"
                       warn "turn on 'Maximize Compatibility' on the phone hotspot, or join the node's own network SonicVitals-Node" ;;
        *) warn "Mac is not on Wi-Fi (or the band could not be read)" ;;
    esac
fi
ls /dev/cu.usbserial* /dev/cu.wchusbserial* >/dev/null 2>&1 && ok "USB cable detected (power only: the serial port is not opened, it would reset the board)"

probe() { nc -z -G 1 "$1" "$NODE_PORT" >/dev/null 2>&1; }
find_node() {   # probe every address of the Mac's own subnet in parallel (about 1 s); this also covers
    local ip mask last bits first count i   # the node's own network (192.168.4.x) when the Mac joins it
    ip=$(ipconfig getifaddr en0 2>/dev/null)
    [ -z "$ip" ] && return 1
    mask=$(ipconfig getoption en0 subnet_mask 2>/dev/null)
    last=${mask##*.}
    case "$mask" in 255.255.255.*) ;; *) last=0 ;; esac   # larger networks: scan the /24 around the Mac
    count=$((256 - last))
    first=$(( ${ip##*.} & last ))
    for i in $(seq $((first + 1)) $((first + count - 2))); do
        [ "${ip%.*}.$i" = "$ip" ] && continue
        ( probe "${ip%.*}.$i" && echo "${ip%.*}.$i" ) &
    done | head -n 1
}

NODE=""
deadline=$((SECONDS + NODE_WAIT))
printf '  searching for the node on TCP %s' "$NODE_PORT"
while [ -z "$NODE" ] && [ $SECONDS -lt $deadline ]; do
    NODE=$(find_node)
    [ -z "$NODE" ] && { printf '.'; sleep 2; }
done
echo
if [ -n "$NODE" ]; then
    ok "node found at $NODE"
    export SONICVITALS_HOSTS="$NODE,sonicvitals.local,192.168.4.1"
else
    warn "node not found after ${NODE_WAIT}s: check it is powered and on the same 2.4 GHz network."
    warn "the backend keeps searching in the background; you can also use the laptop webcam (--webcam or the camera button)"
fi

# ---------------------------------------------------------------- 4. start backend and dashboard
step "4. Starting services"
cleanup() {
    trap - INT TERM EXIT
    echo
    echo "Stopping SonicVitals..."
    [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null
    [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null
    wait 2>/dev/null
    echo "Stopped."
    exit 0
}
trap cleanup INT TERM EXIT

export SONICVITALS_LINK=wifi
export SONICVITALS_WEBCAM="$USE_WEBCAM"
echo "---- $(date '+%Y-%m-%d %H:%M:%S') start_all.sh ----" >> data/server.log
"$PY" backend/usb_streamer.py >> data/server.log 2>&1 &
BACKEND_PID=$!
"$PY" scripts/serve_frontend.py "$FRONTEND_PORT" > data/frontend.log 2>&1 &
FRONTEND_PID=$!

printf '  waiting for the backend (loads the models, up to 90 s)'
for _ in $(seq 1 90); do
    kill -0 "$BACKEND_PID" 2>/dev/null || { echo; tail -n 20 data/server.log; fail "backend stopped while starting (log above, full log in data/server.log)"; }
    curl -sf "http://localhost:$BACKEND_PORT/api/device" >/dev/null && break
    printf '.'; sleep 1
done
echo
curl -sf "http://localhost:$BACKEND_PORT/api/device" >/dev/null || fail "backend did not answer on port $BACKEND_PORT (see data/server.log)"
ok "backend   http://localhost:$BACKEND_PORT  (PID $BACKEND_PID, log data/server.log)"
curl -sf "http://localhost:$FRONTEND_PORT/" >/dev/null || fail "dashboard did not start on port $FRONTEND_PORT (see data/frontend.log)"
ok "dashboard http://localhost:$FRONTEND_PORT  (PID $FRONTEND_PID)"

if [ "$USE_WEBCAM" = 1 ]; then
    curl -sf -X POST -H 'Content-Type: application/json' -d '{"camera":"webcam"}' \
        "http://localhost:$BACKEND_PORT/api/camera" >/dev/null && ok "camera: laptop webcam"
fi

# ---------------------------------------------------------------- 5. live status
step "5. Live status"
connected=""
for _ in $(seq 1 20); do
    dev=$(curl -sf "http://localhost:$BACKEND_PORT/api/device")
    connected=$(echo "$dev" | json "d.get('connected')")
    [ "$connected" = "True" ] && break
    sleep 1
done
dev=$(curl -sf "http://localhost:$BACKEND_PORT/api/device")
if [ "$connected" = "True" ]; then
    ok "node connected: $(echo "$dev" | json "f\"{d.get('transport')} {d.get('port')}, firmware {d.get('firmware')}\"")"
else
    warn "node not connected yet (the backend keeps retrying)"
fi
sleep 3
dev=$(curl -sf "http://localhost:$BACKEND_PORT/api/device")
ok "video source: $(echo "$dev" | json "d.get('video_source')"), $(echo "$dev" | json "d.get('host_fps')") fps"
blocks=$(echo "$dev" | json "d.get('audio_blocks_received') or 0")
[ "${blocks:-0}" != "0" ] && ok "microphone streaming ($blocks audio blocks received)" \
                          || warn "no microphone audio yet (needs the node online with the mic wired)"

if [ "$OPEN_BROWSER" = 1 ]; then
    open "http://localhost:$FRONTEND_PORT" 2>/dev/null || xdg-open "http://localhost:$FRONTEND_PORT" 2>/dev/null
fi

echo
echo "============================================================"
echo " SonicVitals is running"
echo "   Dashboard : http://localhost:$FRONTEND_PORT"
echo "   API       : http://localhost:$BACKEND_PORT/api/vitals"
echo "   Logs      : data/server.log, data/frontend.log"
echo " Press Ctrl+C to stop everything."
echo "============================================================"
wait "$BACKEND_PID"
echo "Backend exited; last lines of data/server.log:"
tail -n 15 data/server.log
