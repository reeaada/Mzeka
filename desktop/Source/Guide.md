# Mzeka Desktop v0.0.23

## Import a music folder

In **All Medias**, choose **Add from folder**. Mzeka scans MP3, M4A, FLAC, WAV and Ogg files in the folder and its subfolders. By default, it links to the original files and offers to write cleaned titles, artists, album names, available years and artwork to those files. Clear the tag checkbox to leave originals unchanged. Choosing **Copy** puts tagged copies in your Mzeka music folder and leaves the originals alone.

Existing covers take priority. Mzeka also looks for a matching image or a cover, front or folder image beside the track. Tracks without a picture use generated artwork. Missing years are left blank. Use **Rescan** to check all saved folders again. Files with identical contents are skipped. A linked song needs its original drive to play. Removing a linked song from All Medias leaves the original file on disk.

## Audio settings and resume

Click the sliders icon at the top of the main window. **Normalize volume** uses a background measurement for each local song. The target is −14 LUFS, with less gain for tracks with high peaks. Normalization and EQ change playback only. Choose one of eight presets or adjust the preamp and ten bands to create a Custom setting. Set crossfade from 0 to 12 seconds. Zero disables it. The overlap shortens for short tracks and slow streams. Use the sliders button next to Lyrics and Queue in the full player to edit sound while music plays. Preset and band changes take effect live and automatically enable EQ. In the main settings dialog, **Done** keeps the changes and **Cancel** restores the previous values.

When you close Mzeka, it saves the queue, active track, position, volume, shuffle and repeat. On the next launch the track is paused. Press Space to resume. For online tracks, seeking depends on the source.

## Likes, queue and sorting

Click the heart to add or remove a song from **Liked Songs**. It stays first in Playlists. Open a track’s three-dot menu for **Play next** or **Add to queue**. Play next takes priority over shuffle. Repeat one keeps the current track until you skip. Drag a queue row up or down to move it. Use its menu to remove one song or clear the entire queue.

Each list remembers its sort option. For manual order, open a song’s menu and choose Move up or Move down. In the playlist grid, pick Manual and right-click a playlist to move it.

## SoundCloud

Choose **SoundCloud** in Playlists and paste a public track or set link. From the grid this creates a playlist. Inside a playlist the tracks are added there. Online tracks stream on demand. Use the download arrow to save one track or the entire playlist. SoundCloud provides audio, so the MP4 option for these tracks creates an audio-only MP4.

## Recently Played background

Click the picture icon on **Recently Played** or right-click the banner. Select **Adjust cover…** to reframe the current picture. Select **Choose image…** for a new JPG, PNG, WebP or BMP.

Drag the picture to move it. For precise positioning, click the preview and use the arrow keys. Hold Shift for bigger steps. Use the slider, plus and minus buttons, or mouse wheel to zoom. **Fill** covers the banner edge to edge. **Fit** shows the whole picture with a soft background. **Reset** returns to the initial crop.

Click **Save** to apply your framing to Home and its lyrics background. **Cancel** or Esc keeps the previous cover. Mzeka saves an uncropped local copy with the framing so you can edit it again even if the original moves. **Restore red vinyl** removes the saved copy and returns to the default design.

## Lyrics and queue on the bottom bar

Click **Lyrics** beside the volume control to fill the Home content area with lyrics over your chosen background. Click Lyrics again or use the close button to return to your tracks and playlists. Timed lines follow playback and you can click a line to jump to it. When a song has only plain lyrics, a notice above the words says they aren’t synced. Scroll to read them at your own pace. While Mzeka checks the song or if it finds no lyrics, the button stays dimmed.

**Queue** opens the Now playing sidebar with the cover, title and full track list. Select a track to play it. Click Queue again or use the close button to hide the sidebar. It starts hidden. In narrow windows, it opens over the right side of the page.

## Full player

Click the current track in the bottom bar or use the expand button. The full player displays a centered square crop of the artwork. Original images are unchanged. Its background takes a muted color from the artwork. Tracks without artwork use the original red vinyl.

The regular and full players share the same thin red seek bar. Click or drag it to change playback position.

The lyrics icon sits beside Queue. It stays dimmed while Mzeka checks for lyrics and when none are available. Click it to read lyrics beside the cover. With timed lyrics, the current line highlights automatically and clicking a line jumps to it.

When you select a song, Mzeka checks for a matching UTF-8 .lrc file next to the song, embedded lyrics and previously cached results. If needed it looks up the title and artist on LRCLIB. The lyric check runs in the background. Close and reopen the full player to retry a failed lookup.

Click Queue to change tracks. Use the plus icon to add the current track to a playlist. Esc closes an open panel, then returns to your previous page. The top-right collapse icon returns directly.

## Playlists

Click **Playlists** for the full grid. Liked Songs stays first. The top-right menu lets you sort your collection or import from Spotify. The plus button creates a playlist.

Click a cover to open that playlist. Use the back arrow beside **Playlists** to return to the grid at the same scroll position. Esc also returns to the grid after closing any active filter.

