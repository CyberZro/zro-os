"""Decide what the assistant may do alone, what needs a click, and what needs your password.

allow   reading and drafting
ask     routine changes: one click in the Command Center
strong  sending, spending, deleting, publishing, admin rights, client systems: click plus password
deny    keys, passwords, browser profiles, the approval system itself

Anything this file does not recognize is "ask", never "allow". The word lists below only move a
request from "ask" up to "strong". Missing a word can never turn a request into "allow".
"""
from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from . import core

ALLOW, ASK, STRONG, DENY = "allow", "ask", "strong", "deny"


@dataclass(frozen=True)
class Verdict:
    level: str
    reason: str
    summary: str


@dataclass(frozen=True)
class Context:
    cwd: Path
    case_id: str = ""
    case_root: Path | None = None
    scope: tuple[str, ...] = ()
    cloud: bool = True
    screen: bool = False
    routine_tools: tuple[str, ...] = ()
    local_only_cases: tuple[Path, ...] = ()


def protected_paths() -> list[Path]:
    home = core.HOME
    names = [
        ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".config/containers", ".config/gh",
        ".config/gcloud", ".config/rclone", ".config/Yubico", ".config/zro", ".claude", ".claude.json",
        ".codex", ".antigravity", ".gemini", ".netrc", ".npmrc", ".pypirc", ".git-credentials",
        ".password-store", ".local/share/kwalletd", ".local/share/keyrings", ".mozilla", ".thunderbird",
        ".config/BraveSoftware", ".config/google-chrome", ".config/chromium", ".config/Signal",
        ".config/Claude", ".config/ChatGPT", ".bash_history", ".zsh_history", ".var/app",
    ]
    return [home / n for n in names] + [core.DATA, Path("/etc/shadow"), Path("/etc/zro"),
                                        Path("/proc"), Path("/run/zro"), Path("/run/user")]


# Changing these files changes what runs later, so they always need the password.
PERSISTENCE = (".bashrc", ".bash_profile", ".profile", ".zshrc", ".config/autostart", ".config/systemd",
               ".config/plasma-workspace", ".local/bin", ".config/environment.d", ".local/share/applications",
               ".gitconfig", ".config/git")

