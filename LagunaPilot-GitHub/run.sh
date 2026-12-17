#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || ./setup.sh || exit 1
exec .venv/bin/python launch.py "$@"
