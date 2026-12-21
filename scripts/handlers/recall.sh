#!/bin/bash
# dot recall's background refresh — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses install_user_timer from scripts/handler-lib.sh.

install_recall_timer() {
    install_user_timer recall/systemd dot-recall
}
