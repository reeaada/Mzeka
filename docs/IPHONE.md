# Install Mzeka on iPhone from Windows

[Overview](../README.md) · [Download the IPA](https://github.com/reeaada/Mzeka/releases/download/preview-2026-12-18/Mzeka-0.1.2.ipa) · [Troubleshooting](#if-something-goes-wrong)

**iPhone preview 0.1.2 · iOS 16 or later**

An IPA is an iPhone app package. This preview comes from a private build outside the App Store. You sign it with your own Apple Account and install it from Windows using Sideloadly. Opening the file on the iPhone alone will not install it. You do not need a Mac or Xcode for this route.

> [!IMPORTANT]
> A free Apple signing profile expires after **seven days**. Plan to refresh before day seven. The music can play offline while the signature is valid. Renewal needs an internet connection. Keep the IPA and the Windows PC available.

## 1. Prepare the PC

- Sign in to GitHub with an invited account. Download **Mzeka-0.1.2.ipa** from [Assets](https://github.com/reeaada/Mzeka/releases/tag/preview-2026-12-18). Save it somewhere permanent. Leave the file intact and [verify the SHA-256](HELP.md#verify-your-download).
- Get **[Sideloadly](https://sideloadly.io/)** from its official website. Follow its Windows prerequisites for the Apple desktop versions of iTunes and iCloud. If the installer asks for a restart, do that before connecting the phone.
- Have your iPhone passcode, your own Apple Account and a data-capable USB cable ready. Use a computer you trust.

> [!WARNING]
> Sideloadly is a third-party tool. Review its prompts and decide whether you trust it with signing. Enter credentials only in the expected sign-in flow. Nobody working on Mzeka needs your password, verification code, device ID or signing certificate. Never post those in an issue.

## 2. Establish a trusted USB connection

1. Unlock the iPhone, connect it directly to the PC and keep the screen awake.
2. Approve the connection on the PC if asked. Tap **Trust** on the iPhone and enter the iPhone passcode.
3. Open iTunes. Select the phone icon near the top and confirm that the **Summary** page shows your device. Fix any connection errors here before continuing.

## 3. Sign and install

1. Open Sideloadly. In **iDevice**, select your iPhone. For the first install, choose the USB connection.
2. Drag **Mzeka-0.1.2.ipa** onto the large **IPA** box on the left. Check that you see the expected filename.
3. Enter your Apple Account in **Apple ID**. Keep normal Apple ID signing and the default app identifier settings for the first installation. Leave injection and modification options off.
4. Enable automatic refresh if you want Sideloadly to renew the app. Press **Start** and complete any two-factor verification privately.
5. Wait for Sideloadly to report success before unplugging. Look for **Mzeka** on the Home Screen or in the App Library.

## 4. Open Mzeka for the first time

Keep the phone online during activation. Try opening the app. Follow only the prompts that apply to your device.

| What appears | What to do |
| --- | --- |
| **Untrusted Developer** | Go to **Settings → General → VPN & Device Management**. Under **Developer App**, select your own account and trust or verify it. Stop if the account is unfamiliar. |
| **Developer Mode Required** | Go to **Settings → Privacy & Security → Developer Mode**. Turn it on, restart, unlock the phone and confirm. Developer Mode changes the device’s security posture. Enable it only on a device you control if you accept that trade-off. |
| The app opens normally | Check the version in Settings. No further setup prompts are needed. |

## 5. Save and test one song

In **Search**, choose YouTube or Internet Archive, or paste a direct HTTPS audio link you have permission to download. Tap the download arrow, select **Original** and wait for **Saved**.

Open **All Medias**, enable Airplane Mode, turn Wi-Fi off and start the track. Lock the screen and test pause and resume. Turn Airplane Mode off afterwards. You can download more music directly on the phone without connecting to the PC.

## Keep the app and your music

- **Before day seven** leave the Sideloadly helper running on a PC that is awake and online. Reconnect by USB and check that the refresh succeeds. For Wi-Fi, first enable **Sync with this iPhone over Wi-Fi** on the iTunes Summary page and apply the change. Put both devices on the same network. Use USB if wireless detection fails.
- **If the signature expires** repeat the signing steps with the same IPA, Apple Account and app identifier settings. Install over the existing app. A weekly renewal needs no new Mzeka build.
- **For a new version** back up important tracks with **… → Save to Files** to a location outside Mzeka. Then sign the new IPA using the same identity. If prompted to delete the old app or if a second icon appears, stop and check the identifier. Removing the original app can erase its downloads.

## If something goes wrong

| Symptom | First steps |
| --- | --- |
| The phone charges but iTunes cannot see it, or iTunes reports `0xE800000A` | Unlock the phone. Try another data cable and USB port, restart both devices and check for Apple software updates. See [Apple’s connection steps](https://support.apple.com/en-us/108643). |
| No **Trust** prompt | Reconnect and follow [Apple’s trust guide](https://support.apple.com/en-us/109054). Resetting Location & Privacy also resets other privacy decisions. Use that step only if needed. |
| Sideloadly reaches signing, then reports **device error 13.0** | Check the iTunes Summary page again. Reconnect by USB, leave the phone unlocked, close other device managers and retry. That error alone does not identify a single cause. |
| **Developer Mode** is missing | Check that the app actually installed. Try opening it, restart the phone and check Privacy & Security again. If the device is managed, ask its administrator. Do not install a random configuration profile. |
| Free account or App ID limit reached | Wait for the quota to reset. Keep the same signing identity. Avoid creating new app identifiers on every retry. |
| A download stops in the background | Wait for **Downloading** before switching apps. Swiping Mzeka away cancels active iOS transfers. Reopen it to recover queued items. Lookup, conversion and lyric retrieval may wait until you return. |

See [Apple’s free account limits](https://developer.apple.com/help/account/basics/about-your-developer-account), [Apple’s Developer Mode guide](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/) and the [Sideloadly FAQ](https://sideloadly.io/faq).
