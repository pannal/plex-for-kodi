# ![PM4K — Pendulum for Kodi, with Plex, Jellyfin and Silo support](docs/pendulum-banner.png)

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/Z8Z8X6P9T)

This is a modification of the official open-source Plex client for Kodi "plex-for-kodi" (Plex4Kodi)  semi-maintained by me (pannal).

Contrary to how this repository was handled before, this client does _not_ claim to adhere to the Plex Inc. design guidelines, all the time.

It implements features that are not implemented in other official Plex clients and may implement others in non-conform ways.

It is still based off of the original P4K source and critical bugfixes might be PR'd back.

## Active branches
* [develop-kodi21](https://github.com/pannal/plex-for-kodi/tree/develop_kodi21) (Kodi 19, 20, 21 cross-compatible)
* [develop-kodi18](https://github.com/pannal/plex-for-kodi/tree/develop_kodi18) (legacy)

Master branch is based off of the official plex-for-kodi master branch.

## Installation

### Via repository (recommended)
* Add `https://pm4k.eu` to your Kodi installation as a file source (Hit Add source in File Manager, click on the selected "`<None>`" in the list, enter `https://pm4k.eu`, OK, down, enter a name, hit OK)
* Go to Settings->Addons, choose "Install from zip file", choose the file source you added and install the repository
* Install Plex via Settings->Addons->Install from repository->Don't Panic->Video add-ons->Plex
* Optional, recommended: Install Plextuary via Settings->Addons->Install from repository->Don't Panic->Look and Feel->Skin->Plextuary

### Installation (stable only, not optimized, possibly outdated)
* Install "PM4K for Kodi" from the official Kodi repository
* Optional, recommended: Install Plextuary skin using the above

### Manual
* This version requires Kodi 21 (Omega) or newer.
* Checkout any branch of this GitHub repository, rename to `script.plexmod` and use as an addon (for it to work with "Install from zip", the contents of the zip should be the folder `script.plexmod`).

### Installing to a read-only or write-protected location
Set the environment variable `INSTALLATION_DIR_AVOID_WRITE` to any value before starting Kodi to prevent the addon from trying to write to its installation directory. Useful for package managers.

## Playback controls in Modern (2027) and Compact

The controls open on **Play/Pause**. Use **Left** and **Right** to move across
the timeline to VS10, Subtitles and Settings. Press **Down** for chapters or the play queue.

The timeline glows when you highlight it. Press **OK** to start seeking.
Use **Left** or **Right** to choose a position. Press **OK** to jump there
or **Back** to cancel a pending jump.
If auto-seek is on, the jump also happens after your chosen delay.
On the highlighted timeline, **Step Forward** or **Step Back** starts seeking directly.
With the controls hidden, **Left** and **Right** still seek directly.

## Choose a version
Open **Versions** beside Play or hold Play and select **Choose Version**.
On a movie or episode, expand file details to compare files. On a show, choose a
source for one season or the whole series. You can also select an episode file,
then reopen Versions and choose **Use this preference for the season**.
When the server identifies different show editions or episode orders, Pendulum
shows them separately and remembers your preferences for each one.
Pendulum remembers the file for your profile on that server. If the file disappears,
choose another version before playing. Watch Together uses the room's file temporarily.

Movie and episode details look for matching copies in your other libraries on this server.
You can start a movie right away if you haven't picked a file before. For episodes
and saved choices, press Play again once the search finishes. If the search fails,
use **Retry version lookup**.
Silo movies split into parts play in order. Resume uses the time across the whole movie.

In **Settings → Versions**, choose which screens group copies. Change the automatic
order by dragging rows or using **Move up** and **Move down**. You can tie values
or turn off any criterion without losing its order. Turn all four off to use
the server's preferred available file. Select **Automatic** in the
movie chooser to stop using a saved file. Resetting the ranking keeps manual choices.

Grouping combines matching cards within each enabled row. Continue Watching has its
own switch. Library grids, collections and playlists keep their original entries.
When two named cuts are equally likely, Pendulum asks which to open.

Copies of the same cut share the latest progress on this Kodi profile. Each cut has
its own history. If runtimes differ by a minute or more, check the resume time,
start over or return to the original file when available. Choosing the original
at playback keeps your saved file for the next visit. Only the item you play
sends progress to the server.

For an incomplete season, Pendulum can fill gaps from another library when the
show edition and episode order match. Specials keep their original listing.

Open **Settings → Video → Playback support** to see what Kodi reports about
your display and how audio is set up. Select a row to correct it on this device.
Choose **Use Kodi value** to undo a correction. These notes only affect the panel.

## Translation
You can help! Join the translation effort at [POEditor](https://poeditor.com/join/project/ASOl50YAXg) (thanks for the free open source license, guys).

## Help/Bug Reports
https://forums.plex.tv/t/plexmod-for-kodi-18-19-20-21/481208

## Credits
The default Modern (2027) theme's design and some fixes are based on [Plex Uno](https://github.com/FilHarr/plex-for-kodi) by FilHarr, but Modern (2027) is not endorsed by FilHarr, so please report Modern (2027) issues here, not to Plex Uno.

## License
[LICENSE](https://github.com/plexinc/plex-for-kodi/blob/master/LICENSE.txt)

## Powered by

[![JetBrains logo.](https://resources.jetbrains.com/storage/products/company/brand/logos/jetbrains.svg)](https://jb.gg/OpenSource)