READ_TOOLS = {"Read", "NotebookRead", "LS"}
SEARCH_TOOLS = {"Glob", "Grep"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
INTERNAL_TOOLS = {"Task", "Agent", "TodoWrite", "TaskCreate", "TaskUpdate", "TaskGet", "TaskList",
                  "TaskOutput", "TaskStop", "BashOutput", "KillShell", "KillBash", "Skill", "ToolSearch",
                  "AskUserQuestion", "EnterPlanMode", "ExitPlanMode", "SendMessage", "StructuredOutput"}

PLASMA_READ = {"media_status", "notification_status", "power_status", "poll_events", "list_apps",
               "list_default_apps", "list_autostart", "accessibility_status", "list_wallpapers",
               "list_audio", "network_status", "list_wifi", "bluetooth_status"}
SCREEN_READ = {"doctor", "focused_window", "list_apps", "list_windows"}

HIGH_RISK_WORDS = re.compile(
    r"(?:^|[_\-\s/])(send|email|mail|sms|message|post|publish|tweet|pay|payment|purchase|buy|order|invoice|"
    r"charge|refund|transfer|delete|remove|destroy|drop|merge|deploy|release|invite|share|grant|revoke)", re.I)

STRONG_COMMANDS = {
    "sudo", "su", "pkexec", "run0", "doas", "ssh", "scp", "sftp", "telnet", "nc", "ncat", "socat",
    "rm", "rmdir", "shred", "unlink", "dd", "mkfs", "wipefs", "parted", "fdisk", "sfdisk", "cryptsetup",
    "mount", "umount", "aws", "az", "gcloud", "kubectl", "helm", "terraform", "tofu", "pulumi", "gh",
    "mail", "mailx", "sendmail", "msmtp", "crontab", "at", "bootc", "rpm-ostree", "nmcli", "firewall-cmd",
    "nft", "iptables", "usermod", "passwd", "reboot", "shutdown", "poweroff", "distrobox", "toolbox",
    "claude", "codex", "agy", "xdotool", "ydotool", "dbus-send", "busctl", "gdbus", "qdbus", "qdbus6",
    "nmap", "masscan", "rustscan", "naabu", "nuclei", "ffuf", "feroxbuster", "gobuster", "dirb", "wfuzz",
    "nikto", "sqlmap", "hydra", "medusa", "netexec", "nxc", "crackmapexec", "responder", "msfconsole",
    "msfvenom", "bettercap", "aircrack-ng", "aireplay-ng", "airodump-ng", "kismet", "hcxdumptool",
    "commix", "dalfox", "xsser", "prowler", "scout", "pacu", "garak", "pyrit_scan",
}
STRONG_PATTERNS = re.compile(
    r"\bgit\s+(?:-[cC]\s+\S+\s+|-\S+\s+)*(?:push|clean|reset\s+--hard)\b|\b(?:npm|pnpm|yarn|cargo|gem)\s+publish\b|\btwine\s+upload\b"
    r"|\b(?:podman|docker)\s+(?:push|rm|rmi|system|volume|login)\b|\bsystemctl\s+(?!--user\s+status|status)"
    r"|\bcurl\b.*(?:\s-(?:X|d|F|T)|--(?:data|form|upload-file|request|json))|\bwget\b.*--(?:post|method|body)"
    r"|\bzro\s+(?!(?:status|budget|brief|consult|report)\b|scope(?:\s+list|\s*$)|evidence\s+(?:list|verify)\b)"
    r"|\brsync\b.*\S+:\S|\|\s*(?:ba|z|da)?sh\b|\bfind\b.*\s-(?:delete|exec|ok)", re.S)
NEVER_IN_COMMANDS = re.compile(
    r"secret-tool|kwallet|keyctl|zro-approve|zro-vpn|\bzro\s+(?:approve|deny|keys|center)\b|ZRO_[A-Z]+|"
    r"disableAllHooks|\.claude\b|/run/zro|zro/control|\.ssh/|\.gnupg|LD_PRELOAD", re.I)


# --- paths ---------------------------------------------------------------------------------------

def resolve(raw: str, cwd: Path) -> Path:
    path = Path(os.path.expanduser(raw))
    return Path(os.path.realpath(path if path.is_absolute() else cwd / path))


def inside(path: Path, parent: Path) -> bool:
    parent = Path(os.path.realpath(parent))
    return path == parent or parent in path.parents


def blocked_path(path: Path, ctx: Context, recursive: bool = False) -> str:
    """Return a reason if this path is off limits, or an empty string."""
    for item in protected_paths():
        if inside(path, item):
            return f"{item} holds keys, logins or private data and is off limits to the assistant."
        if recursive and inside(Path(os.path.realpath(item)), path) and item.exists():
            return f"A search of {path} would read {item}. Search a narrower folder."
    if ctx.cloud:
        for root in ctx.local_only_cases:
            if inside(path, root) or (recursive and inside(Path(os.path.realpath(root)), path)):
                return "This client asked for no cloud AI. Use the local model for this case."
    if inside(path, core.CASES_MOUNT) and not (ctx.case_root and inside(path, ctx.case_root)):
        return "That file belongs to a different client case. Open the assistant from that case."
    if recursive and inside(Path(os.path.realpath(core.CASES_MOUNT)), path) and not ctx.case_root:
        return f"A search of {path} would read client cases. Search a narrower folder."
    return ""


def may_draft(path: Path, ctx: Context) -> bool:
    roots = [core.WORK] + ([ctx.case_root / "notes", ctx.case_root / "reports"] if ctx.case_root else [])
    hidden = any(part.startswith(".") for part in path.parts[len(core.HOME.parts):])
    return not hidden and any(inside(path, root) for root in roots)


# --- shell commands ------------------------------------------------------------------------------

READ_ONLY = {
    "ls", "pwd", "cat", "head", "tail", "wc", "stat", "file", "du", "df", "free", "uptime", "date", "uname",
    "whoami", "id", "ps", "lsblk", "lscpu", "lsusb", "lspci", "sensors", "nproc", "sha256sum", "md5sum",
    "grep", "rg", "find", "jq", "echo", "which", "basename", "dirname", "realpath", "cut", "true",
}
SUBCOMMANDS = {
    "git": {"status", "log", "diff", "show", "blame", "rev-parse", "ls-files", "describe"},
    "systemctl": {"status", "list-units", "list-timers", "is-active", "is-enabled", "is-failed", "cat", "show"},
    "flatpak": {"list", "info", "search", "remotes"},
    "podman": {"ps", "images", "version"},
    "brew": {"list", "info", "search", "outdated"},
    "zro": {"status", "budget", "brief", "scope"},
    "rpm": {"-q", "-qa", "-qi", "-ql", "-qf"},
    "ip": {"addr", "address", "route", "link", "a", "r"},
}
BAD_FLAGS = {
    "find": re.compile(r"^-(exec|execdir|ok|okdir|delete|fprint|fprintf|fls|fprint0)"),
    "rg": re.compile(r"^--(pre|hostname-bin|search-zip)|^-z"),
    "git": re.compile(r"^(-c|-C|-O|--output|--ext-diff|--textconv|--exec-path|--git-dir|--work-tree|--config-env|--open-files)"),
    "date": re.compile(r"^(-s|--set)"),
    "file": re.compile(r"^(-C|--compile|-m|--magic-file)"),
    "rpm": re.compile(r"^--(pipe|eval|define|load|macros|rcfile)|^-[DE]"),
    "systemctl": re.compile(r"^(-H|--host|-M|--machine)"),
    "jq": re.compile(r".*\benv\b|.*\$ENV|^(-f|--from-file|-L)"),
    "ps": re.compile(r"^[a-z]*e"),          # "ps axe" prints other programs' environment variables
    "zro": re.compile(r"^(run|add|remove)$"),
}
GIT_CONFIG_RISK = re.compile(
    r"fsmonitor|external|textconv|pager|sshcommand|hookspath|\[\s*include|\[\s*filter|program|askpass|worktree", re.I)


def _git_is_plain(cwd: Path) -> bool:
    """A repository's own settings can start programs, so check them before calling git safe."""
    for folder in [cwd, *cwd.parents]:
        git = folder / ".git"
        if git.is_file():
            return False
        if git.is_dir():
            for name in ("config", "config.worktree"):
                try:
                    if GIT_CONFIG_RISK.search((git / name).read_text(errors="replace")):
                        return False
                except FileNotFoundError:
                    continue
            return True
    return True


def _split_pipeline(command: str) -> list[list[str]] | None:
    """Split simple commands joined by |, && or ;. Return None if the shell would do anything clever."""
    if re.search(r"[`$\\\n\r{}!#]|<|>|\(|\)", command):
        return None
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars="|&;")
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return None
    parts: list[list[str]] = [[]]
    for token in tokens:
        if token and set(token) <= set("|&;"):
            if token not in ("|", "&&", ";"):
                return None
            parts.append([])
        else:
            parts[-1].append(token)
    return parts if all(parts) else None


