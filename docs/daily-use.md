# Daily use

Press **Meta+Z** for the Command Center. Everything in it also works in a terminal. `zro --help` lists the commands.

## Zro

Ask on **Home** or with `zro ask "..."`. Zro can read your files and system, write code, use the browser and terminal, and start helpers for research, coding, writing, system work and security analysis.

| Zro wants to | What happens |
|---|---|
| Read a file, check status, search | It goes ahead |
| Change files in your Zro folder | It goes ahead |
| Change anything else, or run a program | It asks |
| Use admin rights, delete, send, spend, publish or scan a target | It asks for your password |
| Read passwords, keys or another client's folder | It is refused |

No answer means no. Zro never sees your password.

- **Screen control** is off. Turn it on in Settings when you need it. While it is on, every approval needs your password.
- **Phone approvals** are off. `zro phone on` allows routine approvals from the ntfy app. Password approvals stay on the PC.
- **The limit** counts your plan prices plus billed usage. At $300 Zro uses the local model. It cannot stop charges in other apps.
- **A second opinion** from ChatGPT or Gemini: `zro consult --help`.

These rules cover Zro only. Claude Code, Codex and Antigravity use their own permission settings when you open them yourself.

## Client cases

1. **New case**: name, client, the written authorization, and the targets.
2. Work with the case unlocked. Pick it under **Work in** when you ask Zro or open a toolbox.
3. Add evidence: `zro evidence add CASE FILE`. Each file is hashed and chained to the one before. Email the head hash to yourself or the client, so later changes can be proven.
4. **Build report** makes the PDF. `zro report new CASE` creates the file to fill in. Styles are `signal`, `ledger` and `brief`.
5. **Lock** when you stop. **Close** when the job ends.

A closed case can be deleted after 90 days. You get a reminder and must type its name. Nothing is deleted without you. If you used the AWS template, the cloud keeps deleted files for up to 14 more days.

If a client does not want cloud AI, choose **Turn cloud AI off**. That case then uses only the local model, and its chats on this PC are deleted. You also get the steps to delete what the AI companies hold.

## Security tools

Build a toolbox once, then open it. The first build downloads several gigabytes. Forensics has no network. Wireless needs your password because it uses the adapter and radio directly, and it never sees client folders.

Toolboxes do not block targets outside the authorized scope. Check the target before you run anything.

`zro tool system kali`, `blackarch` or `parrot` opens a full system for anything not in the sets.

## Apps

**Apps** has one list for every store. For anything else, open Bazaar, the app store.

Skip `ujust dx-group`, the Aurora step for developers. It adds you to the docker group, which gives every program you run full control of the PC. Use `podman` instead; it takes the same commands.

**n8n** runs free on this PC and only while you start it. Its [community license](https://docs.n8n.io/n8n-community-license/community-license/license-faq) allows your own business use. It cannot receive webhooks from the internet, so keep those in Make.

## VPN

`zro vpn status`, `zro vpn pause 10` for hotel or airport sign-in pages, and `zro vpn off`. If the VPN drops, internet traffic stops until it returns. Local devices such as printers still work.

## Updates

Updates download by themselves and apply when you restart. If one causes trouble, pick the older entry at startup or run `sudo bootc rollback`.

GitHub [pauses scheduled builds](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) in a public repository after 60 days without activity. Updates then stop. Home warns you after 14 days. To restart them, open **Actions**, enable **Build system** and run it.
