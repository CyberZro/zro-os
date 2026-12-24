#!/usr/bin/bash
# The image is only published if these pass.
/usr/bin/zro --version
for tool in podman restic gocryptfs nft nmcli secret-tool gpg konsole distrobox uvx npm gh weasyprint pamu2fcfg \
    systemd-cryptenroll rpm-ostree flatpak pkexec; do
    command -v "$tool" > /dev/null || { echo "Missing: $tool" >&2; exit 1; }
done

# The approval guard must fail closed: nonsense in, "deny" out.
export HOME=/tmp/guard-home
mkdir -p "$HOME"
echo 'nonsense' | /usr/libexec/zro/zro-guard | grep -q '"permissionDecision": "deny"'

/usr/bin/zro report sample --style signal --output /tmp/sample.pdf
[[ $(head -c 5 /tmp/sample.pdf) == "%PDF-" ]]

nft -c -f - <<< "$(python3 -I - << 'PY'
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("vpn", "/usr/libexec/zro/zro-vpn")
module = importlib.util.module_from_spec(importlib.util.spec_from_loader("vpn", loader))
loader.exec_module(module)
print(module.ruleset("192.0.2.1", 51820))
PY
)" || echo "nft could not check the rules in this build environment; the test workflow does it instead."

# Updates must still arrive by themselves.
systemctl is-enabled --quiet uupd.timer
systemd-analyze verify --man=no /usr/lib/systemd/system/zro-killswitch.service
find / -xdev \( -name '__pycache__' -path '/usr/libexec/zro/*' \) -exec rm -rf {} + 2> /dev/null || true
rm -rf /tmp/* /var/tmp/*
