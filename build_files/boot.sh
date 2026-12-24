#!/usr/bin/bash
# Startup screen. The images come from the standard spinner theme, with the CyberZro mark on top.
theme=/usr/share/plymouth/themes/cyberzro
cp --no-clobber /usr/share/plymouth/themes/spinner/*.png "$theme/"
sed -i 's/^Theme=.*/Theme=cyberzro/' /usr/share/plymouth/plymouthd.defaults
grep -qx 'Theme=cyberzro' /usr/share/plymouth/plymouthd.defaults

# The startup screen and security-key unlock live in the initramfs, so it has to be rebuilt.
cat > /usr/lib/dracut/dracut.conf.d/90-zro.conf << 'CONF'
add_dracutmodules+=" ostree fido2 plymouth "
CONF
kernel=$(basename "$(dirname "$(ls /usr/lib/modules/*/vmlinuz)")")
export DRACUT_NO_XATTR=1
dracut --no-hostonly --kver "$kernel" --reproducible --force "/usr/lib/modules/$kernel/initramfs.img"
chmod 0600 "/usr/lib/modules/$kernel/initramfs.img"
lsinitrd "/usr/lib/modules/$kernel/initramfs.img" > /tmp/initramfs.txt
grep -q 'themes/cyberzro/watermark.png' /tmp/initramfs.txt
grep -q 'libfido2' /tmp/initramfs.txt
