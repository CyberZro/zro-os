# Install

Use the separate drive until you trust the system. Your current drive stays untouched if you unplug it first.

You need the separate SSD, a USB stick of 16 GB or more, a GitHub account and, if you have them, your security keys.

## 1. Build the system on GitHub

1. Turn on two-factor sign-in for your GitHub account. Whoever controls this account controls what your PC installs.
2. Unzip the CyberZro OS files, open a terminal in the `zro-os` folder and sign in to GitHub. If `gh` is missing, run `brew install gh` first.

   ```
   gh auth login --web --git-protocol https --scopes workflow
   gh auth setup-git
   ```

3. Create a public repository and upload everything:

   ```
   gh repo create zro-os --public --source=. --push
   ```

   A private one needs a registry sign-in on the PC and uses paid storage.

4. Open **Actions** and wait for **Build system** to turn green. If it is red, nothing was published. Open the failed step to see the reason.
5. Open your profile, then **Packages**, **zro-os**, **Package settings**, and set the visibility to **Public**. GitHub [starts new packages as private](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).

A public repository shows everyone the setup and the logo files. It holds no passwords, keys or client data. Keep it that way.

## 2. Install Aurora on the separate drive

1. Download the NVIDIA version from [getaurora.dev](https://getaurora.dev) and write it to the USB stick with Fedora Media Writer, as the [Aurora guide](https://docs.getaurora.dev/guides/install-guide/) describes.
2. Shut down and unplug the drive that holds your current system.
3. In the BIOS, turn Secure Boot on. Start from the USB stick.
4. Pick the separate drive and **tick encryption**. This cannot be added later. The password screen at startup uses a US keyboard layout unless you change it.
5. On the first start, a blue screen offers **Enroll MOK**. Choose it. The password is [`universalblue`](https://docs.getaurora.dev/guides/install-guide/). Without this step the NVIDIA driver does not load.

## 3. Switch to CyberZro OS

Open Konsole and run this with your GitHub name in lowercase:

```
sudo bootc switch ghcr.io/YOUR-NAME/zro-os:latest
systemctl reboot
```

If the new system does not start, choose the older entry in the startup menu. That is plain Aurora, still intact. If it started but you want to go back, run `sudo bootc rollback` and restart.

## 4. First setup

Open **CyberZro Setup** from the start menu, or run `zro setup`. Every step can be skipped and repeated:

1. Desktop look, then the daily apps: Claude Code, Codex, Antigravity, VSCodium, Claude and ChatGPT.
2. Sign in to Claude, ChatGPT and Gemini.
3. What you pay for each plan, so the $300 limit is counted correctly.
4. The local backup model, about 36 GB.
5. The VPN. Download a WireGuard file from your provider first.
6. Backups, then the recovery kit.

Then add your security key to disk unlock. The password keeps working:

```
zro security disk-key
```

**Home** in the Command Center lists what is still missing.

## 5. When you trust it

Reconnect your old drive and copy your files over. Wipe it only after `zro backup test` passes and the recovery kit is on a USB stick.

## Optional: an installer with everything in it

On GitHub, run **Build installer** under **Actions**. It makes a USB image that installs CyberZro OS directly. The steps above do not need it.
