# MacVolvo

**Counter-Strike 2 and Deadlock on Apple Silicon.**

A Mac launcher built on [Recall](https://github.com/AsherJN/recall).
Install Steam, choose your game, and play through Wine and DXMT.

## [⬇ MacVolvo v1.7.4 · DXMT](https://github.com/haeli05/MacVolvo/releases/download/v1.7.4/MacVolvo-1.7.4.dmg)

Developer ID signed, Apple notarized and stapled.

[Introduction](https://haeli05.github.io/MacVolvo/) ·
[Downloads & releases](https://github.com/haeli05/MacVolvo/releases) ·
[Report a bug](https://github.com/haeli05/MacVolvo/issues) ·
[Sponsor on GitHub](https://github.com/sponsors/haeli05)

> **v1.7.4.** Fixes Counter-Strike 2's **unclickable top navigation bar** (`macdrv_GetWindowStyleMasks` / `win->visible_rect` custom-`WM_NCCALCSIZE` and active-canvas fix across all resolutions & DPI scales) while keeping `v1.7.3`'s Deadlock in-game menu click alignment — plus everything in `v1.7.2` / `v1.7.1` / `v1.7` (Steam startup error `0x3008` fix, Deadlock black-screen-with-audio fix, notched MacBook canvas origin fix, late-game Deadlock 5–8 s freeze fix, 512k+ IOGPU kernel-fault fix, 8 GB & 16 GB unified-memory overhaul cutting DXMT buffer overhead by **63%**, Deadlock 6v6 teamfight audio fix, Steam Overlay `SwapDeviceContextState` crash fix, clean `Cmd+Q` shutdown, and `v1.6`'s Fraunces UI redesign and APFS free-space fix).
> Read the [release notes](docs/releases/v1.7.4.md) before downloading.
>
> **Support MacVolvo:** [GitHub Sponsors](https://github.com/sponsors/haeli05) · ETH / EVM tokens: `0xF9E02474ae3A1615Aa64B4Ce6B1e9fdA0196358e`

## What it does

Valve dropped macOS support when Counter-Strike 2 replaced CS:GO, and Deadlock has never
had a Mac version. MacVolvo installs the Windows version of Steam into a private Wine
environment, and you play from there, with no CrossOver, Windows or Boot Camp needed.

MacVolvo builds on [Recall](https://github.com/AsherJN/recall), Joshua Asher Nelson's
work on running Overwatch on the Mac. Its performance results are not CS2 or
Deadlock benchmarks.

- **Wine**, built from CodeWeavers' CrossOver 26.3 sources, runs Steam and the games, with
  macOS APFS important-usage free-space reporting, `WINEMSYNC` 3-state futexes, and real
  MMCSS / CoreAudio Mach real-time audio scheduling.
- **Rosetta** translates the games' Intel code to Apple Silicon.
- **DXMT** translates the games' Direct3D 11 graphics to Metal, tuned for Apple Silicon
  unified memory (`MTLStorageModeShared` direct uploads, RAM-tiered `16–64 KB` rename slabs,
  lossless texture compression, single-thunk pass encoding, per-encoder `useResource` residency
  with opt-in `MTLResidencySet`, and GPU-completion waitable swapchains).
- **Raw mouse input** reads the mouse directly via `GCMouse`, up to 2,000 times a second
  with zero timer holdoff, instead of waiting on macOS's pointer.
- **Game Mode**: each game launches through its own `GameMode.app` bundle so macOS grants
  full Game Mode CPU/GPU/Bluetooth priority.

See [how Recall runs faster](docs/HOW-IT-WORKS.md) for the base engine details.

## Get started

1. **Download MacVolvo** from [GitHub Releases](https://github.com/haeli05/MacVolvo/releases).
   Read the package’s signing status and installation instructions, then move MacVolvo to Applications.
2. **Open MacVolvo** and follow the setup steps. It prepares everything and installs Steam.
3. **Open Steam, sign in,** and install Counter-Strike 2 or Deadlock from your Library.
4. **Pick a game in MacVolvo and press Play.**

| You need | |
|---|---|
| Mac | Apple Silicon (M1 or newer). Intel Macs aren't supported. |
| macOS | macOS Tahoe 26.5 or later |
| Memory | 16 GB recommended (8 GB supported via v1.7 low-memory VRAM/PSO tier) |
| Storage | About 70 GB free per game |
| Also | A Steam account, an internet connection, and Rosetta (MacVolvo checks for it) |

## About VAC

Counter-Strike 2 and Deadlock are protected by VAC, Valve's anti-cheat. MacVolvo runs the
games unmodified through Wine, the way Linux players have used Proton for years, but Valve
doesn't support playing them on macOS this way and we can't promise VAC won't object. Play on
an account you're prepared to take that risk with.

## Known issues

- **Black screen with sound on launch:** v1.7.2 fixes the Retina-to-1x Mode 72 display-capture collision and native fullscreen level/view ordering bug that caused Deadlock to launch black with audio. If a game ever still opens black, quit it completely and restart it.
- **Audio static or crackling on external DACs:** v1.7 fixes the WASAPI/SDL3 `480`-vs-`512`
  frame clamp and enables Mach real-time `"Pro Audio"` scheduling at standard `48 kHz`. If an
  external USB/Bluetooth device still crackles, open **Audio MIDI Setup → Window → Show Audio Devices**,
  select your output device, and try **48,000 Hz** or **96,000 Hz**, then restart the game.
- **CS2 combat lag spikes / first-match shader compilation:** background shader compilation
  can cause brief stutters on unvisited maps before the local Metal pipeline archive warms up.
- **Deadlock camera stops responding after a match:** clicks may still work.
  Quit and restart the game. Post-match recovery has not been fully verified.
- **Deadlock UI or click positions shift after changing video settings:** close Deadlock,
  turn off its Fullscreen option in MacVolvo, and relaunch at a resolution that fits your
  display before changing in-game video settings.
- **Steam store/profile flicker:** pages may flicker briefly while loading.

See [v1.7.4 release notes](docs/releases/v1.7.4.md) (and [v1.7.3](docs/releases/v1.7.3.md) / [v1.7.2](docs/releases/v1.7.2.md) / [v1.7.1](docs/releases/v1.7.1.md) / [v1.7](docs/releases/v1.7.md) / [v1.6](docs/releases/v1.6.md) / [v1.5](docs/releases/v1.5.md)) for the current validation limits.

## Building from source

See [build instructions](docs/BUILDING.md) and the [architecture notes](app/ARCHITECTURE.md).
MacVolvo builds a custom CrossOver 26.3 Wine + DXMT runtime tuned for Apple Silicon unified
memory, `WINEMSYNC`, CoreAudio/MMCSS Mach real-time audio, and raw-input mouselook; the
launcher-specific pieces are the native setup/Steam worker (`scripts/portable_setup.m`,
`scripts/portable_steam.h`), the Steam CEF wrapper (`scripts/webhelper_wrapper.c`), and the
macOS app (`app/`). [docs/HANDOFF.md](docs/HANDOFF.md) records how the Steam window fix was found.

## Credits and license

MacVolvo is a fork of [Recall](https://github.com/AsherJN/recall), created by Joshua Asher
Nelson. It uses Wine from CodeWeavers' published CrossOver sources, DXMT by Feifan He through
NerRobDog's fork, and Soju's runtime build recipe.

MacVolvo's original code, modifications, and assets are licensed under the
[MacVolvo License](LICENSE): **any commercial use is strictly forbidden without an
explicit written license and accreditation with [haeli05](https://github.com/haeli05)**. Upstream
[Recall](https://github.com/AsherJN/recall) portions remain under
[Apache 2.0](licenses/PROJECT-APACHE-2.0); dependencies and patches (including
Wine and DXMT) keep their own licenses; see the
[third-party notices](THIRD_PARTY_NOTICES.md) and [NOTICE](NOTICE).

MacVolvo is an independent community project, not affiliated with or endorsed by Valve
Corporation, Volvo, Blizzard Entertainment, Apple or CodeWeavers. Counter-Strike, Deadlock,
Steam, Mac, CrossOver and other product names are trademarks of their respective owners.
