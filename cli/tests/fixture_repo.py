"""A small dotfiles checkout on disk: manifest, profiles, tombstones, models, roster, handlers."""

from __future__ import annotations

import json
from pathlib import Path

MANIFEST = """\
jq:
  description: JSON processor
  install: {arch: jq, apt: jq, brew: jq, dnf: jq}
ripgrep:
  description: Fast grep
  install:
    arch: ripgrep
    release: {repo: BurntSushi/ripgrep, asset: rg.tar.gz}
    command: rg
fzf:
  description: Fuzzy finder
  install:
    brew: fzf
    release: {repo: junegunn/fzf, asset: fzf.tgz}
    script: install-fzf.sh
mise:
  description: Version manager
  install: {arch: mise, script: install-mise.sh}
ghost:
  description: Names a script that is not there
  install: {script: install-ghost.sh}
neovim:
  description: Editor
  install: {arch: neovim, script: install-neovim.sh, command: nvim}
  config: {type: stow, package: nvim}
  post_install: [install_neovim_extras]
btop:
  description: Monitor
  config: {type: stow, package: bpkg}
hypr:
  description: Overlays
  config: {type: handler, handler: install_hypr_config}
  requires: [hyprland]
claude:
  description: Claude Code
  install: {script: install-claude.sh}
  config: {type: handler, handler: install_ai_claude}
  post_install: [generate_mcp_configs]
grok:
  description: Grok
  install: {script: install-grok.sh}
  config: {type: handler, handler: install_ai_grok}
  post_install: [generate_mcp_configs]
mold:
  description: Linker
  install: {arch: mold, apt: mold}
  requires: [linux]
"""

PROFILES = {
    "desk": """\
name: desk
description: Desktop
requires: [omarchy]
core_extras: [git-config, ai-tool]
items: [jq, rg, neovim, hypr, claude]
ai:
  default: claude
mcp:
  enable: [context7]
  override:
    kubernetes: {command: kubernetes-mcp-server}
models:
  plan:
    claude: {model: opus, effort: xhigh}
""",
    "server": """\
name: server
description: Server
requires: [amazonlinux]
items: [jq, mise]
""",
    "_template": """\
name: example
description: Template
items: []
""",
}

TOMBSTONES = """\
blesh:
  description: Retired ble.sh
  xdg_config: [blesh]
  home: [.blerc]
"""

MODELS = """\
plan:
  claude: {model: opus, effort: xhigh}
  antigravity: {model: pro, effort: xhigh, cli_model: gemini-pro}
small:
  grok: {model: grok-fast}
"""

ROSTER = {
    "context7": {"command": "npx", "default": True},
    "kubernetes": {"command": "npx"},
}

HANDLERS = """\
install_hypr_config() {
    :
}

function install_ai_claude {
    :
}

function install_ai_grok() {
    :
}

install_neovim_extras () { :; }
generate_mcp_configs() { :; }
"""

SCRIPTS = (
    "install-fzf.sh",
    "install-mise.sh",
    "install-neovim.sh",
    "install-claude.sh",
    "install-grok.sh",
)


def make_repo(
    root: Path,
    *,
    manifest: str = MANIFEST,
    profiles: dict[str, str] | None = None,
    tombstones: str | None = TOMBSTONES,
    models: str = MODELS,
    handlers: str = HANDLERS,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.yaml").write_text(manifest)
    if tombstones is not None:
        (root / "tombstones.yaml").write_text(tombstones)
    (root / "profiles").mkdir(exist_ok=True)
    for name, text in (PROFILES if profiles is None else profiles).items():
        (root / "profiles" / f"{name}.yaml").write_text(text)
    (root / "ai").mkdir(exist_ok=True)
    (root / "ai" / "models.yaml").write_text(models)
    (root / "ai" / "mcp-servers.json.tpl").write_text(json.dumps(ROSTER))
    (root / "scripts" / "handlers").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "handlers" / "desktop.sh").write_text(handlers)
    (root / "scripts" / "tools").mkdir(exist_ok=True)
    for script in SCRIPTS:
        (root / "scripts" / "tools" / script).write_text("#!/bin/bash\n")
    return root
