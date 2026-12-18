# Install on Linux Mint or Debian

[Overview](../README.md) · [Download the DEB](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/mzeka-desktop_0.0.23_amd64.deb) · [Help](HELP.md)

**Desktop 0.0.23 · amd64 / x86-64**

Use the DEB on a 64-bit Intel or AMD desktop. Linux Mint 21/22 and Debian 12/13 are the intended targets. Allow about **1.5 GB of temporary space** and internet access for the initial setup. Close any running copy of Mzeka first.

## Check your computer

Open Terminal with **Ctrl+Alt+T** on Mint.

```bash
dpkg --print-architecture
df -h "$HOME"
```

The first command must report **amd64**. If you see **arm64**, **armhf** or **i386**, stop. This package does not target that processor.

## Install the package

Sign in to GitHub, download the DEB and [check the file](HELP.md#verify-your-download). Choose one installation method.

**Graphical** · Open Downloads in the file manager. Double-click the DEB or choose **Open With → Package Installer**. Check the package name and version, select **Install Package** and authenticate when prompted.

**Terminal** · Open a terminal in the directory containing the DEB. If your browser used the standard Downloads folder, use the following commands.

```bash
cd "$HOME/Downloads"
sudo apt update
sudo apt install ./mzeka-desktop_0.0.23_amd64.deb
```

The `./` tells APT to use your downloaded file. Review the proposed package changes before accepting.

## First launch

1. Open **Sound & Video → Mzeka** or run `/usr/bin/mzeka-desktop`.
2. Select **Set up Mzeka**. The helper downloads the runtime into your user cache and checks its components. If interrupted, retry to reuse completed components.
3. Add music in **All Medias**. Play a local track once, disconnect and play it again.

> [!WARNING]
> Run the player and the setup helper as your normal user. Use administrator privileges only for the package manager. Launching the player with `sudo` can create files your regular account cannot use.

## Diagnose a problem

| Problem | Action |
| --- | --- |
| APT cannot find the local file | Open a terminal in the download folder and check the exact filename with `ls -l *.deb`. |
| Missing dependencies | Confirm your distribution and architecture, refresh APT and read the dependency error. Avoid forcing a package intended for another release. |
| First launch appears stuck | Run `mzeka-desktop --prepare` to follow setup in Terminal. Check free space and connectivity. |
| The wrong version opens | An older ZIP may have installed a second shortcut. Run `/usr/bin/mzeka-desktop --version` and use the absolute path above. |
| Playback or startup fails | Run `mzeka-desktop --check` after setup. Logs are under `${XDG_CACHE_HOME:-$HOME/.cache}/mzeka-desktop/`. Remove identifying details before sharing an excerpt. |

## Update or uninstall

For an update, close the app and run `sudo apt install ./new-package.deb` with the actual new filename. Back up the Sonora music folder, `~/.sonora` and any linked files first.

To remove the player, use the package manager or run `sudo apt remove mzeka-desktop`. To reclaim its downloaded runtime as well, close Mzeka and run `mzeka-desktop --clear-runtime` as your normal user **before** removing the package. Music and settings stay in your profile.

For a source installation, follow [Development](DEVELOPMENT.md) instead. Avoid installing both variants unless you need separate launchers.
