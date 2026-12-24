import importlib
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "system_files"
sys.path[:0] = [str(FILES / "usr/lib/zro"), str(ROOT / "tests")]
REAL_HOME = Path.home()
MODULES = ("core", "policy", "approvals", "guard", "phone", "cases", "evidence", "backup", "retention", "budget", "tools",
           "apps", "vpn", "brief", "assistant", "status", "server", "report", "cli")


def script(path: Path, text: str) -> None:
    path.write_text("#!/usr/bin/bash\n" + text)
    path.chmod(0o755)


@pytest.fixture
def zro(tmp_path, monkeypatch):
    """A fresh account in a temporary folder, with every module loaded against it."""
    home, stubs = tmp_path / "home", tmp_path / "bin"
    for folder in (home / "Documents", home / ".ssh", home / "Zro", stubs):
        folder.mkdir(parents=True)
    (home / "Documents/plan.txt").write_text("plan\n")
    (home / ".ssh/id_ed25519").write_text("PRIVATE KEY\n")
    for name in [n for n in os.environ if n.startswith(("ZRO_", "ANTHROPIC_", "CLAUDE", "XDG_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("ZRO_SHARE", str(FILES / "usr/share/zro"))
    monkeypatch.setenv("ZRO_LIBEXEC", str(FILES / "usr/libexec/zro"))
    monkeypatch.setenv("ZRO_KEYRING_DIR", str(tmp_path / "keyring"))
    monkeypatch.setenv("PATH", f"{stubs}:{Path(sys.executable).parent}:{REAL_HOME / '.local/bin'}:{os.environ['PATH']}")
    script(stubs / "notify-send", f'printf "%s\\n" "$*" >> {tmp_path}/notifications\n')
    # Where the kernel has no FUSE, a bind mount stands in for the opened vault. CI uses the real thing.
    if not real_fuse():
        real = shutil.which("gocryptfs")
        script(stubs / "gocryptfs", f'if [[ $1 == -init ]]; then exec {real} "$@"; fi\ncat > /dev/null\n'
                                    'plain=/dev/shm/zro-test$(tr / _ <<< "$3")\n'
                                    'mkdir -p "$plain" && sudo mount --bind "$plain" "$4"\n')
        script(stubs / "fusermount3", 'sudo umount "$2"\n')
    for name in [n for n in sys.modules if n == "zro" or n.startswith("zro.")]:
        del sys.modules[name]
    loaded = SimpleNamespace(stand_in=not real_fuse(), home=home, tmp=tmp_path, stubs=stubs, **{m: importlib.import_module(f"zro.{m}") for m in MODULES})
    yield loaded
    for record in loaded.cases.all_cases():
        subprocess.run([str(shutil.which("fusermount3")), "-u", str(loaded.cases.mount_point(record["id"]))], capture_output=True)
    for left in Path("/dev/shm").glob("zro-test*"):
        shutil.rmtree(left, ignore_errors=True)


def real_fuse() -> bool:
    try:
        return stat.S_ISCHR(os.stat("/dev/fuse").st_mode) and "fuse" in Path("/proc/filesystems").read_text()
    except OSError:
        return False


@pytest.fixture
def case(zro):
    zro.cases.create("acme-1", "Example Client", "SOW 12", ["app.example.com", "*.dev.example.com", "10.20.0.0/24"])
    return "acme-1"


@pytest.fixture
def password(zro):
    """Stands in for the system password dialog: runs the real root helper as root, as pkexec would."""
    script(zro.stubs / "pkexec", f'echo "$*" >> {zro.tmp}/pkexec.log\n[[ -e {zro.tmp}/cancel ]] && exit 126\n'
                                 'exec sudo PKEXEC_UID=$(id -u) "$@"\n')
    return zro.tmp


@pytest.fixture
def ai(zro, monkeypatch):
    """The stand-in model server, answering for both Claude and the local model."""
    import fake_ai
    server = fake_ai.start()
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    config = zro.core.load_config()
    config["assistant"]["local_url"] = url
    config["assistant"]["mcp"] = {name: False for name in config["assistant"]["mcp"]}
    zro.core.save_config(config)
    yield server
    server.shutdown()
