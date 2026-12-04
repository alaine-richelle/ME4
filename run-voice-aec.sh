#!/bin/sh
# Create a temporary PipeWire echo-cancel route for this voice session only.
set -eu
cd "$(dirname "$0")"
pactl=${ME4_PACTL:-pactl}
if ! command -v "$pactl" >/dev/null 2>&1; then
    printf '%s\n' 'pactl is required; install pulseaudio-utils or set ME4_PACTL. See SETUP.md.' >&2
    exit 1
fi
if "$pactl" list short sources | awk '{print $2}' | grep -Fxq me4_echo_source || \
   "$pactl" list short sinks | awk '{print $2}' | grep -Fxq me4_echo_sink; then
    printf '%s\n' 'ME4 echo devices already exist; stop the other session first.' >&2
    exit 1
fi
load_route() {
    set -- module-echo-cancel source_name=me4_echo_source sink_name=me4_echo_sink aec_method=webrtc
    if [ -n "${ME4_AEC_SOURCE_MASTER:-}" ]; then
        set -- "$@" "source_master=$ME4_AEC_SOURCE_MASTER"
    fi
    if [ -n "${ME4_AEC_SINK_MASTER:-}" ]; then
        set -- "$@" "sink_master=$ME4_AEC_SINK_MASTER"
    fi
    "$pactl" load-module "$@"
}
module_id=$(load_route) || {
    printf '%s\n' 'Could not create echo cancellation; check PipeWire, device names and SETUP.md.' >&2
    exit 1
}
case "$module_id" in *[!0-9]*|'') printf '%s\n' 'Unexpected module ID; check audio server.' >&2; exit 1;; esac
cleanup() { "$pactl" unload-module "$module_id" >/dev/null 2>&1 || printf '%s\n' 'Could not unload echo module; see SETUP.md.' >&2; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
printf '%s\n' 'Using temporary echo-cancelled input and output. Press Ctrl-C to stop.'
ME4_AEC_ACTIVE=1 ./run-voice.sh "$@"
