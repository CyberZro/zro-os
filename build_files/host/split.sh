#!/usr/bin/bash
# Runs on the build machine after the image is built. Regroups files so an update only downloads what changed.
set -euo pipefail
image=$1
work=$(mktemp -d -p .)
trap 'rm -rf "$work"' EXIT
podman inspect "$image" > "$work/config.json"
podman run --rm \
    --mount=type=image,src="$image",target=/chunkah \
    --volume "$PWD/$work/config.json:/chunkah-config.json:ro,Z" \
    --volume "$PWD/$work:/run/out:Z" \
    quay.io/coreos/chunkah@sha256:71e593421c5de7dcc7c8c5c50e98d3bac572055a76f399f61a491d123c20a523 \
    build --compressed --max-layers 128 --prune /sysroot/ \
    --label ostree.commit- --label ostree.final-diffid- \
    --config /chunkah-config.json --output oci:/run/out/split
podman tag "$(podman pull --quiet "oci:$work/split")" "$image"
