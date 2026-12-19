#!/usr/bin/env bash
# Print the compose provider to use on this machine, one line, or exit 1.
#
# Why this exists: the provider is not the same everywhere. A stock Docker
# Desktop has `docker compose`; Podman 4/5 may only have `podman compose`; older
# setups have `podman-compose`; and a pip-installed podman-compose is reachable
# as `python3 -m podman_compose` when no console script is on PATH. start.sh,
# demo.sh and the Makefile all resolve it here so that the command which brings
# the stack up is the same one that takes it down — a mismatch leaves containers
# behind and makes teardown look broken.
set -uo pipefail

for candidate in "docker compose" "podman compose" "podman-compose" "python3 -m podman_compose"; do
    # shellcheck disable=SC2086  # deliberate word splitting: "docker compose" is two words
    if $candidate version >/dev/null 2>&1; then
        printf '%s\n' "$candidate"
        exit 0
    fi
done

cat >&2 <<'EOF'
no compose provider found. Install one of:
  docker compose        (Docker 24+, the compose plugin)
  podman compose        (Podman 4.7+)
  podman-compose        (pip install podman-compose, or your distro package)
EOF
exit 1
