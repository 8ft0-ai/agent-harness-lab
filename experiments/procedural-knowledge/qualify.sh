#!/usr/bin/env bash
# Existing Pi lock + separate networkless process; only the fixture probe is mounted.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
runtime=$(realpath -- "${1:?usage: bash qualify.sh STAGED_PI_NPM_DIRECTORY}")
test -d "$runtime/node_modules/@earendil-works/pi-coding-agent"
printf '%s  %s\n' \
    d7b94e17527d6231d819e1aa7b0ec6a4663fad62bf092466567477444f4a2cff "$runtime/package.json" \
    086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f "$runtime/package-lock.json" \
    | sha256sum --check --status
node=$(realpath -- "$(command -v node)")
test "$("$node" --version)" = v24.24.0
installed=$("$node" -p 'require(process.argv[1]).version' "$runtime/node_modules/@earendil-works/pi-coding-agent/package.json")
test "$installed" = 1.8.0
timeout 120 bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --setenv HOME /tmp/home --setenv XDG_CONFIG_HOME /tmp/home/.config \
    --setenv PI_CODING_AGENT_DIR /tmp/home/.pi/agent \
    --ro-bind /usr/lib /usr/lib --symlink usr/lib /lib \
    --ro-bind /usr/lib64 /usr/lib64 --symlink usr/lib64 /lib64 \
    --ro-bind "$node" /node --dev /dev --proc /proc --tmpfs /tmp --dir /tmp/home \
    --ro-bind "$runtime/node_modules" /probe/node_modules \
    --ro-bind "$here/qualify.mjs" /probe/qualify.mjs \
    --ro-bind "$here/SKILL.md" /probe/SKILL.md --ro-bind "$here/prompt.txt" /probe/prompt.txt \
    --chdir /tmp /node /probe/qualify.mjs --offline
