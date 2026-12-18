# Working on Mzeka Desktop

[Overview](../README.md) · [Source](../desktop/Source) · [Tests](../desktop/Tests) · [Packaging](../desktop/Tools)

The Windows and Linux builds share a Python application. PySide6 provides the interface and Qt multimedia playback. The audio engine also uses FFmpeg for conversion and processing. Mutagen handles tags and artwork. yt-dlp resolves supported online sources, with a JavaScript runtime for providers that require it.

This repository contains the desktop sources, tests, packaging scripts and documentation. The mobile apps are distributed as preview packages through Releases. Their source, signing identities, local databases and private build records stay outside this history.

## Run from source

Clone using a GitHub account that has access. You can also download and extract the GitHub source archive.

```bash
git clone https://github.com/reeaada/Mzeka.git
cd Mzeka
```

**Windows** · Install 64-bit Python 3.11–3.14 and make sure `python --version` works. Open `desktop/Source/Start from source.cmd`. The first run creates a virtual environment and installs [the Python dependencies](../desktop/Source/requirements.txt). Keep the source tree together.

**Linux Mint** · From the repository root, run the following as your normal user. The installer lists missing system packages and asks before installing them. It also creates a user-level launcher.

```bash
cd desktop/Source
bash install.sh
```

To run the source tree directly with the required libraries installed, use `bash start.sh` in that directory. For the packaged player follow the [DEB guide](LINUX.md).

## Where to start

| Under desktop/Source/app | Responsibility |
| --- | --- |
| core.py, transfers.py, export_media.py | Search, provider resolution, transfers and conversion |
| catalog.py, metadata.py | Local scans, deduplication, sorting, tags and covers |
| audio.py | Playback decks, processing and crossfade |
| window.py, studio.py, full_player.py | Library, controls and player views |
| theme.py, widgets.py, features.py, cover_editor.py | Styling, reusable controls, settings and image editing |

## Desktop checks

Run from the repository root in an environment with the desktop dependencies and FFmpeg available. These scripts create temporary profiles and test media. The tests use simulated provider responses. They cannot confirm current online availability.

```bash
python -I -B desktop/Tests/smoke.py
python -I -B desktop/Tests/features.py
python -I -B desktop/Tests/roundtrip.py
python -I -B desktop/Tests/live_eq.py
python -I -B desktop/Tests/export_quality.py
```

## Rebuilding the packaged installers

Running from source does not require the old installers. The exact packaging scripts do require earlier, hash-checked runtime snapshots. They are not part of this source repository. The Windows builder expects `Mzeka.exe` v0.0.18 in the directory containing `desktop`. The Debian builder expects `Releases/Mzeka-Desktop-v0.0.17-Windows-x64.zip` in that same parent directory. Ask the maintainer for matching inputs. Do not disable digest checks or substitute another release.

## Third-party components

- [Inter](../desktop/Source/app/fonts/LICENSE.txt) includes its SIL Open Font License.
- [Qt for Python](https://doc.qt.io/qtforpython-6/), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [Mutagen](https://github.com/quodlibet/mutagen), [FFmpeg](https://ffmpeg.org/), [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) and [Node.js](https://nodejs.org/) have their own terms. See the dependency files, package notices and upstream projects for the versions you use.
- The repository owner has not selected a license for the original Mzeka code or artwork. Review dependency licenses and distribution requirements with the maintainer before sharing builds outside this private group.