def _command_is_read_only(words: list[str], ctx: Context) -> tuple[bool, str]:
    name, args = words[0], words[1:]
    if name in SUBCOMMANDS:
        if not args or args[0] not in SUBCOMMANDS[name]:
            return False, ""
        if name == "ip" and any(a in {"add", "del", "set", "flush", "replace", "change"} for a in args):
            return False, ""
        if name == "git" and not _git_is_plain(ctx.cwd):
            return False, ""
    elif name not in READ_ONLY:
        return False, ""
    bad = BAD_FLAGS.get(name)
    recursive = name in {"rg", "find", "du"} or (
        name in {"ls", "grep"} and any(re.match(r"^-[a-zA-Z]*[rR]|^--(dereference-)?recursive", a) for a in args))
    positional = 0
    for arg in args:
        if bad and bad.match(arg):
            return False, ""
        value = arg.split("=", 1)[1] if arg.startswith("--") and "=" in arg else arg
        if value.startswith("-"):
            # "-f/path" style: check the part that could be a path
            value = value[2:] if "/" in value else ""
            if not value:
                continue
        if re.search(r"[*?\[]", value) and ("/" in value or value.startswith((".", "~"))):
            return False, ""
        positional += 1
        path = resolve(value, ctx.cwd)
        if path.exists() or "/" in value or value.startswith(("~", ".")):
            reason = blocked_path(path, ctx, recursive and path.is_dir())
            if reason:
                return False, reason
    if recursive and positional <= (1 if name in {"rg", "grep"} else 0):
        reason = blocked_path(Path(os.path.realpath(ctx.cwd)), ctx, True)
        if reason:
            return False, reason
    return True, ""


