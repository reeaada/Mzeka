# Install on Android

[Overview](../README.md) · [Download the APK](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/Mzeka-Android-v0.1.0.apk) · [Help](HELP.md)

**Android preview 0.1.0 · Android 9 or later · ARM64 or ARMv7**

This is an early private preview. Device testing is still in progress. The APK contains the mobile app. You can install it without Android Studio.

1. Download **Mzeka-Android-v0.1.0.apk** from the private GitHub release. You can also [verify it on a computer](HELP.md#verify-your-download) and copy it to the phone over USB.
2. Open **Files → Downloads**, select the APK and tap **Install**. If prompted, allow installation from the file manager you chose. Menu names vary by manufacturer.
3. After installation, turn off **Allow from this source** again in Settings. Keep Play Protect enabled. If a security warning blocks installation, stop and check the source of the file.
4. Open Mzeka. Allow notifications if you want to see download progress. Choose a file or a specific folder in **All Medias**. Keep folder access available for linked tracks.
5. To test offline playback, save a permitted song, wait for **Saved**, disconnect and play it from **All Medias**. Test pause and resume on the lock screen.

## What to expect

- Search accepts titles, supported public links and direct HTTPS audio. You can also share a supported link to Mzeka from another app.
- The mini player opens the full player. Use the hardware volume keys or Settings. Device audio effects can limit EQ behavior.
- Downloads use an Android foreground service. Device power management, connectivity and Force stop can interrupt transfers. Reopen Mzeka, inspect Downloads and retry failed items.
- For a backup, share or export important audio to storage outside the app. Linked songs still need the original files and folder permissions.

> [!WARNING]
> Update by installing a newer APK signed by the same key over the existing app. If Android reports a conflicting signature, stop. Uninstalling first can delete the local library, saved music and settings.

If **App not installed** appears, check available storage, architecture, Android version and whether a differently signed copy is already present. Download a fresh copy from this repository if verification fails.
