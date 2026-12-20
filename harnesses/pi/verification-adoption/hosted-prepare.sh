#!/usr/bin/env bash
# No provider credentials during dependency installation or the mocked checks.
set -euo pipefail
image=node@sha256:9a870218441ce75f25e49dff2ab2a8eefd47004b77da810b4b51986adf4cffcc
root="$RUNNER_TEMP/pi6"
mkdir "$root"
cp harnesses/pi/npm/package*.json "$root/"
mkdir "$root/npm"
ln -s ../package-lock.json "$root/npm/package-lock.json"
cp -r harnesses/pi/verification-adoption "$root/"
docker run --rm --user "$(id -u):$(id -g)" --env HOME=/tmp \
  -v "$root:/pi" -w /pi "$image" bash -euc '
    test "$(node --version)" = v24.23.0
    printf "%s  package.json\n%s  package-lock.json\n" d7b94e17527d6231d819e1aa7b0ec6a4663fad62bf092466567477444f4a2cff 086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f | sha256sum -c -
    npm ci --ignore-scripts --engine-strict --no-audit --no-fund
    node -p "require(\"./node_modules/@earendil-works/pi-coding-agent/package.json\").version" | grep -x 1.8.0
  '
docker run --rm --network none --read-only --user "$(id -u):$(id -g)" --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,mode=1777 \
  --env HOME=/tmp -v "$root:/pi:ro" -w /pi/verification-adoption "$image" \
  bash -ec 'node continuation.test.mjs && node hosted.test.mjs && node breaker.test.mjs'
