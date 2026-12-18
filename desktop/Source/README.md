# Mzeka Desktop v0.0.23

## Install

Close any running copy of Mzeka before installing. On Windows 10 or 11 x64 run **Mzeka-Setup.exe**. Windows may warn about the unsigned installer. On 64-bit Linux Mint or Debian open **mzeka-desktop_0.0.23_amd64.deb** with the package installer. The first Linux launch needs internet access to prepare the runtime. Music, playlists and preferences stay in your user profile.

## Run from this source archive

Extract the archive first. The Windows source launcher **Start from source.cmd** needs Python 3.11–3.14 and installs the dependencies in a private virtual environment. On Linux Mint, open a terminal in Source and run `bash install.sh`. The source launchers need internet access for initial setup. See **Guide.md** for the controls and new features.

## Keeping your library

Back up the Music/Sonora and .sonora folders before changing computers. Skip the bin and stream_cache subfolders. Linked music stays at its original absolute path. Keep the original folders and drives available or add them again from All Medias. If you prefer to keep the original tags and covers untouched, clear the checkbox for writing tags when adding a folder or choose to copy files.

## Development and verification

Install the dependencies in requirements.txt. Run the following offline checks from the root of the source archive.

```sh
python -I -B Tests/smoke.py
python -I -B Tests/features.py
python -I -B Tests/roundtrip.py
python -I -B Tests/live_eq.py
python -I -B Tests/export_quality.py
```

Tests use temporary profiles and generated audio. Provider responses and network transfers are simulated. The round-trip check runs the real metadata, FFmpeg conversion, file saving, Qt decoding and session restore paths.

The Tools folder includes the packaging scripts. Rebuilding the binary installers also requires the earlier runtime snapshots, which are separate from this source ZIP. The parent directory of this release must contain the original v0.0.18 portable Mzeka.exe for the Windows build and Releases/Mzeka-Desktop-v0.0.17-Windows-x64.zip for Debian. Both builders verify the snapshot hash before use.
