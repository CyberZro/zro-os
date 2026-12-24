#!/usr/bin/bash
fc-cache --system-only --force
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor || true

# Sign-in wallpaper and system name
sed -i 's#/usr/share/wallpapers/Aurora/#/usr/share/wallpapers/CyberZro/#g' /usr/lib/plasmalogin/defaults.conf

# shellcheck source=/dev/null
version=$(. /usr/lib/os-release && echo "$OSTREE_VERSION")
sed -i \
    -e 's/^NAME=.*/NAME="CyberZro OS"/' \
    -e "s/^PRETTY_NAME=.*/PRETTY_NAME=\"CyberZro OS (Aurora $version)\"/" \
    -e 's/^DEFAULT_HOSTNAME=.*/DEFAULT_HOSTNAME="cyberzro"/' \
    -e 's#^HOME_URL=.*#HOME_URL="https://cyberzro.com"#' \
    /usr/lib/os-release
printf 'VARIANT="CyberZro OS"\nVARIANT_ID=zro\n' >> /usr/lib/os-release
# ID stays "aurora" so upstream tools that check it keep working.

# New accounts start with this desktop. Existing accounts keep their own settings.
mkdir -p /etc/xdg /etc/skel/.config
kwriteconfig6 --file /etc/xdg/kdeglobals --group KDE --key LookAndFeelPackage com.cyberzro.zro.desktop
kwriteconfig6 --file /etc/xdg/kdeglobals --group General --key ColorScheme CyberZro
kwriteconfig6 --file /etc/xdg/kdeglobals --group General --key font "IBM Plex Sans,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"
kwriteconfig6 --file /etc/xdg/kdeglobals --group General --key fixed "IBM Plex Mono,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"
kwriteconfig6 --file /etc/xdg/konsolerc --group "Desktop Entry" --key DefaultProfile CyberZro.profile
