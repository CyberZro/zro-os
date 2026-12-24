# What was tested, and known limits

Tested on December 24, 2026, without a PC like yours. **The finished system has not started on real hardware yet.** That is why the install guide keeps it on a separate drive.

## Tested

| Part | How |
|---|---|
| Rules for Zro, approvals, evidence, retention, spending limit, Command Center | 159 automated tests pass |
| Zro refusing secrets, asking first and obeying a "no" | Claude Code 2.1.358 with a stand-in for the AI model |
| Kill switch | A real Linux firewall in an emulated machine: traffic outside the tunnel was blocked |
| Encrypted client folders | Real gocryptfs folders in the same emulated machine: create, lock, unlock, delete |
| Backup, client removal, recovery kit | Real restic backups, with a second file system standing in for the backup drive |
| Full restore after a drive failure | Keys, settings and files were wiped, then brought back, including an encrypted client folder |
| System build scripts | Ran start to finish in Fedora 45, with stand-ins for Aurora's own files |
| n8n | Started and answered in a container |
| Reports and Command Center pages | Opened and checked by eye |
| GitHub workflows and the AWS template | Syntax checks only |

## Not tested

- The build on the real Aurora image, and starting it on your PC
- The NVIDIA driver, the local model and its speed on your RTX 3090 Ti
- The desktop look in KDE
- A connection to your VPN provider
- Zro on your real Claude plan, and second opinions from ChatGPT or Gemini
- The seven toolboxes. Each is built the first time you open it
- Security key sign-in, phone approvals and backups to AWS
- The Wi-Fi adapter and the software radio

## First-week checks

1. `zro status` shows no unexpected warnings.
2. Run `sudo nmcli connection down zrovpn`. Web pages must stop loading. Run `sudo nmcli connection up zrovpn` to reconnect.
3. Ask Zro to change a file on your Desktop. An approval must appear, and **Deny** must leave the file alone.
4. Create a test case, lock it, and look in `~/Cases`. The folder must be empty.
5. Run `zro backup run`, then `zro backup test`.
6. Restart, pick the older entry in the startup menu, and restart again.

## Known limits

- **The rules cover Zro.** They do not cover Claude Code, Codex or Antigravity when you open them yourself, or a harmful program you run.
- **Screen control is weaker.** Zro then acts through whatever is on screen, so the file rules cannot see each step. Leave it off by default.
- **Scope checks are a safety net.** Zro looks for targets in each command and can miss some. The toolboxes do not check at all.
- **Evidence hashes show edits.** Someone with your unlocked PC could rebuild the whole chain. Send the head hash to someone else to prevent that.
- **An open case is readable** by any program you run. Lock it when you stop.
- **The $300 limit is a count.** It uses the plan prices you enter and what Zro reports. It cannot see or stop charges in other apps.
- **The local model is slower and weaker** than Claude. Very long chats may use normal memory as well as the graphics card.
- **Updates trust your GitHub account.** The system image is not signed. Protect that account with two-factor sign-in.
- **ChatGPT for Linux is a preview**, and the Claude app is packaged by the community for this system. Use the terminal versions if either breaks.
