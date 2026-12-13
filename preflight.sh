#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec "${ER2_PYTHON:-.venv/bin/python}" -m pytest -ra "$@" tests
