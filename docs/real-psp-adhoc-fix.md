# Ad hoc on real PSPs: the character-select DESYNC, found and fixed

This branch (`fix-adhoc-stale-race-state` in [Sanabrea/psp_mk64_portable](https://github.com/Sanabrea/psp_mk64_portable)) fixes a bug that ended every ad hoc session on real PSPs a few seconds after it started. This document is the full record: the symptom, how it was investigated, the cause, the fix, how it was verified on hardware, the build problems on the way, and how to download or rebuild the result.

The upstream project was developed and tested mostly with PPSSPP instances. This fix was found and tested on **two real PSP-3000 consoles**, which is where the bug appears.

---

## Contents

1. [Summary](#1-summary)
2. [Test setup](#2-test-setup)
3. [The symptom](#3-the-symptom)
4. [Background: how the ad hoc mode stays in step](#4-background-how-the-ad-hoc-mode-stays-in-step)
5. [Investigation](#5-investigation)
6. [Root cause](#6-root-cause)
7. [Why PPSSPP never showed it](#7-why-ppsspp-never-showed-it)
8. [The fix](#8-the-fix)
9. [Verification on real PSPs](#9-verification-on-real-psps)
10. [Other suspects that were checked](#10-other-suspects-that-were-checked)
11. [Extra: a personal build with the ROM inside the EBOOT](#11-extra-a-personal-build-with-the-rom-inside-the-eboot)
12. [Build problems on macOS and their fixes](#12-build-problems-on-macos-and-their-fixes)
13. [Download and install](#13-download-and-install)
14. [Rebuild it yourself](#14-rebuild-it-yourself)
15. [Reporting a problem](#15-reporting-a-problem)
16. [Files changed](#16-files-changed)
17. [Legal](#17-legal)

---

## 1. Summary

| | |
|---|---|
| **Symptom** | Every ad hoc session ended with the desync prompt about 1 second into the character select. |
| **Log line** | `net: DESYNC at frame 30: ... -- differs in: players gamestate` |
| **Cause** | Leftover race state. One PSP had played a race before the session, so its race variables still held that race. The other PSP held the fresh-boot zeros. The lockstep checksum covers those variables, so the two consoles disagreed from frame 0, although the game itself was perfectly in step. |
| **Fix** | When a session starts, every console resets that race state to its fresh-boot values in the same lockstep frame. A second small fix makes a mismatch at frame 0 visible in the log. |
| **Result** | Two PSP-3000s, two sessions with host and joiner swapped, several races: 0 `DESYNC` lines. |

## 2. Test setup

- Two **PSP-3000** consoles with custom firmware, on ad hoc WLAN, side by side.
- MK64 Portable **v1.7** (upstream release), then this branch.
- A Mario Kart 64 (USA) ROM, SHA-1 `579c48e211ae952530ffc8738709f078d5dd215e`.
- Both PSPs' `data/log.txt` and `data/log_prev.txt` after each test. The port writes these logs on its own; no debug build was needed.

## 3. The symptom

With v1.7, multiplayer started normally. The HOST / JOIN lobby found the other PSP, the menus, the sound and the full-screen view all worked. But **no session lasted more than about 5 seconds**: right after the host pressed OK and both PSPs entered the character select, the game showed the desync prompt and the session was over.

This happened every time, whichever PSP hosted.

## 4. Background: how the ad hoc mode stays in step

From `docs/adhoc.md` and `src/port/net/lockstep.c`:

- **Same simulation everywhere.** Every PSP runs the whole game for every player. Only the pad inputs travel over the network: each packet carries the last 8 frames of input (`REDUNDANCY`), applied with a 2-frame delay (`INPUT_DELAY`). Mario Kart 64 is deterministic, so the same inputs give the same game on every PSP.
- **Checksums.** Every 30 frames (`CHECK_EVERY`), each PSP hashes the state that must agree (`state_checksum()`) and sends it with its inputs. The hash has four parts, which the log names when they differ:

  | Part | Contents |
  |---|---|
  | `players` | `gPlayers[0..7]` positions, velocities, speed and rotation, plus the bomb karts |
  | `seed` | the RNG seed, `gRandomSeed16` |
  | `timers` | `gCourseTimer`, `gGlobalTimer` |
  | `gamestate` | `gGamestate`, `gMenuSelection`, lap counts, ranks, the position table, `gRaceState`, the winner |

- **Desync prompt.** A mismatch is logged as `net: DESYNC at frame N`. After 3 mismatches the session stops with the desync prompt, so that two players never end up in two different races.

## 5. Investigation

The two logs from the failed v1.7 session, side by side (`[time] message`; the player dumps are cut):

**Host** (MAC `00:23:06:2C:39:D7`, freshly booted):

```
[70.301] net: session started: 2 players, slot 0, delay 2, seed 0000 timer 754
[70.375] net: state check f0: seed 0000 gt 755 ct 0 gs 0 menu 11 race 0 p0 0.00 0.00 0.00 s 0.00 p1 0.00 0.00 0.00 s 0.00
[71.586] net: state check f30: seed 748E gt 785 ct 0 gs 0 menu 12 race 0 p0 0.00 0.00 0.00 s 0.00 p1 0.00 0.00 0.00 s 0.00
[71.630] net: DESYNC at frame 30: ours 8EB39809, slot 1 10ABFE68 -- differs in: players gamestate
[71.643] PDUMP f31 p0 +0000 00000000000000000000000000000000      <- every byte of player 0 is zero
```

**Joiner** (MAC `00:06:F7:6A:79:99`, had played a race before):

```
[38.404] stall: 402 ms in one race iteration ...                    <- an earlier single-player race
[70.408] net: session started: 2 players, slot 1, delay 2, seed 0000 timer 754
[70.460] net: state check f0: seed 0000 gt 755 ct 0 gs 0 menu 11 race 6 p0 -20.00 5.48 -62.00 s 0.00 p1 20.00 5.48 -82.00 s 0.00
[71.669] net: state check f30: seed 748E gt 785 ct 0 gs 0 menu 12 race 6 p0 -20.00 5.48 -62.00 s 0.00 p1 20.00 5.48 -82.00 s 0.00
[71.735] net: DESYNC at frame 30: ours 10ABFE68, slot 0 8EB39809 -- differs in: players gamestate
[71.768] PDUMP f32 p0 +0000 00F00A0000000000FFFF000000000000       <- player 0 holds a full race state
```

What these lines show:

1. **The game is in step.** At frame 30 both PSPs have the same seed (`748E`), the same timers (`gt 785`, `ct 0`), the same game state (`gs 0`) and the same menu (`menu 12`, the character select). The `seed` and `timers` parts do **not** differ.
2. **Only `players` and `gamestate` differ.** On the host every player is at `0.00 0.00 0.00` and `race 0` (`RACE_NONE`). On the joiner the players stand at real positions (`-20.00 5.48 -62.00`) and `race 6` (`RACE_DONE`): the end of the race it had played before.
3. **They already differed at frame 0** (`state check f0` shows the same split), but the first report came only at frame 30. See the [second bug](#second-bug-a-mismatch-at-frame-0-was-never-reported) below.

## 6. Root cause

`gPlayers[]`, `gRaceState`, the lap and rank arrays and the bomb karts are **race-only state**. Nothing clears them when a race ends and the game goes back to the menus:

- A **freshly booted** PSP holds the BSS zeros (`RACE_NONE`, all players at the origin).
- A PSP that has **played a race** (single player, or an earlier session) keeps that race's final values.

The menus never read this state, and `setup_race()` rebuilds all of it when a race starts, so **gameplay was never actually out of step**. But `state_checksum()` hashes it from the first frame of the session. As soon as one of the two PSPs had raced before, the checksums differed from frame 0. Three reports later (by frame 90 at the latest) the session stopped, in the character select.

This explains why it happened "always": testing multiplayer usually starts with a race alone to check the game works, or comes after an earlier session.

### Second bug: a mismatch at frame 0 was never reported

The receiver skips a check frame it has already reported, using `sLastReported[slot]`. `session_reset()` set it to `0`, which is also the first check frame, so a mismatch at frame 0 was always treated as "already reported". That is why the first `DESYNC` line appeared at frame 30 instead of 0, and why the log made the problem look like something that happened in the character select rather than at the start.

## 7. Why PPSSPP never showed it

Upstream verified the ad hoc mode with two to three PPSSPP instances, and reported zero desyncs. Those instances were started fresh for each test, so all of them held the same zeros. The bug needs **one console that played a race before the session** and one that did not, which is what happens with real consoles in normal use.

## 8. The fix

### Reset the leftover race state at session start

`session_begin()` runs on every PSP in the same lockstep frame, the host's OK press. It now first calls:

```c
/* src/port/net/lockstep.c */
static void reset_stale_race_state(void) {
    extern s32 gLapCountByPlayerId[]; extern s32 gGPCurrentRaceRankByPlayerId[]; extern s16 gPlayerPositionLUT[];
    extern s32 gPlayerWinningIndex;
    extern void port_bomb_net_reset(void);
    int k;
    memset(gPlayers, 0, sizeof(Player) * NUM_PLAYERS); /* gPlayers is declared without a size here */
    port_bomb_net_reset();
    gCourseTimer = 0.0f;
    gRaceState = RACE_NONE;
    gPlayerWinningIndex = 0;
    for (k = 0; k < NET_MAX_PLAYERS; k++) {
        gLapCountByPlayerId[k] = 0;
        gGPCurrentRaceRankByPlayerId[k] = 0;
        gPlayerPositionLUT[k] = 0;
    }
}
```

```c
/* src/cpu_vehicles_camera_path.c, next to port_bomb_net_state() */
void port_bomb_net_reset(void) {
    memset(gBombKarts, 0, sizeof(gBombKarts));
}
```

Why this is safe:

- It resets exactly the variables `state_checksum()` covers outside the menus, and resets them to the values a freshly booted PSP holds: the state every PPSSPP test started from.
- The menus do not read them, and `setup_race()` initializes all of them before the first race of the session.
- The character select does not depend on old state either: on entry it resets its own cursors (`gCharacterGridSelections`, `gCharacterSelections`) in `menus.c`.

The option was rejected to only exclude this state from the checksum while in the menus. That would hide the difference instead of removing it, and any future code that did read it would diverge silently.

### Report a mismatch at frame 0

```c
/* session_reset() */
sLastReported[s] = ~0u; sDropFrame[s] = 0; /* ~0: a mismatch at check frame 0 is reported too */
```

## 9. Verification on real PSPs

After installing this build on both PSP-3000s, one PSP played a race alone first (the case that always failed), and then:

| Session | PSP A | PSP B | What was played | `DESYNC` lines |
|---|---|---|---|---|
| 1 | host | joiner | a race, then the joiner left from the pause menu (`slot 1 dropped ... (left)`, the normal leave path) | 0 |
| 2 | joiner | host | two races | 0 |

- No `DESYNC` line in any of the four logs (current and previous log of each PSP).
- The longest wait for the other PSP's input that was logged: **22 ms** on one PSP, **34 ms** on the other. These are normal ad hoc WiFi hiccups and invisible in play.
- 0 send or receive errors (`txerr 0 rxerr 0`), and the ad hoc control state stayed connected (`ctl 1`).
- The tester also played other modes on the same build, and all of them worked.

## 10. Other suspects that were checked

These came up while reading the code. They were **not** the cause of this bug and are listed for anyone debugging a future desync on hardware:

- **Rendering that uses the shared RNG.** Some course render code calls `random_int()`. One example is the waterfall on Koopa Troopa Beach in `render_courses.c`, which draws through the same `gRandomSeed16` the simulation uses. In a session each PSP draws only its own player's view. If a render function's RNG use ever depended on the camera, or if a PSP ever skipped a frame's render under load, the seeds would drift apart. The `seed` part of the checksum would name it. In the tests above the seeds stayed identical.
- **Memory Stick stalls.** A synchronous Memory Stick write (a log or a save) can freeze a PSP for 100-300 ms. This was learned on [FrogGBA Multiplayer WiFi](https://github.com/Sanabrea/FrogGBA-Multiplayer-WiFi), an ad hoc lockstep project on the same hardware. In a lockstep game that shows up as the other PSP waiting (stalls), not as a desync. The port already keeps race logs in RAM, and the waits above stayed in the tens of milliseconds.
- **Unsynchronized menu state.** The host's START packet carries the seed and the menu timers, but not save data such as unlocked modes. In these tests the menus stayed in step (`menu` equal on both PSPs). If two PSPs with different unlocks ever diverge in a menu, the `gamestate` part will show it.

## 11. Extra: a personal build with the ROM inside the EBOOT

For personal use the branch adds a make target that packs your own ROM into the EBOOT, so a single file goes on the Memory Stick:

```sh
gmake -f Makefile.psp eboot-rom        # -> build/psp/with-rom/EBOOT.PBP (about 16 MB)
```

How it works:

- `tools/psp/make_psar.py --rom` adds the ROM as a `ROM1` entry in the EBOOT's DATA.PSAR container, next to the existing `RCP1` (recipes) and `PIC1` (splash) entries.
- On the first start, `assets_load.c` looks for a ROM file next to the EBOOT, as before. If there is none, it looks for `ROM1` (`port_psar_has()`) and opens it as `psar:<EBOOT folder>`.
- `assets_gen.c` reads the ROM **in place** inside EBOOT.PBP (`sRomBase` offset), never loading the 12 MB into memory. Any byte order works (`.z64`, `.v64`, `.n64`).
- The log says `assets: using the ROM inside EBOOT.PBP`.
- The code is identical to the normal EBOOT; only DATA.PSAR differs. So the build id is the same, and a ROM-inside EBOOT and a normal one **play ad hoc together**. The test in section 9 used the ROM-inside build.

**That EBOOT contains Nintendo's game. Never publish or share it.** The download in section 13 is the normal one without game data.

## 12. Build problems on macOS and their fixes

These were hit while building on an Apple Silicon Mac (macOS 27) with the prebuilt pspdev toolchain. The full step-by-step is in [building-macos.md](building-macos.md).

| Problem | Message | Fix |
|---|---|---|
| `psp-gcc` cannot start its compiler | `psp-gcc: internal compiler error: Abort trap: 6 signal terminated program cc1`, with `Library not loaded: /opt/homebrew/opt/libmpc/lib/libmpc.3.dylib` earlier in the log | The prebuilt toolchain links against Homebrew libraries: `brew install libmpc gmp mpfr isl` |
| `gmake` not found | `gmake: command not found` | `brew install make`. It installs GNU make 4 as `gmake`, and its gnubin folder puts it on the PATH. |
| No Pillow | `ModuleNotFoundError: No module named 'PIL'` | `python3 -m venv .venv && .venv/bin/pip install Pillow`, and put `.venv/bin` first on the PATH |
| ROM in the wrong byte order | The build expects a big-endian `baserom.us.z64`; dumps are often `.n64` (little-endian) or `.v64` | `tools/psp/rom_to_z64.py <dump> baserom.us.z64` converts it and checks the SHA-1 |
| Compile error in the first version of the fix | `invalid application of 'sizeof' to incomplete type 'Player[]'` (`lockstep.c` sees `gPlayers` declared without a size) | `memset(gPlayers, 0, sizeof(Player) * NUM_PLAYERS)` |

## 13. Download and install

Download `MK64Portable-adhocfix1.zip` from the [releases page of this fork](https://github.com/Sanabrea/psp_mk64_portable/releases). It contains the normal EBOOT and **no game data**.

1. You need a PSP that runs homebrew (custom firmware such as ARK-4) and your own Mario Kart 64 (USA) ROM (`.z64`, `.n64` or `.v64`).
2. Copy the `MK64Portable` folder from the zip to `ms0:/PSP/GAME/` and put your ROM in it, next to `EBOOT.PBP`.
3. Start MK64 Portable from the XMB. The first start builds the game data from the ROM into `data/` (a few seconds).

**Every PSP in an ad hoc session needs this same build.** The game refuses a console on another build (the lobby says *A PSP HAS ANOTHER GAME VERSION*), so upstream v1.7 and this build cannot play together. If you are updating from v1.7, replace `EBOOT.PBP` and keep the `data/` folder: your save stays.

## 14. Rebuild it yourself

```sh
git clone --recursive -b fix-adhoc-stale-race-state https://github.com/Sanabrea/psp_mk64_portable.git
cd psp_mk64_portable
```

Then follow [building-macos.md](building-macos.md) on a Mac, or the *Building from source* section of the [README](../README.md) on Linux or WSL. The result is `build/psp/EBOOT.PBP`. A build from the same commit, with the same toolchain, gets the same build id as the release and can play with it. With another toolchain, build every PSP's EBOOT yourself.

## 15. Reporting a problem

If a session still breaks on your PSPs:

1. Reproduce it once.
2. Copy `data/log.txt` and `data/log_prev.txt` from **every** PSP in the session. The logs only make sense side by side.
3. Look for `net: DESYNC at frame N ... differs in:`. The part it names (`players`, `seed`, `timers`, `gamestate`) points at the cause (see the table in section 4), and the `state check` lines show the values on each PSP.
4. Look for `net: frame N waiting for slot S (... ms)` with large times, or `lost the host`. Those are radio problems (range, interference), not desyncs.
5. Open an issue with both logs, the PSP models, the mode, the course, and who was the host.

## 16. Files changed

| File | Change |
|---|---|
| `src/port/net/lockstep.c` | `reset_stale_race_state()` at session start; `sLastReported` starts at `~0` |
| `src/cpu_vehicles_camera_path.c` | `port_bomb_net_reset()` |
| `src/port/psp/assets_gen.c` | ROM read from an offset; `psar:` ROM source; `psar_open_entry()`, `port_psar_has()` |
| `src/port/psp/assets_load.c` | falls back to the ROM packed in the EBOOT |
| `tools/psp/make_psar.py` | `--rom` packs a `ROM1` entry |
| `Makefile.psp` | `eboot-rom` target |
| `tools/psp/rom_to_z64.py` | new: dump conversion and SHA-1 check |
| `docs/real-psp-adhoc-fix.md`, `docs/building-macos.md` | new: this document and the macOS build |
| `docs/adhoc.md`, `README.md` | short notes pointing here |

## 17. Legal

The port layer is MIT licensed, as upstream. The decompiled game code comes from [n64decomp/mk64](https://github.com/n64decomp/mk64). The released EBOOT contains no game data: it is built from your own ROM on the PSP. A ROM-inside EBOOT made with `eboot-rom` contains the game and is for your own console only. Mario Kart 64 is a trademark of Nintendo, and this project is not affiliated with or endorsed by Nintendo.

Credits: [beckerd/psp_mk64_portable](https://github.com/beckerd/psp_mk64_portable) for the port and its ad hoc mode. This branch only adds the fix and the notes above.
