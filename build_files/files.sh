#!/usr/bin/bash
cp -a --no-preserve=ownership /ctx/system_files/. /
chmod 0755 /usr/bin/zro /usr/libexec/zro/*
python3 -m compileall -q /usr/lib/zro
date -u +%F > /usr/share/zro/built  # Home warns when this gets old

# Apps installed on first start. They can be removed like any other app and stay removed.
{
    for app in com.brave.Browser org.signal.Signal org.torproject.torbrowser-launcher; do
        printf '[Flatpak Preinstall %s]\nBranch=stable\nIsRuntime=false\n\n' "$app"
    done
} > /usr/share/flatpak/preinstall.d/zro.preinstall
