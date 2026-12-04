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
exec .venv/bin/me4 "$@" voice
