#!/bin/bash
# snapcheck.sh LOG [args]: runs the whole check on a clean copy of the current commit, so work can go on in the main folder
cd /home/claude/first-keep && git worktree remove --force /home/claude/snap 2>/dev/null; git worktree add -q --detach /home/claude/snap HEAD && cd /home/claude/snap && nohup python3 tools/check.py "${@:2}" > "$1" 2>&1 &
