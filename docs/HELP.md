# Verification, privacy and troubleshooting

[Overview](../README.md) · [Feature guide](FEATURES.md) · [Windows](WINDOWS.md) · [Linux](LINUX.md) · [iPhone](IPHONE.md) · [Android](ANDROID.md)

## Verify your download

Download **[SHA256SUMS.txt](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/SHA256SUMS.txt)** alongside the installer from the same [release](https://github.com/reeaada/Mzeka/releases/tag/preview-2026-12-18). Compare the entire 64-character hash for your exact filename.

**PowerShell** · Open PowerShell in the download folder. Substitute the APK or IPA filename if appropriate.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\Mzeka-Windows-v0.0.23-Setup.exe'
Get-Content -LiteralPath '.\SHA256SUMS.txt'
```

**Linux** · Run from the folder containing both files.

```bash
sha256sum mzeka-desktop_0.0.23_amd64.deb
grep 'mzeka-desktop_0.0.23_amd64.deb$' SHA256SUMS.txt
```

> [!CAUTION]
> If the hashes differ, do not install the file. Download it again from the intended release. A checksum can detect damage or a mismatched download. It cannot prove that the publisher is trustworthy.

## Storage and backups

| Platform | What to keep |
| --- | --- |
| Windows | Use **Music folder** to find the Sonora library. Back up that folder and `%USERPROFILE%\.sonora`, including fallback downloads. |
| Linux | Back up the Sonora folder in your Music directory and `~/.sonora`. An existing `~/Music/Sonora` may take priority. |
| iPhone | Use the track menu → **Save to Files** and choose a destination outside Mzeka before reinstalling. |
| Android | Share important local files to storage outside Mzeka before uninstalling or clearing app storage. |

Close the desktop app before copying its library. Linked imports depend on the original files. Back those up separately and keep their paths stable. Audio exports alone do not preserve the playlist database. Libraries are independent across devices.

On desktop, **Delete all downloads** can include songs hidden by an active search. Leave **Include other local audio files** unchecked unless you intend to remove those too. Review the count before confirming. If you remove a linked song from the library, the original file remains on disk.

## Network and privacy

- You can listen to local files offline. Setup, online search, streams, artwork, downloads and some metadata lookups use the network. iPhone signing and renewal also need connectivity.
- Online searches and pasted links go to the relevant providers. Lyrics lookup can send the artist and title to LRCLIB. Use local LRC files or embedded lyrics when available. Mobile users can turn off optional online lyric saving in Settings.
- Treat URLs containing tokens or query parameters as private. Never share account credentials, device identifiers, signing profiles, app databases or unredacted logs.

## Quick fixes

| Symptom | Check |
| --- | --- |
| A playlist fails in Airplane Mode | A playlist may contain only links. Download the track, wait for completion and play it in All Medias. |
| A local song disappears | Reconnect the drive or restore folder permissions and rescan. Check the fallback music folder on desktop. |
| A download gets stuck near the end | Video merging, tagging and WAV conversion need local time and temporary space. Check the job status and available storage before retrying. |
| Wrong song from a Spotify link | Search by artist and title, preview the result and save the correct recording. |
| No lyrics or artwork | Check spelling and connectivity. Look for a matching `.lrc` or image beside the track. Some songs have no available match. |
| EQ sounds distorted | Reduce the preamp or try Flat. Test with a saved song. Device and streaming support varies. |
| GitHub returns 404 | Sign in with the invited account, accept its repository invitation and open [Releases](https://github.com/reeaada/Mzeka/releases). |

## Reporting a bug

Open a [private repository issue](https://github.com/reeaada/Mzeka/issues/new) with the app version, OS version, device type, reproduction steps, expected result and actual result. Mention whether playback was local or streamed. Use a short, redacted error excerpt. Anyone with repository access may be able to see the report.
