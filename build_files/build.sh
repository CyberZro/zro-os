#!/usr/bin/bash
# Runs once inside the image build. Any failure stops the build, so a half-made system is never published.
set -euo pipefail

for script in packages files branding services boot check; do
    echo "::group::$script"
    bash -euo pipefail "/ctx/build/$script.sh"
    echo "::endgroup::"
done