HOST = re.compile(r"(?:(?:https?|wss?|ftp|ssh|smb|ldap|mongodb|postgres|mysql|redis)://)?(?:[^\s/@'\"]+@)?"
                  r"((?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?|(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24})\b", re.I)
FILE_ENDINGS = {"txt", "md", "json", "xml", "html", "htm", "csv", "py", "sh", "js", "ts", "yaml", "yml", "pcap",
                "pcapng", "log", "conf", "cfg", "ini", "pdf", "png", "jpg", "zip", "gz", "tar", "sql", "db", "nse",
                "out", "exe", "dll", "bin", "rb", "go", "rs", "toml", "lock", "env", "pem", "crt", "service"}


def hosts_in(command: str) -> set[str]:
    found = set()
    for match in HOST.finditer(command):
        host = match.group(1).lower()
        if "://" not in match.group(0) and host.rsplit(".", 1)[-1] in FILE_ENDINGS:
            continue
        found.add(host)
    return found


def in_scope(target: str, scope: tuple[str, ...]) -> bool:
    import ipaddress
    target = target.lower()
    try:
        network = ipaddress.ip_network(target, strict=False)
    except ValueError:
        network = None
    for item in scope:
        item = item.lower().strip()
        if network is not None:
            try:
                allowed = ipaddress.ip_network(item, strict=False)
            except ValueError:
                continue
            if allowed.version == network.version and network.subnet_of(allowed):
                return True
        elif item.startswith("*."):
            if target.endswith(item[1:]):
                return True
        elif target == item:
            return True
    return False


def judge_command(command: str, ctx: Context, unsandboxed: bool = False) -> Verdict:
    summary = "Run a command: " + " ".join(command.split())[:160]
    if NEVER_IN_COMMANDS.search(command):
        return Verdict(DENY, "That command touches keys, logins or the approval system, which the assistant may not use.",
                       summary)
    parts = _split_pipeline(command)
    words = {os.path.basename(w) for part in (parts or []) for w in part[:1]}
    loose = {os.path.basename(w.strip("'\"();|&`$")) for w in re.split(r"[\s;|&]+", command)}
    risky = bool((words | loose) & STRONG_COMMANDS) or bool(STRONG_PATTERNS.search(command))
    if parts and not unsandboxed and not risky:
        results = [_command_is_read_only(part, ctx) for part in parts]
        for _, reason in results:
            if reason:
                return Verdict(DENY, reason, summary)
        if all(ok for ok, _ in results):
            return Verdict(ALLOW, "Read-only command.", summary)
    if ctx.case_id:
        outside = sorted(h for h in hosts_in(command) if not in_scope(h, ctx.scope))
        if outside:
            return Verdict(DENY, f"Outside the written scope of case {ctx.case_id}: {', '.join(outside)}. "
                                 "Add it with 'zro scope add' only if the client has authorized it in writing.", summary)
    for word in re.findall(r"(?:~|/)[^\s'\";|&]+", command):
        reason = blocked_path(resolve(word, ctx.cwd), ctx)
        if reason:
            return Verdict(DENY, reason, summary)
    if risky:
        return Verdict(STRONG, "This can send, delete, publish, use admin rights or reach another system.", summary)
    if unsandboxed:
        return Verdict(STRONG, "This asks to run outside the command sandbox.", summary)
    return Verdict(ASK, "This command can change something.", summary)


# --- everything else -----------------------------------------------------------------------------

def judge(tool: str, data: dict, ctx: Context) -> Verdict:
    verdict = _judge(tool, data, ctx)
    # While the assistant controls the screen it could click its own Approve button.
    if ctx.screen and verdict.level == ASK:
        return Verdict(STRONG, verdict.reason + " Screen control is on, so your password is needed.", verdict.summary)
    return verdict


