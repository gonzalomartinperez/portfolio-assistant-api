#!/usr/bin/env bash
# Check and test the Prometheus alert rules with a pinned, checksum-verified promtool.
# CI (static job) and `just check` both run this one script, so they cannot drift.
set -euo pipefail

VERSION="3.5.0"
ARCHIVE="prometheus-${VERSION}.linux-amd64"
# Source: https://github.com/prometheus/prometheus/releases/download/v${VERSION}/sha256sums.txt
SHA256="e811827af26d822afb09a4f28314f61b618b12cff5369835a67f674d8b46f39a"
CACHE="${PROMTOOL_CACHE:-${TMPDIR:-/tmp}/promtool-${VERSION}}"

if [ ! -x "${CACHE}/promtool" ]; then
    mkdir -p "${CACHE}"
    curl --fail --silent --show-error --location --retry 3 --max-time 120 \
        "https://github.com/prometheus/prometheus/releases/download/v${VERSION}/${ARCHIVE}.tar.gz" \
        --output "${CACHE}/prometheus.tar.gz"
    echo "${SHA256}  ${CACHE}/prometheus.tar.gz" | sha256sum --check
    tar -xzf "${CACHE}/prometheus.tar.gz" -C "${CACHE}" --strip-components=1 "${ARCHIVE}/promtool"
fi

"${CACHE}/promtool" check rules deploy/prometheus/alerts.yml
"${CACHE}/promtool" test rules deploy/prometheus/alerts.test.yml
