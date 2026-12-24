"""Security toolboxes. Each is a container, so a broken or hostile tool cannot reach your files."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import cases, core

BOXES = {
    "ai": ("AI and LLM testing", "debian", "bridge"),
    "web": ("Web, API and MCP", "kali", "bridge"),
    "network": ("Networks", "kali", "bridge"),
    "cloud": ("Cloud and Kubernetes", "kali", "bridge"),
    "forensics": ("Forensics and malware triage", "kali", "none"),
    "wireless": ("Wi-Fi, Bluetooth and radio", "kali", "host"),
    "robotics": ("Robotics, ROS 2 and CAN", "ros", "bridge"),
}
DISTROS = {
    "kali": "docker.io/kalilinux/kali-rolling",
    "blackarch": "docker.io/blackarchlinux/blackarch",
    "parrot": "docker.io/parrotsec/security",
}


def image(name: str) -> str:
    if name not in BOXES:
        raise core.ZroError(f"Toolboxes: {', '.join(BOXES)}.")
    return f"localhost/zro-{name}:latest"


def _podman(name: str) -> list[str]:
    # Radio hardware needs real root. Every other toolbox runs without it.
    return ["sudo", "podman"] if name == "wireless" else ["podman"]


def installed(name: str) -> bool | None:
    """None means unknown, because checking the wireless box would need your password."""
    if name == "wireless":
        return None
    return core.run(["podman", "image", "exists", image(name)], check=False).returncode == 0


def build_command(name: str) -> list[str]:
    image(name)
    folder = core.SHARE / "tools"
    return [*_podman(name), "build", "--pull=newer", "-t", image(name), "-f", str(folder / f"{name}.Containerfile"),
            str(folder)]


def run_command(name: str, case_id: str = "", command: list[str] | None = None) -> list[str]:
    network = BOXES[name][2] if name in BOXES else image(name)
    args = [*_podman(name), "run", "--rm", "-it" if sys.stdin.isatty() else "-i", f"--network={network}", f"--hostname=zro-{name}",
            "--cap-drop=all", "--security-opt=no-new-privileges", "--pids-limit=4096", "-e", "TERM=xterm-256color"]
    if name in {"network", "wireless"}:
        args += ["--cap-add=NET_RAW", "--cap-add=NET_ADMIN"]
    if name == "wireless":
        if case_id:
            raise core.ZroError("The wireless box runs as root, so client files are never mounted in it. Captures go to "
                                "~/Zro/captures. Add them with: zro evidence add")
        captures = core.WORK / "captures"
        captures.mkdir(parents=True, exist_ok=True)
        args += ["-v", "/dev/bus/usb:/dev/bus/usb", "--device-cgroup-rule=c 189:* rmw", "-v", f"{captures}:/captures",
                 "--security-opt=label=disable", "-w", "/captures"]
    elif case_id:
        if not cases.is_open(case_id):
            raise core.ZroError(f"{case_id} is locked. Open it first: zro case open {case_id}")
        # Encrypted (FUSE) folders cannot carry SELinux labels, so label checks are off for this container.
        args += ["-v", f"{cases.mount_point(case_id)}:/case", "--security-opt=label=disable", "-w", "/case/output",
                 "-e", f"ZRO_CASE={case_id}"]
    return [*args, image(name), *(command or ["bash"])]


def scope_note(case_id: str) -> str:
    record = cases.load(case_id)
    scope = ", ".join(record["scope"]) or "nothing yet"
    return f"Case {case_id}. Authorized targets: {scope}. The toolbox does not enforce this list; you do."


def distro_command(name: str) -> list[list[str]]:
    """A full Kali, BlackArch or Parrot system in a container with its own home folder."""
    if name not in DISTROS:
        raise core.ZroError(f"Systems: {', '.join(DISTROS)}.")
    home = core.DATA / "distros" / name
    home.mkdir(parents=True, exist_ok=True)
    return [["distrobox", "create", "--yes", "--name", f"zro-{name}", "--image", DISTROS[name], "--home", str(home)],
            ["distrobox", "enter", f"zro-{name}"]]


def exec_steps(steps: list[list[str]]) -> int:
    for step in steps[:-1]:
        code = os.spawnvp(os.P_WAIT, step[0], step)
        if code:
            return code
    os.execvp(steps[-1][0], steps[-1])
