<p align="center"><img src="desktop/Source/app/assets/app_icon.png" width="88" alt="Mzeka’s red and white mark"></p>
<h1 align="center">Mzeka</h1>
<p align="center"><strong>Your music, offline.</strong><br>Windows · Linux · iPhone · Android</p>
<p align="center"><a href="https://github.com/reeaada/Mzeka/releases/tag/preview-2026-12-18">Downloads</a> · <a href="docs/FEATURES.md">Features</a> · <a href="docs/IPHONE.md">iPhone setup</a> · <a href="docs/HELP.md">Help &amp; privacy</a> · <a href="docs/DEVELOPMENT.md">Source code</a></p>

## Why I built Mzeka

I wanted to put my phone in airplane mode, open a playlist and hear the music I saved. No ads, no subscription and no need to keep a computer running. I also wanted my own files, cover art and playlists to live together, whether I was listening at my desk or on the way out.

Mzeka started as a desktop player. The Windows and Linux versions share a Python and Qt codebase. The iPhone and Android apps use native playback and storage on each phone. Each device keeps its own library. You can start with files you already own or save permitted tracks from supported online sources.

## Get the app

Sign in to GitHub with an account that has access to this private repository. Open the [release](https://github.com/reeaada/Mzeka/releases/tag/preview-2026-12-18) and expand **Assets**. Pick the file for your device. GitHub’s **Source code** archives contain the desktop project and these guides.

| Device | Package | Setup |
| --- | --- | --- |
| Windows 10 or 11, x64 | [Windows setup · 0.0.23](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/Mzeka-Windows-v0.0.23-Setup.exe) | [Install, update or remove](docs/WINDOWS.md) |
| Linux Mint or Debian, amd64 | [Debian package · 0.0.23](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/mzeka-desktop_0.0.23_amd64.deb) | [Graphical and terminal setup](docs/LINUX.md) |
| iPhone, iOS 16+ | [iPhone preview · 0.1.2](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/Mzeka-0.1.2.ipa) | [Sign on Windows and install over USB](docs/IPHONE.md) |
| Android 9+, ARM64 or ARMv7 | [Android preview · 0.1.0](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/Mzeka-Android-v0.1.0.apk) | [Install the APK](docs/ANDROID.md) |

> [!IMPORTANT]
> The phone apps are in development. Only the desktop source is included. The iPhone package needs signing before it will open. With a free Apple Account, plan to refresh it every seven days. Back up important files before replacing any build.

## Start listening

1. **Add music.** In **All Medias**, import a file or folder. For a first try, choose a copy if offered so your original stays untouched.
2. **Build a playlist.** Tap the heart to save a favorite, or add a track to a named playlist. You can keep online links in a playlist before downloading.
3. **Take it offline.** Choose a track that you have permission to save and use its download arrow. Wait for the transfer and conversion to finish. A heart alone stores a favorite, not the audio.
4. **Check before leaving.** Disconnect from the internet, open **All Medias** and start the saved song. A linked file must still be on an accessible drive or device.

## What you can do

| | |
| --- | --- |
| **Library** | Search locally, rescan folders, read metadata, display cover art and sort tracks. |
| **Playlists** | Create playlists, pick covers, pin favorites in Liked Songs and download a batch. |
| **Listening** | Drag the queue into order, play a track next, use shuffle and repeat, or resume from a saved position. |
| **Sound** | Adjust a ten-band equalizer, try presets, normalize volume and blend tracks with crossfade. |
| **Lyrics** | Read timed or plain lyrics and jump to a line when timestamps are available. |
| **Downloads** | Track progress, speed and time left. Cancel a job or retry one that failed. |

Read the [feature guide](docs/FEATURES.md) for platform differences, supported sources and formats. The [desktop manual](desktop/Source/Guide.md) includes keyboard shortcuts and playback controls.

> [!WARNING]
> Use media you own or have permission to save. Online providers can limit access or change how they work. Public Spotify links are used to look up track names and match recordings elsewhere. Always check the artist and version before saving.

## Project files

- [Desktop source](desktop/Source) · [Tests](desktop/Tests) · [Packaging tools](desktop/Tools)
- [Run from source](docs/DEVELOPMENT.md) · [Verify a download and protect your library](docs/HELP.md)
- [Report an issue privately](https://github.com/reeaada/Mzeka/issues) with your platform, version and steps to reproduce. Remove personal information and access codes from screenshots.

**Made by 2R** · [@reeaada](https://www.instagram.com/reeaada/)

The project owner has not selected a distribution license for the original Mzeka code or artwork. Keep this preview within the invited group. Third-party components retain their own [licenses and notices](docs/DEVELOPMENT.md#third-party-components).
