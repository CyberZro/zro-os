#!/usr/bin/bash
# Only what must be part of the system. Apps come from Flathub and Homebrew, security tools from containers.
dnf5 -y install --setopt=install_weak_deps=False \
    gh \
    hackrf \
    ibm-plex-mono-fonts \
    ibm-plex-sans-fonts \
    nodejs-npm \
    rtl-sdr \
    uv \
    weasyprint
dnf5 clean all
