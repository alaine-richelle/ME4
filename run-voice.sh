#!/bin/sh
# Launch the Pi agent using trusted, user-owned configuration files.
set -eu
cd "$(dirname "$0")"
config_dir=${ME4_CONFIG_DIR:-"$HOME/.config/me4"}
if [ ! -r "$config_dir/credentials.env" ]; then
    printf '%s\n' 'Missing private credentials file; see SETUP.md.' >&2
    exit 1
fi
set -a
. "$config_dir/credentials.env"
if [ -r "$config_dir/settings.env" ]; then
    . "$config_dir/settings.env"
fi
set +a
if [ "${ME4_AEC_ACTIVE:-0}" = 1 ]; then
    # Both ends must use the same echo-cancel filter; physical-device overrides
    # from settings.env would otherwise bypass it.
    export ME4_INPUT_DEVICE=me4_echo_source ME4_OUTPUT_DEVICE=me4_echo_sink
fi
exec .venv/bin/me4 "$@" voice
