#!/usr/bin/env bash
# Host-only PreToolUse gate for the permission-bypass launchers (cca, gra, aga, toa).
# Inside a dot sandbox the microVM is the boundary, so this allows the call.
# Registered for Claude by dotcli.ai.claude, for Grok by dotfiles.json, for
# Antigravity by dotcli.ai.antigravity, and for Topsoil by dotcli.ai.topsoil.
# Prints a decision either way: Antigravity requires one, and exit 2 is the deny
# for Claude, Grok and Topsoil.
#
# Blocks, on the host only: reading SSH keys, AWS credentials, 1Password agent
# config or a netrc; writing the live ~/.dotfiles checkout (agent-files is the
# private overlay those commands are allowed to touch); merging a request;
# force-pushing the default branch.

# Claude Code rejects a top-level "allow" (only approve|block) and shows a deny
# only from stderr; Grok and Antigravity take the top-level decision.
allow() {
    if [ -n "${CLAUDECODE:-}" ]; then
        printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow"}}'
    else
        printf '%s\n' '{"decision":"allow"}'
    fi
    exit 0
}

[ -f /etc/sandbox-persistent.sh ] && allow

payload=$(cat 2>/dev/null || true)
command -v jq >/dev/null 2>&1 || allow

file=$(jq -r '.tool_input.file_path // .tool_input.path // .toolInput.file_path // .toolInput.path // ""' <<<"$payload" 2>/dev/null)
home=${HOME%/}
# Case patterns expand a leading ~, so a literal ~/ path would miss the checks.
# shellcheck disable=SC2088 # matching a literal tilde the harness sent
case $file in
    "~/"*) file="$home/${file#"~/"}" ;;
esac
# Join command and args when a payload sends them apart, so the checks
# below see one command line.
cmd=$(jq -r '
  def joined:
    (.command // "") as $c
    | if (.args | type) == "array" then
        (([$c] + [.args[] | tostring]) | map(select(length > 0)) | join(" "))
      else $c end;
  ((.tool_input // {}) | joined) as $in
  | if $in != "" then $in else ((.toolInput // {}) | joined) end
' <<<"$payload" 2>/dev/null)

deny() {
    jq -n --arg r "$1" '{decision: "deny", reason: $r}'
    printf '%s\n' "$1" >&2
    exit 2
}

case $file in
    "$home"/.ssh | "$home"/.ssh/* | ~/.ssh | ~/.ssh/* | \
        "$home"/.aws | "$home"/.aws/* | ~/.aws | ~/.aws/* | \
        "$home"/.config/op | "$home"/.config/op/* | ~/.config/op | ~/.config/op/* | \
        "$home"/.netrc | ~/.netrc)
        deny "That file is a credential. Read it only when the user asks for this file."
        ;;
    "$home"/.dotfiles/agent-files | "$home"/.dotfiles/agent-files/* | \
        ~/.dotfiles/agent-files | ~/.dotfiles/agent-files/*) ;;
    "$home"/.dotfiles | "$home"/.dotfiles/* | ~/.dotfiles | ~/.dotfiles/*)
        deny "The live ~/.dotfiles checkout is not where work lands. Use a worktree."
        ;;
esac

case $cmd in
    *~/.ssh* | *"$home"/.ssh* | *~/.aws* | *"$home"/.aws* | \
        *~/.config/op* | *"$home"/.config/op* | *~/.netrc* | *"$home"/.netrc*)
        deny "That command reads a credential. Run it only when the user asks for that file."
        ;;
esac

case $cmd in
    *~/.dotfiles/agent-files* | *"$home"/.dotfiles/agent-files*) ;;
    *~/.dotfiles* | *"$home"/.dotfiles*)
        deny "The live ~/.dotfiles checkout is not where work lands. Use a worktree."
        ;;
esac

case $cmd in
    *'gh pr merge'* | *'gt pr merge'* | *'glab mr merge'*)
        deny "Merging is the closeout skill's call, or a review the user asked for."
        ;;
esac

# A force-push of the default branch. --force-with-lease contains --force.
case $cmd in
    *'git push '*)
        case $cmd in
            *--force* | *' -f '* | *'+main'* | *'+master'*)
                case $cmd in
                    *' main'* | *' master'*)
                        deny "A force-push of the default branch needs the user to ask for it."
                        ;;
                esac
                ;;
        esac
        ;;
esac

allow
