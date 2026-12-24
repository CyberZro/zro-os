#!/usr/bin/bash
# Points the installed paths at this checkout, so tests run the same paths the real system uses.
set -euo pipefail
root=$(cd "$(dirname "$0")/../system_files" && pwd)
for path in usr/lib/zro usr/libexec/zro usr/share/zro usr/bin/zro; do
    sudo mkdir -p "/$(dirname "$path")"
    sudo ln -sfn "$root/$path" "/$path"
done
chmod +x "$root/usr/bin/zro" "$root"/usr/libexec/zro/*