def _judge(tool: str, data: dict, ctx: Context) -> Verdict:
    if tool in INTERNAL_TOOLS:
        return Verdict(ALLOW, "Internal planning step.", tool)
    if tool in READ_TOOLS:
        raw = str(data.get("file_path") or data.get("path") or data.get("notebook_path") or ".")
        reason = blocked_path(resolve(raw, ctx.cwd), ctx)
        return Verdict(DENY if reason else ALLOW, reason or "Reading a file.", f"Read {raw}")
    if tool in SEARCH_TOOLS:
        raw = str(data.get("path") or ".")
        base = resolve(raw, ctx.cwd)
        pattern = str(data.get("pattern") or "") if tool == "Glob" else str(data.get("glob") or "")
        if pattern.startswith(("/", "~")) or ".." in pattern:
            base = resolve(re.split(r"[*?\[{]", pattern, maxsplit=1)[0] or "/", ctx.cwd)
        reason = blocked_path(base, ctx, recursive=True)
        return Verdict(DENY if reason else ALLOW, reason or "Searching files.", f"Search {base}")
    if tool in WRITE_TOOLS:
        raw = str(data.get("file_path") or data.get("notebook_path") or "")
        if not raw:
            return Verdict(DENY, "No file name was given.", "Edit a file")
        path = resolve(raw, ctx.cwd)
        reason = blocked_path(path, ctx)
        if reason:
            return Verdict(DENY, reason, f"Edit {path}")
        if any(inside(path, core.HOME / name) for name in PERSISTENCE) or ".git" in path.parts \
                or path.name in {".mcp.json", ".envrc"} or not inside(path, core.HOME):
            return Verdict(STRONG, "Changing this file changes what your PC runs later.", f"Edit {path}")
        if may_draft(path, ctx):
            return Verdict(ALLOW, "Drafting in the assistant's own folder.", f"Draft {path}")
        return Verdict(ASK, "This changes a file outside the drafts folder.", f"Edit {path}")
    if tool in {"Bash", "Monitor"}:
        return judge_command(str(data.get("command") or ""), ctx, bool(data.get("dangerouslyDisableSandbox")))
    if tool == "PowerShell":
        return Verdict(DENY, "PowerShell is not used on this PC.", "Run PowerShell")
    if tool == "WebSearch":
        query = str(data.get("query") or "")
        level = ASK if ctx.case_id else ALLOW
        return Verdict(level, "Web search from a client case can reveal client details." if ctx.case_id
                       else "Web search.", f"Search the web for: {query[:140]}")
    if tool == "WebFetch":
        url = str(data.get("url") or "")
        if ctx.case_id or len(url) > 300 or not url.startswith("https://"):
            return Verdict(ASK, "Opening this address could reveal client or private details.", f"Open {url[:200]}")
        return Verdict(ALLOW, "Reading a web page.", f"Open {url[:200]}")
    if tool.startswith("mcp__"):
        return _judge_mcp(tool, data, ctx)
    return Verdict(ASK, "This tool is not on the known list.", f"Use {tool}")


def _judge_mcp(tool: str, data: dict, ctx: Context) -> Verdict:
    _, server, name = (tool.split("__", 2) + ["", ""])[:3]
    label = f"{server}: {name.replace('_', ' ')}"
    if tool in ctx.routine_tools:
        return Verdict(ASK, "You marked this tool as routine.", label)
    if server == "plasma":
        if name in PLASMA_READ:
            return Verdict(ALLOW, "Reading a desktop setting.", label)
        if name in {"set_autostart", "set_default_app", "set_network"}:
            return Verdict(STRONG, "This changes network, startup or default apps.", label)
        return Verdict(ASK, "This changes or reads the desktop.", label)
    if server == "screen":
        if name in SCREEN_READ:
            return Verdict(ALLOW, "Reading the window list.", label)
        if name in {"get_app_state", "get_tree_page", "screenshot", "activate_window", "move_window",
                    "resize_window", "scroll"}:
            return Verdict(ASK, "This reads or moves what is on your screen.", label)
        return Verdict(STRONG, "This clicks or types as you.", label)
    if server == "make" or HIGH_RISK_WORDS.search(name):
        return Verdict(STRONG, "This acts in an outside account.", label)
    return Verdict(ASK, "This uses a connected tool.", label)
