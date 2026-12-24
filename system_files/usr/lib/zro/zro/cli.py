"""The zro command."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import (__version__, approvals, apps, assistant, backup, brief, budget, cases, core, evidence, phone, report,
               retention, server, status, tools, vpn)


def out(text: str = "") -> None:
    print(text, flush=True)


def ask(question: str) -> str:
    try:
        return input(question + " ").strip()
    except EOFError as exc:
        raise core.ZroError("This needs an answer, so run it in a terminal.") from exc


def yes(question: str) -> bool:
    return ask(question + " [y/N]").lower() in {"y", "yes"}


def step(title: str, *commands: list[str]) -> bool:
    out(f"\n{title}")
    for command in commands:
        out("$ " + " ".join(command))
        if subprocess.run(command).returncode != 0:
            out("That step failed. Setup continues; run 'zro setup' again to retry it.")
            return False
    return True


# --- commands ------------------------------------------------------------------------------------

def cmd_status(args):
    data = status.everything(core.load_config())
    if args.json:
        return out(json.dumps(data, indent=2))
    for check in data["checks"]:
        mark = {"ok": "ok   ", "attention": "FIX  ", "unknown": "?    "}[check["state"]]
        out(f"{mark}{check['name']}: {check['detail']}" + (f"  ->  {check['fix']}" if check["fix"] else "")
            + (f"  {check['advice']}" if check["advice"] else ""))
    show_budget(data["budget"])
    if data["approvals"]:
        out(f"{data['approvals']} requests are waiting in the Command Center.")
    if data["deletions"]["due"]:
        out(f"Ready to delete: {', '.join(data['deletions']['due'])}")


def show_budget(data):
    out(f"AI spending {data['month']}: ${data['total']:.2f} of ${data['limit']:.2f} "
        f"(plans ${data['subscriptions']:.2f}, extra charges ${data['billed']:.2f})")
    if data["missing_prices"]:
        out(f"Plan prices missing for {', '.join(data['missing_prices'])}. Add them in Settings, or the total is too low.")


def cmd_budget(_):
    show_budget(budget.summary(core.load_config()))


def cmd_center(args):
    if args.serve:
        return server.serve()
    subprocess.run(["systemctl", "--user", "start", "zro-center.service"], check=False)
    url = server.login_url()
    if args.print_url:
        return out(url)
    brave = ["flatpak", "run", "com.brave.Browser", f"--app={url}"]
    if core.run(["flatpak", "info", "com.brave.Browser"], check=False).returncode == 0:
        subprocess.Popen(brave, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["xdg-open", url], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cmd_ask(args):
    assistant.interactive(core.load_config(), args.case or "", "local" if args.local else "", " ".join(args.prompt))


def cmd_consult(args):
    config, question = core.load_config(), " ".join(args.question)
    if os.environ.get("ZRO_CASE"):
        raise core.ZroError("Second opinions are off inside a client case, because they send text to another company.")
    if budget.summary(config)["over"]:
        raise core.ZroError("The monthly AI limit is reached.")
    command = assistant.second_opinion(args.who, question)
    if not core.have(command[0]):
        raise core.ZroError(f"{command[0]} is not installed. Run: zro setup")
    os.execvp(command[0], command)


def cmd_approve(args):
    if args.command == "approvals":
        rows = approvals.pending()
        for row in rows:
            out(f"{row['id']}  {row['level']:<6}  {row['summary']}")
        return None if rows else out("Nothing is waiting.")
    row = approvals.get(args.id)
    if not row:
        raise core.ZroError("That request does not exist.")
    if args.command == "approve":
        out(f"{row['summary']}\n{json.dumps(json.loads(row['detail'])['input'], indent=2)}")
        if not yes("Approve exactly this?"):
            return out("Left waiting.")
    out(approvals.decide(args.id, args.command == "approve", "terminal")["status"])


def cmd_case(args):
    config = core.load_config()
    action = args.action
    if action == "list":
        for c in cases.all_cases():
            state = "open" if cases.is_open(c["id"]) else "locked"
            extra = f", delete after {c['delete_after'][:10]}" if c["delete_after"] else ""
            out(f"{c['id']}: {c['client']} ({c['status']}, {state}, cloud AI {'on' if c['cloud_ai'] else 'OFF'}{extra})")
        return None if cases.all_cases() else out("No cases yet. Start one with: zro case new NAME")
    if action == "lock-all":
        busy = cases.lock_all()
        return out(f"Still in use: {', '.join(busy)}" if busy else "All cases are locked.")
    if not args.id:
        raise core.ZroError("Which case?")
    if action == "new":
        client = args.client or ask("Client name:")
        proof = args.authorization or ask("Written authorization (contract, SOW or email reference; blank if not yet):")
        cases.create(args.id, client, proof, args.scope or [])
        out(f"Created and opened at {cases.mount_point(args.id)}")
        out("Update your recovery kit so this case can be recovered: zro keys export FILE")
    elif action == "open":
        out(str(cases.open_case(args.id)))
    elif action == "lock":
        cases.lock(args.id)
        out("Locked.")
    elif action == "authorize":
        cases.set_authorization(args.id, args.authorization or ask("Contract, SOW or email reference:"))
        out("Saved.")
    elif action == "close":
        record = cases.close(args.id, int(config["retention"]["days"]))
        out(f"Closed and locked. It can be deleted from {record['delete_after'][:10]}.")
    elif action == "reopen":
        cases.reopen(args.id)
        out("Active again. The deletion date is cleared.")
    elif action == "no-cloud":
        result = cases.cloud_off(args.id)
        out(f"Cloud AI is off for {args.id}. Deleted {result['local_transcripts_deleted']} transcript folders on this PC.")
        out("Only you can delete what the AI companies hold:")
        for number, text in enumerate(result["steps"], 1):
            out(f"  {number}. {text}")
    elif action == "purge":
        out(f"This permanently deletes {args.id}, its key and its backups. It cannot be undone.")
        result = retention.purge(args.id, ask(f"Type {args.id} to confirm:"), config)
        out("Deleted.")
        if result["backups_waiting"]:
            out(f"Will be cleared at the next backup: {', '.join(result['backups_waiting'])}")
        if result["kit_warning"]:
            out("Your recovery kit still holds the old key. Export a new kit and destroy the old copy.")


def cmd_scope(args):
    case_id = args.case or os.environ.get("ZRO_CASE", "")
    if not case_id:
        raise core.ZroError("Which case? Use --case NAME.")
    if args.action == "add":
        cases.add_scope(case_id, args.target or ask("Target:"))
    elif args.action == "remove":
        cases.remove_scope(case_id, args.target or ask("Target:"))
    record = cases.load(case_id)
    out(f"Authorization: {record['authorization'] or 'none recorded'}")
    out("\n".join(record["scope"]) or "No targets yet.")


def cmd_evidence(args):
    if args.action == "add":
        if not args.file:
            raise core.ZroError("Which file?")
        entry = evidence.add(args.case, Path(args.file), args.note or ask("What is this and where did it come from?"))
        out(f"{entry['number']:04d}  {entry['file']}\nSHA-256  {entry['sha256']}\nHead     {entry['hash']}")
    elif args.action == "list":
        for e in evidence.entries(args.case):
            out(f"{e['number']:04d}  {e['added']}  {e['sha256'][:16]}  {e['file']}  {e['note']}")
    else:
        result = evidence.verify(args.case, args.head or "")
        out(f"{result['entries']} entries. Head {result['head'] or 'none'}")
        for problem in result["problems"]:
            out(f"PROBLEM  {problem}")
        out("Everything matches." if result["ok"] else "Do not rely on this evidence until each problem is explained.")
        return 0 if result["ok"] else 1


def cmd_report(args):
    if args.action == "new":
        return out(f"Fill in {report.start(args.case)}, then run: zro report build {args.case}")
    if args.action == "sample":
        return out(str(report.build_file(core.SHARE / "reports/sample.json", Path(args.output or "sample-report.pdf"), args.style)))
    out(str(report.build(args.case, args.style)))


def cmd_tool(args):
    if args.action == "list":
        for name, (label, *_ ) in tools.BOXES.items():
            state = {True: "ready", False: "not built", None: "needs admin to check"}[tools.installed(name)]
            out(f"{name:<10} {label} ({state})")
        return out(f"Full systems: {', '.join(tools.DISTROS)}  ->  zro tool system NAME")
    if not args.name:
        raise core.ZroError("Which one?")
    if args.action == "build":
        return tools.exec_steps([tools.build_command(args.name)])
    if args.action == "system":
        return tools.exec_steps(tools.distro_command(args.name))
    if args.case:
        out(tools.scope_note(args.case))
    return tools.exec_steps([tools.run_command(args.name, args.case or "", args.command_line)])


def cmd_app(args):
    if args.action == "list":
        have = apps.installed()
        for app in apps.catalog():
            out(f"{'*' if app['id'] in have else ' '} {app['id']:<20} {app['name']}: {app['about']}")
        return out("* installed")
    if not args.name:
        raise core.ZroError("Which app?")
    apps.change(args.name, args.action == "remove")


def cmd_brief(args):
    if args.action == "run":
        found = brief.run(core.load_config(), False if args.no_ai else None)
        core.notify("Your daily report is ready", f"{sum(map(len, found['topics'].values()))} items. Open it in the Command Center.")
        return out(str(brief.folder() / f"{found['day']}.md"))
    found = brief.latest()
    out(brief.as_markdown(found) if found else "No report yet. Make one with: zro brief run")


def cmd_backup(args):
    config = core.load_config()
    if args.action == "setup":
        for name, hint in (("local", "folder on a second drive, for example /run/media/you/Backup/zro"),
                           ("offsite", "folder on the drive you keep elsewhere"),
                           ("cloud", "for example s3:https://s3.us-east-2.amazonaws.com/BUCKET")):
            current = config["backup"]["targets"][name]
            repo = ask(f"{name} ({hint}){f' [{current}]' if current else ''}, blank to skip:")
            if not repo:
                continue
            if name == "cloud" and repo.startswith("s3:"):
                import getpass
                for key, label in (("AWS_ACCESS_KEY_ID", "access key ID"), ("AWS_SECRET_ACCESS_KEY", "secret access key")):
                    value = getpass.getpass(f"  Backup user's {label} (hidden, blank to keep):").strip()
                    if value:
                        core.secret_set(f"backup/{key}", value, f"CyberZro backup {label}")
            out(f"Ready: {backup.setup(name, repo)}")
        out("Now export your recovery kit and keep it away from this PC: zro keys export FILE")
    elif args.action == "run":
        results = backup.run_backup(config)
        for name, r in results.items():
            out(f"{name}: {r['message']}")
        failed = [n for n, r in results.items() if not r["ok"] and r["message"] != "Drive not connected."]
        if failed:
            core.notify("Backup failed", ", ".join(failed), urgent=True)
            return 1
        if not any(r["ok"] for r in results.values()):
            core.notify("No backup was made", "No backup drive is connected.", urgent=True)
            return 1
    elif args.action == "restore":
        name = args.target or ask("Restore from which place (local, offsite or cloud)?")
        r = backup.restore(config, name, Path(args.to or core.HOME / f"Restored-{core.stamp()[:10]}").expanduser().absolute())
        out(f"Your files from {r['made']} are in {r['folder']}. Move back what you need.")
        out(f"Client cases restored: {', '.join(r['cases']) or 'none'}.")
        if r["kept"]:
            out(f"Already on this PC, so left alone: {', '.join(r['kept'])}.")
        if r["no_key"]:
            out(f"No key yet for: {', '.join(r['no_key'])}. Run: zro keys import FILE")
    else:
        name = args.target or next(iter(backup.targets(config)), "")
        r = backup.test_restore(config, name)
        out(f"Restored {r['matching'] + r['changed_since']} files from {name}. {r['matching']} match the live copy, "
            f"{r['changed_since']} changed since.")


def cmd_keys(args):
    path = Path(args.file or ask("File:"))
    if args.action == "export":
        out(f"Saved {backup.export_kit(path)}. Keep it on a USB stick away from this PC, and remember its password.")
    else:
        out(f"Restored keys for: {', '.join(backup.import_kit(path))}")


def cmd_retention(_):
    found = retention.daily(core.load_config())
    for c in found["due"]:
        out(f"Ready to delete: zro case purge {c['id']}")
    for c in found["warn"]:
        out(f"{c['id']} can be deleted in {c['days_left']} days.")


def cmd_vpn(args):
    if args.action == "status":
        return out(status.vpn_check()["detail"])
    if args.action == "import":
        return out(vpn.import_config(Path(args.value or ask("WireGuard file:"))))
    out(vpn.helper(args.action, *([args.value or "10"] if args.action == "pause" else [])))


def cmd_local(args):
    model = core.load_config()["assistant"]["local_model"]
    if args.action == "start":
        os.execvp("systemctl", ["systemctl", "--user", "start", "zro-ollama.service"])
    if args.action == "stop":
        os.execvp("systemctl", ["systemctl", "--user", "stop", "zro-ollama.service"])
    subprocess.run(["systemctl", "--user", "start", "zro-ollama.service"], check=True)
    out(f"{model} is a large download. Check your free space first.")
    os.execvp("podman", ["podman", "exec", "-it", "zro-ollama", "ollama", "pull", model])


def cmd_security(args):
    if args.action == "disk-key":
        os.execvp("sudo", ["sudo", str(core.LIBEXEC / "zro-disk-key")])
    target = core.HOME / ".config/Yubico/u2f_keys"
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    out("Touch your security key when it blinks.")
    line = core.run(["pamu2fcfg", *(["-n"] if target.exists() else [])], timeout=60).stdout.strip()
    core.write_private(target, (target.read_text().rstrip("\n") if target.exists() else "") + line + "\n")
    out("Saved. To let the key replace your password for sudo, run:\n  sudo authselect enable-feature with-pam-u2f\n"
        "Keep a root terminal open while you test it in a second one.")


def cmd_phone(args):
    config = core.load_config()
    if args.action == "on":
        settings = phone.enable(config, args.server)
        out("In the ntfy app, subscribe to this topic. Treat it like a password:")
        out(f"  {settings['server']}/{settings['topic']}")
    else:
        config["phone"].update(enabled=False, topic="", reply_topic="")
        core.save_config(config)
        (core.CONTROL / "phone.json").unlink(missing_ok=True)
        out("Phone approvals are off.")


def cmd_doctor(_):
    cmd_status(argparse.Namespace(json=False))
    out()
    for name in ("claude", "codex", "agy", "podman", "restic", "gocryptfs", "nft", "secret-tool", "weasyprint", "konsole",
                 "distrobox", "uvx", "npm", "gh"):
        out(f"{'ok   ' if shutil.which(name) else 'MISSING'} {name}")


def cmd_setup(_):
    """Everything that needs a person or an account. Safe to run again."""
    out("CyberZro setup. Each step can be skipped and run again later.")
    out("\nKeys are kept in KWallet, which opens when you sign in.")
    if core.have("plasma-apply-lookandfeel") and yes("Use the CyberZro desktop look? This resets your panel layout."):
        step("Desktop look", ["plasma-apply-lookandfeel", "--apply", "com.cyberzro.zro.desktop", "--resetLayout"],
             ["kwriteconfig6", "--file", "konsolerc", "--group", "Desktop Entry", "--key", "DefaultProfile", "CyberZro.profile"])
    if not core.have("brew"):
        raise core.ZroError("Homebrew is not ready yet. Sign out, sign in and run this again.")
    if yes("Install the daily tools: Claude Code, Codex, Antigravity, VSCodium and the Claude and ChatGPT apps?"):
        for app_id in ("claude-code", "codex", "antigravity-cli", "antigravity", "vscodium", "claude-desktop", "chatgpt"):
            try:
                apps.change(app_id)
            except core.ZroError as exc:
                out(str(exc))
    if core.have("npm") and yes("Install screen control for Zro? It stays off until you turn it on in Settings."):
        step("Screen control", ["npm", "install", "--prefix", str(core.HOME / ".local/share/zro-tools"), "--no-fund",
                                "--no-audit", "@avifen/computer-use-linux@0.7.75"])
    for name, command in (("Claude", ["claude", "auth", "login"]), ("ChatGPT", ["codex", "login"]), ("Gemini", ["agy"])):
        if core.have(command[0]) and yes(f"Sign in to {name} now?"):
            step(f"{name} sign-in", command)
    config = core.load_config()
    for plan in config["budget"]["subscriptions"]:
        if plan["monthly_usd"] is None:
            price = ask(f"What do you pay for {plan['name']} each month, in dollars? Blank to skip:").lstrip("$")
            if price:
                try:
                    plan["monthly_usd"] = float(price)
                except ValueError:
                    out("That was not a number, so it was skipped.")
    core.save_config(config)
    if yes("Set up the local backup model? It is a download of about 36 GB."):
        step("Local model", ["/usr/bin/zro", "local", "pull"])
    if yes("Set up the VPN now? You need a WireGuard file from your provider."):
        step("VPN", ["/usr/bin/zro", "vpn", "import"])
    if yes("Set up backups now? Plug the backup drive in first."):
        step("Backups", ["/usr/bin/zro", "backup", "setup"])
    out("\nDone. Press Meta+Z to open the Command Center, or run 'zro status' to see what is left.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="zro", description="CyberZro OS tools")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name, function, text):
        item = sub.add_parser(name, help=text, description=text)
        item.set_defaults(function=function)
        return item

    add("setup", cmd_setup, "First-time setup: apps, sign-ins, VPN, backups")
    add("status", cmd_status, "What is working and what needs attention").add_argument("--json", action="store_true")
    add("doctor", cmd_doctor, "Status plus a check of every tool")
    p = add("center", cmd_center, "Open the Command Center")
    p.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--print-url", action="store_true", help=argparse.SUPPRESS)
    p = add("ask", cmd_ask, "Talk to Zro in the terminal")
    p.add_argument("--case")
    p.add_argument("--local", action="store_true")
    p.add_argument("prompt", nargs="*")
    p = add("consult", cmd_consult, "Get a second opinion from ChatGPT or Gemini")
    p.add_argument("who", choices=["chatgpt", "gemini"])
    p.add_argument("question", nargs="+")
    add("approvals", cmd_approve, "List waiting requests")
    for name in ("approve", "deny"):
        add(name, cmd_approve, f"{name.title()} one request").add_argument("id")
    p = add("case", cmd_case, "Client workspaces")
    p.add_argument("action", choices=["list", "new", "open", "lock", "lock-all", "authorize", "close", "reopen", "no-cloud", "purge"])
    p.add_argument("id", nargs="?")
    p.add_argument("--client")
    p.add_argument("--authorization")
    p.add_argument("--scope", nargs="*")
    p = add("scope", cmd_scope, "Authorized targets for a case")
    p.add_argument("action", nargs="?", default="list", choices=["list", "add", "remove"])
    p.add_argument("target", nargs="?")
    p.add_argument("--case")
    p = add("evidence", cmd_evidence, "Evidence ledger")
    p.add_argument("action", choices=["add", "list", "verify"])
    p.add_argument("case")
    p.add_argument("file", nargs="?")
    p.add_argument("--note")
    p.add_argument("--head", help="the head hash you wrote down earlier")
    p = add("report", cmd_report, "Client reports")
    p.add_argument("action", choices=["new", "build", "sample"])
    p.add_argument("case", nargs="?", default="")
    p.add_argument("--style", choices=list(report.STYLES), default="signal")
    p.add_argument("--output")
    p = add("tool", cmd_tool, "Security toolboxes")
    p.add_argument("action", choices=["list", "build", "run", "system"])
    p.add_argument("name", nargs="?")
    p.add_argument("--case")
    p.add_argument("command_line", nargs=argparse.REMAINDER, metavar="-- COMMAND")
    p = add("app", cmd_app, "Install and remove apps")
    p.add_argument("action", choices=["list", "install", "remove"])
    p.add_argument("name", nargs="?")
    p = add("brief", cmd_brief, "Daily report")
    p.add_argument("action", nargs="?", default="show", choices=["show", "run"])
    p.add_argument("--no-ai", action="store_true")
    p = add("backup", cmd_backup, "Backups")
    p.add_argument("action", choices=["setup", "run", "test", "restore"])
    p.add_argument("target", nargs="?", help="local, offsite or cloud")
    p.add_argument("--to", help="new folder for your restored files")
    p = add("keys", cmd_keys, "Recovery kit")
    p.add_argument("action", choices=["export", "import"])
    p.add_argument("file", nargs="?")
    add("retention", cmd_retention, "Cases near their deletion date")
    add("budget", cmd_budget, "AI spending this month")
    p = add("vpn", cmd_vpn, "VPN and kill switch")
    p.add_argument("action", choices=["status", "import", "on", "off", "pause"])
    p.add_argument("value", nargs="?")
    p = add("local", cmd_local, "Local AI model")
    p.add_argument("action", choices=["start", "stop", "pull"])
    p = add("security", cmd_security, "Security keys")
    p.add_argument("action", choices=["disk-key", "login-key"])
    p = add("phone", cmd_phone, "Phone approvals for routine actions")
    p.add_argument("action", choices=["on", "off"])
    p.add_argument("--server")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "command_line", None) and args.command_line[0] == "--":
        args.command_line = args.command_line[1:]
    try:
        return args.function(args) or 0
    except core.ZroError as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