Click the square to choose artwork. **Add** selects local tracks. Use the magnifying glass to filter by song and artist, and the menu beside it to sort or manage the playlist. Click a track to play it. The download icon appears when the playlist includes online tracks.

## Credits

Select **v0.0.23** in the top right to see the Mzeka credits. Select **@reeaada** to open the Instagram profile in your browser.

## Search

The search bar on Home opens **All Medias** and filters downloaded files by song title, artist, album or filename. You can type words in any order. The local field never sends queries online. Clear it to see the full collection. **Play All** plays just the visible results.

A red circle with a down arrow beside a song means a local copy is available. Mzeka checks both music folders. A temporary stream is never counted as a download. A saved song will play from disk when the online source ID matches.

For online results, open **Search / Browse** or press Ctrl+K. Use the arrow keys to navigate suggestions and press Enter to submit.

## Keyboard

| Shortcut | Action |
| --- | --- |
| Space | Play or pause |
| Left / Right | Seek 5 seconds back or forward on seekable tracks |
| Up / Down | Raise or lower volume by 5% |
| Alt+Left / Alt+Right | Previous or next track |
| Ctrl+Space | Play or pause while typing |
| Ctrl+F | Search All Medias from Home or All Medias, or filter an open playlist |
| Ctrl+K | Search / Browse |
| Ctrl+M | Switch to or from the mini player |
| Esc | Close the filter, suggestions, expanded or mini player, or return to the playlist grid |

Keep the player in focus. Spaces and arrow keys work normally in text fields. Press Esc to leave a search field after closing any suggestions.

## Deleting downloaded music

In **All Medias**, select **Delete all downloads**. In a narrow window use the trash icon. Check the number of songs, then select the red **Delete** button. **Cancel** and Escape leave your files alone.

The count covers both Mzeka music folders, including songs outside your current search. Mzeka recognizes downloads by its download records or a saved source URL. Older songs without a source tag are grouped with manually added local audio. Only select **Include other local audio files** if you want to remove those files too.

Songs go to the Recycle Bin on Windows or Trash on Linux. Mzeka skips files it cannot recycle or that changed after the warning opened. It leaves videos, playlist files, online tracks and your banner alone. Local songs disappear from playlists until restored to their original folders.

## Downloads

In Search / Browse, click the down arrow on a result. Choose **MP3** for compact audio, **WAV** for uncompressed audio or **MP4** for video with audio. Press Esc or click the close button to cancel.

To save an online track without downloading the song, use the list icon with a plus. Choose a playlist or create a new one. A check mark shows playlists that already have the track. Playing an online track requires a connection until you download it.

Open a playlist and click the download arrow beside a track, or use the arrow in the playlist toolbar to download all remaining online tracks. Select the format once for the batch. Finished files appear in **All Medias**. Click **Music folder** to see the files in your file manager. Keep the app open until the download finishes.

### Live progress

Click the download icon at the top right to see queued, active and completed tracks. Its badge counts active downloads. You can switch between Home, Playlists, All Medias and Search without losing progress.

- The top speed is the current combined transfer rate in bytes per second. 1 MB/s is 8 Mbps.
- Each active track shows the format, progress, data received, transfer speed and time left when the source provides enough information. A tilde (~) marks estimates. Hover over a short line to read the full details.
- For separate MP4 video and audio streams, the counters describe the current stream. Merging, audio conversion, tagging and saving happen on the computer. The saved file can have a different size.
- **Cancel** stops an individual queued or active transfer. Conversion or network operations can take a moment to stop. Choose **Retry** to requeue a failed or cancelled track.

### How downloads work

Mzeka can process up to three tracks together. It can fetch up to six parts at once for supported segmented streams and direct files of 2 MiB or more with a known size and matching file validators. If the server cannot supply consistent ranges, Mzeka discards the partial transfer and uses the standard downloader. Speed depends on the source, your connection and your computer. Mzeka requests the highest quality streams the provider offers to your account. Original MP3s are kept as supplied. Other audio is converted to MP3 at up to 320 kbps. MP4 downloads use the best available resolution and preserve compatible streams without re-encoding. Higher resolution can mean larger files, longer transfers and higher playback requirements. Conversion cannot restore information missing from a source.

### Saving as WAV

The WAV option works with individual tracks and playlist downloads. Mzeka looks for a lossless stream first. It keeps an original PCM WAV or decodes the best available source directly to uncompressed PCM, normally 24-bit, at the source sample rate and channel count. A four-minute stereo song at 48 kHz and 24 bits takes about 69 MB. Make room for both the download and the WAV during conversion. Compressed sources still have their original quality limits.

If you already saved a song in another format, use its download arrow in Search / Browse to save a separate WAV from the online source. Your previous file stays in place. Batch downloads still skip saved songs.

Mzeka converts files in the system temporary folder. It saves finished files to your music folder under Sonora. If the system rejects a save there, the file goes into .sonora/downloads in your user profile instead. Both locations appear in All Medias. Use Music folder to open the location or choose between them. Hover over the saved message in Search / Browse to see the exact path.

Online searches, lyrics and transfers require Internet access. Some sources require sign-in or are unavailable in certain regions. Use downloads only for material you have permission to save.
