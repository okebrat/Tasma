#!/bin/bash
# GitHub-hosted Linux runner. No external route, no real STUN server.
set -euo pipefail
ns=tasma-rtc-$$
sudo ip netns add "$ns"
trap 'sudo ip netns del "$ns"' EXIT
sudo ip -n "$ns" link set lo up
sudo ip -n "$ns" link add rtc0 type veth peer name rtc1
sudo ip -n "$ns" addr add 192.0.2.10/24 dev rtc0
sudo ip -n "$ns" link set rtc0 up
sudo ip -n "$ns" link set rtc1 up
sudo ip -n "$ns" route add default dev rtc0
sudo ip netns exec "$ns" sudo -u "$(id -un)" env HOME="$HOME" CHROME="$(command -v google-chrome)" "$PWD/.venv/bin/python" tests/rtc255.py
