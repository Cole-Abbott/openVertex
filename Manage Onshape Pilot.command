#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
  command -v uv >/dev/null || { print 'Install uv first from https://docs.astral.sh/uv/'; exit 1; }
  uv sync --frozen --no-dev
fi
function onshape_pilot_cli() {
  .venv/bin/python -I -m onshape_jamcp.desktop "$@"
}
print 'Onshape CAD pilot • private OAuth • calls count toward quota'
print '1  Connect private OAuth application'
print 'F  Full access across documents until revoked (default profile)'
print '2  Approve a Part Studio for reading'
print '3  Approve edits and a document checkpoint'
print '4  Show current grant and local request count'
print '5  Revoke local grant'
print '6  Sign out locally'
print '7  Register onshape-pilot in Codex'
print '8  Remove onshape-pilot from Codex'
read -r 'action?Choose one or press Return to cancel > '
case "$action" in
  1) onshape_pilot_cli login || print 'Login did not complete. Keep the error above, without any keys or URLs.' ;;
  F|f)
    print 'All tools, including raw API, file transfers and deletion where permitted. No local cap, expiry or automatic checkpoint.'
    read -r 'confirm?Type FULL to approve > '
    [[ "$confirm" == FULL ]] || exit 0
    onshape_pilot_cli full
    print 'Restart the MCP connection.' ;;
  2|3)
    read -r 'target?Part Studio workspace URL > '
    read -r 'cap?Maximum REST attempts [25] > '
    read -r 'hours?Expires after hours [2] > '
    flags=()
    if [[ "$action" == 3 ]]; then
      print 'Edits can change geometry. Each editing process creates a version of the entire workspace before its first write.'
      read -r 'confirm?Type EDIT to approve > '
      [[ "$confirm" == EDIT ]] || exit 0
      flags+=(--edit)
    fi
    onshape_pilot_cli grant "$target" --calls "${cap:-25}" --hours "${hours:-2}" "${flags[@]}"
    print 'Restart the pilot MCP connection after changing the grant.' ;;
  4) onshape_pilot_cli status ;;
  5) onshape_pilot_cli revoke ;;
  6) onshape_pilot_cli logout ;;
  7)
    if codex mcp get onshape-pilot >/dev/null 2>&1; then
      print 'Already registered. No changes made.'
    else
      codex mcp add onshape-pilot -- "$PWD/.venv/bin/python" -I -m onshape_jamcp.desktop serve
    fi ;;
  8) codex mcp remove onshape-pilot ;;
  *) exit 0 ;;
esac
read -r '?Press Return to close. '
