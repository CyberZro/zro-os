"""One list for every app, whichever store it comes from."""
from __future__ import annotations

import subprocess

from . import core


def catalog() -> list[dict]:
    return core.read_json(core.SHARE / "apps/apps.json", {"apps": []})["apps"]


def find(app_id: str) -> dict:
    for app in catalog():
        if app["id"] == app_id:
            return app
    raise core.ZroError(f"{app_id} is not in the list. Search everything else with the Bazaar app.")


def installed() -> set[str]:
    have: set[str] = set()
    flatpaks = brews = ""
    if core.have("flatpak"):
        flatpaks = core.run(["flatpak", "list", "--app", "--columns=application"], check=False).stdout
    if core.have("brew"):
        brews = core.run(["brew", "list", "-1"], check=False).stdout
    names = set(flatpaks.split()) | set(brews.split())
    for app in catalog():
        if app["source"] == "built-in" or app.get("ref", "").rsplit("/", 1)[-1] in names:
            have.add(app["id"])
        elif app["source"] == "service" and core.run(["systemctl", "--user", "is-active", app["ref"]], check=False).stdout.strip() == "active":
            have.add(app["id"])
    return have


def steps(app: dict, remove: bool = False) -> list[list[str]]:
    source, ref = app["source"], app.get("ref", "")
    if source == "flathub":
        return [["flatpak", "uninstall" if remove else "install", "-y", *([] if remove else ["flathub"]), ref]]
    if source == "homebrew":
        tap = [["brew", "tap", "/".join(ref.split("/")[:2])]] if ref.count("/") == 2 and not remove else []
        return tap + [["brew", "uninstall" if remove else "install", "--cask" if app.get("cask") else "--formula", ref]]
    if source == "service":
        return [["systemctl", "--user", "stop" if remove else "start", ref]]
    raise core.ZroError(f"{app['name']} opens on the web, so there is nothing to install." if source == "web"
                        else f"{app['name']} is part of the system.")


def change(app_id: str, remove: bool = False) -> None:
    app = find(app_id)
    for step in steps(app, remove):
        print("$ " + " ".join(step), flush=True)
        if subprocess.run(step).returncode != 0:
            raise core.ZroError(f"{app['name']} was not {'removed' if remove else 'installed or started'}. The message above says why.")
    if app["source"] == "service":
        print(f"{app['name']} has stopped. Your work is kept." if remove else f"{app['name']} is starting. The first start takes longer. Open {app['url']}")
    else:
        print(f"{app['name']} is {'removed' if remove else 'ready'}.")
