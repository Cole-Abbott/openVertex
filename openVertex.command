#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
  if ! command -v uv >/dev/null; then
    print 'Install uv from https://docs.astral.sh/uv/ and reopen openVertex.'
    read -r '?Press Return to close. '
    exit 1
  fi
  uv sync --frozen --no-dev --managed-python --python 3.12
fi
.venv/bin/python -I -m onshape_jamcp.setup_ui || {
  print 'Setup could not start. You can also use Manage Onshape Pilot.command.'
  read -r '?Press Return to close. '
  exit 1
}
