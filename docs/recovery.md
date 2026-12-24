# Backups and recovery

Three things bring everything back: a backup, the recovery kit, and the kit's password. Keep the kit on a USB stick away from this PC, and the password somewhere else.

## Set up

**Two drives.** Run `zro backup setup` with the first drive connected. Repeat with the second, then store it in another place.

**Cloud.** Your AWS credits can cover this.

1. In the AWS console, open CloudFormation in **us-east-2**, choose **Create stack**, and upload `infra/aws-backup.yaml`.
2. When it finishes, copy **BackupAddress** from the Outputs tab.
3. In IAM, open the user from **UserName**, choose **Security credentials**, and create an access key.
4. Paste all three into `zro backup setup`. The key is stored in KWallet.

Set a budget alert in AWS too. Credits expire, and charges start when they do.

**Recovery kit.** Run `zro keys export FILE`. Make a new one after each new client case. Home reminds you.

A daily run at 12:30 backs up to every place that is connected. It covers Documents, Projects, Pictures, Desktop, the Zro folder, settings, keys, n8n and every client case. **Downloads and the local model are not included.**

Test it with `zro backup test`.

## If the drive fails

1. Install as in the [install guide](install.md).
2. Run `zro keys import FILE` with your kit.
3. Run `zro backup setup` with the same backup places.
4. Run `zro backup restore local`, or use `offsite` or `cloud`. Your files arrive in a new `Restored` folder. Client cases go back to their place, still encrypted.

## If you are locked out

| Problem | Way back |
|---|---|
| Security key lost | Wait 15 seconds at startup and type the disk password |
| Disk password forgotten | Use the recovery key you wrote down during `zro security disk-key` |
| Both lost | The drive cannot be opened. Reinstall and restore |
| A new version does not start | Pick the older entry in the startup menu |
| No internet at all | `zro vpn status`, then `zro vpn pause 10` |
| PC stolen | Change your Claude, OpenAI, Google, GitHub and AWS passwords, and delete the AWS access key |
