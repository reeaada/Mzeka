# Listen, organize and download

[Overview](../README.md) · [Desktop controls](../desktop/Source/Guide.md) · [Help](HELP.md)

## From a search result to an offline playlist

1. **Find the right recording.** Home searches your local library. Use **Search / Browse** on desktop or **Search** on mobile for online results. Play a preview before choosing between studio, clean, live or remastered versions.
2. **Save a link.** The add-to-playlist button lets you keep a result without downloading it. The heart also adds it to **Liked Songs**, pinned above your playlists.
3. **Save the audio.** Open the playlist and choose the download arrow on a track or in the playlist toolbar. Choose a format once for a batch. Saved and queued entries are skipped. A download indicator distinguishes local copies.
4. **Watch the queue.** The Downloads badge shows active jobs. Up to three jobs can run at once. Progress, transferred bytes, speed and remaining time appear when available. Cancel or retry individual jobs.
5. **Listen offline.** Wait for saving to finish. Open **All Medias** with the network off and play a saved track. Streaming a track once does not guarantee an offline copy.

## Choose a format

| Format | Best for | What happens |
| --- | --- | --- |
| Original · mobile | Avoiding an extra conversion | Keeps the available source format. Playback depends on device codec support. |
| MP3 | Smaller files and wide compatibility | A suitable original MP3 can be preserved. Conversion targets up to 320 kbps. |
| WAV | Uncompressed playback and editing | Uses much more storage. Four minutes of stereo 24-bit PCM at 48 kHz takes about 69 MB. Converting a lossy stream cannot recreate missing detail. |
| MP4 | Keeping video when offered | Separate audio and video streams may need merging. Audio-only sources can produce audio-only MP4 files. Mobile playback focuses on audio. |

The desktop downloader requests the best available source, prefers lossless audio for WAV and can transfer multiple parts in parallel when the server supports it. The network stage can finish before conversion, artwork and tagging. Keep the desktop app open through saving.

## Library and artwork

- **All Medias** indexes local tracks. Desktop scans subfolders for MP3, M4A, FLAC, WAV and Ogg. Use **Rescan** after adding files. Content checks avoid duplicate imports.
- **Link** keeps the song in its original location. **Copy** keeps a separate file in Mzeka. On desktop, clear **Write cleaned tags and artwork to original files** before importing if you want to preserve file contents.
- Desktop reads existing title, artist, album, year and artwork. It cleans common video labels, can split an artist and title, and fills available tags on supported formats. Embedded images take priority over matching folder artwork. Missing covers use a fallback.
- Choose playlist artwork or customize Home’s **Recently Played** banner. On desktop, drag to position, zoom and choose Fill or Fit. Restore the red vinyl cover at any time.

## Playback and sound

- Switch between the main player, mini player and expanded artwork view. Use the seek bar to move through a track. Open **Queue** to view the current song and upcoming tracks.
- Use **Play next** for priority and **Add to queue** to append. Drag to reorder, remove individual tracks or clear the queue. On desktop, Play next takes priority over shuffle. Repeat one keeps the same track until you skip.
- Desktop restores the queue, position, volume, shuffle and repeat state on launch. Playback resumes paused. Seeking on a stream depends on its source.
- On desktop, the library, playlist grid and individual playlists remember their sort choices. Sort by title, artist, date added, duration, play count or last play. Use Manual for playlists where available.
- The desktop EQ has a preamp, ten bands, live adjustments and eight presets. Try Flat, Bass Boost, Treble Boost, Vocal, Rock, Pop, Electronic or Classical. Move a band for Custom. Open the sliders directly in the full player.
- Normalization adjusts playback volume. Desktop targets about −14 LUFS and limits positive gain on high peaks. Crossfade blends the outgoing and next track for up to 12 seconds. Set it to zero to turn it off. Available overlap depends on the next track being ready.
- Time-stamped lyrics follow playback. Select a timed line to seek. Plain lyrics scroll manually. Local lyrics and cached results can work offline. A disabled lyrics control means no text is ready. On desktop, lyrics can fill Home or sit beside the full player artwork.

## Online sources and mobile previews

| Area | What to expect |
| --- | --- |
| YouTube | Search and preview supported recordings. Availability, region, account requirements and provider changes can affect results. |
| Spotify | Public song, album and playlist metadata can be matched to recordings on YouTube. Large lists may be incomplete. Mzeka does not download audio from Spotify. |
| SoundCloud | Add public tracks or sets. On iPhone, playback requires an authorized access token for that session. Saving depends on artist permission. |
| Internet Archive and direct links | The phone previews support Archive search and direct HTTPS audio links. Use direct media links instead of HTML pages. |
| iPhone | Tap the mini player for artwork, queue, lyrics and live EQ. Enable **Save lyrics offline** before disconnecting. EQ, normalization and crossfade apply to compatible saved audio. Background transfers can continue while processing waits for the app. |
| Android | Send a link through Android’s share menu. Use lock-screen controls and download notifications. Audio effects and background behavior can vary by device. |

## Desktop shortcuts

| Keys | Action |
| --- | --- |
| Space · Ctrl+Space while typing | Play or pause |
| Left / Right | Seek five seconds |
| Up / Down | Change volume by 5% |
| Alt+Left / Alt+Right | Previous or next song |
| Ctrl+F | Find in your library or current playlist |
| Ctrl+K | Search online |
| Ctrl+M | Toggle mini player |
| Esc | Close a panel, leave a filter or return to the previous view |

[More desktop details](../desktop/Source/Guide.md) · [Storage, backups and privacy](HELP.md)
