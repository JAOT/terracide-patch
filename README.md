# Terracide unofficial patch: wine, widescreen and high resolutions

Unofficial patch for **Terracide** (SIMIS / Eidos Interactive, 1997), the 3D space shooter.
It gets the game running under **wine on Linux** using wine's own DirectDraw. You don't need dgVoodoo2 or DxWnd.
It also unlocks modern resolutions with a correct 16:9 field of view and draws the levels much further ahead.

![1920x1080 in-game](screenshots/ingame-1920x1080.png)

## What it does

| Group | Fix |
|---|---|
| `boot` | The game hangs on the SIMIS splash under wine: the `GetSystemPaletteEntries` check is forced to succeed. Also crashes with *privileged instruction* in `S3DTKW.DLL` (S3 port I/O): those two instructions become `nop`. |
| `modes` | Graphics Configuration hid every mode wider than 1024. Now 1920x1080, 1920x1200, 2560x1440 and the others show up. |
| `fov` | Hor+ field of view. The projection factor was `width / 320`, which zooms in at wide resolutions and pushes the 3D HUD off screen. Now it is `height / 240`, in all six places it is computed. At factor 6 and above (1440 lines or more) the game also moved its near clipping plane twice as far, cutting the HUD and the ship nose; that level is now capped. The polygon near clipping plane also grew with resolution (`500 << level`), so at 1080p the parts of the cockpit weapon closest to the camera were cut off. It now stays at the low-resolution value. |
| `modeswitch` | Changing resolution while the game runs no longer leaves a black screen (only stars) under wine. |
| `drawdist` | Longer draw distance. The next rooms at the end of a corridor are no longer black until you get close. See below. |

![2560x1440 in-game](screenshots/ingame-2560x1440.png)

![1920x1200 after switching at runtime](screenshots/ingame-1920x1200.png)

### Why the screen went black after changing mode (wine)

The game keeps its textures in system memory. Wine's ddraw keeps a GPU copy of each one ("draw texture").
When the mode changes in exclusive full screen, wined3d resets the device and that GPU copy is discarded. Wine still marks it as up to date, so it never uploads it again.
Every textured triangle then renders black. The stars are drawn into the back buffer by the CPU, so they still showed. On Windows, system-memory textures are never lost, so the game never reloads them.

The patch adds a 64-byte routine, [`texture_touch_stub.s`](texture_touch_stub.s), in the unused tail of `.text` (whose VirtualSize grows from `0xc4e6d` to `0xc5000`).
It is called where the game re-registers each texture with the new Direct3D device. It does a `Lock`/`Unlock` on the surface, so wine uploads it again. On Windows it is harmless.

| Before | After |
|---|---|
| ![before](screenshots/before-fix-black-screen.png) | ![after](screenshots/midmission-switch-1920x1080.png) |

### Draw distance

The black area at the end of long corridors isn't fog or a limit in the executable. Every shape in the game (room, corridor, object) carries its own draw range: the third line of its `.FSD` file, inside `Shapes/levels/*/teracide.zap`. Corridors and rooms use 100 to 200, which shows only three or four corridor segments ahead. Large objects use thousands; the planet uses 8000.

The `drawdist` group multiplies every range by 8, capped at 2000, and leaves ranges already above the cap alone. It rewrites the 16 level shape archives, keeping each original as `teracide.zap.orig`, and always starts from that copy, so you can re-run it with other values:

```bash
python3 terracide_patch.py /path/to/Terracide --only drawdist --drawdist-scale 4 --drawdist-max 1000
```

More geometry is drawn, so large areas cost more GPU time. Pieces of other rooms showing through walls are possible where the designers relied on the short range. Use `--only drawdist --revert` to undo only this part.

## Requirements

- The original 1997 Terracide CD version (`TERAWIN.EXE` sha256 `e9722ee0…6de1`, `S3DTKW.DLL` sha256 `7eab7765…05ad6`). The game files are **not** included. You need your own copy.
- Python 3 (only the standard library).

## Installing

```bash
python3 terracide_patch.py /path/to/Terracide
```

- Each file is backed up as `TERAWIN.EXE.orig` / `S3DTKW.DLL.orig` (and `Shapes/levels/*/teracide.zap.orig` for `drawdist`) before the first change.
- Every patch checks the original bytes first. On an unknown version nothing is written.
- Applying it twice is safe.

Other options:

```bash
python3 terracide_patch.py --list                          # list the groups
python3 terracide_patch.py /path/to/Terracide --skip fov   # everything except the FOV
python3 terracide_patch.py /path/to/Terracide --revert     # undo
```

## Running on Linux (wine)

Use the included [`terracide.sh`](terracide.sh), copied into the game folder. It forces wine's builtin ddraw (wined3d):

```sh
WINEDLLOVERRIDES="ddraw=b;d3dimm=b;winmm=n,b" wine TERAWIN.EXE
```

- **Resolution:** pick it in *Game → Graphics Configuration* (press `Alt` to show the menu bar). The game remembers the mode after a clean *File → Exit*.
- **In a window:** `./terracide.sh --window 1920x1080` runs the game in a wine virtual desktop of its own, a normal window on your Linux desktop. Keep *Full Screen* ticked in Graphics Configuration: the game still thinks it is full screen, and the window resizes to whatever resolution you pick there, so choose one smaller than your screen. The game's own windowed mode (*Full Screen* unticked) doesn't work: it only renders in 16-bit colour, and on a 32-bit desktop it gives up and returns to full screen. The window size follows the game: 640x480 during the intro videos, then the resolution saved in the game, so the number after `--window` is only the starting size. Pick your resolution once in the game and leave with *File → Exit* so it is remembered. If your wine prefix already has *Emulate a virtual desktop* turned on in `winecfg`, the game already runs in that window, so `--window` just says so and starts the game normally instead of opening a second wine desktop.
- **CD music:** without the CD, use the standalone virtual CD audio `winmm.dll` from [DxWnd](https://sourceforge.net/projects/dxwnd/) (`winmm.dll`, `winmm.ini`, `dxwplay.dll` and the ogg/vorbis DLLs), with the tracks in `Music/TrackNN.wav`. That is why `winmm=n,b` is in the overrides.

Tested with wine 9.0 (Ubuntu/Linux Mint), Intel Haswell GPU, at 320x200 up to 2560x1440.

## Windows

Confirmed working on Windows. In a game folder already set up with **dgVoodoo2**, replace `TERAWIN.EXE` and `S3DTKW.DLL` with the patched files and run `TERAWIN.EXE` directly. **DxWnd is no longer needed.** dgVoodoo2 stays as the DirectDraw/Direct3D wrapper. Keep the `.orig` backups anyway.

## Gamepad (AntiMicroX profile)

The game's own joystick support is limited, so [`gamepad/Terracide.amgp`](gamepad/Terracide.amgp) maps an Xbox-style controller to the keyboard controls with [AntiMicroX](https://github.com/AntiMicroX/antimicrox) (Linux; on Flathub as `io.github.antimicrox.antimicrox`).

| Controller | Key | Action |
|---|---|---|
| Left stick | Arrows | pitch / turn (stick up = nose down, flight style) |
| Right stick | Home / End / Delete / PageDown | strafe up / down / left / right |
| RT / LT | Q / E | fire main weapon / detonate |
| RB / LB | A / Z | faster / slower |
| A / B | X / C | fire left / right weapon |
| X / Y | F / D | flare / roll |
| D-pad right / left | next / previous weapon family (1→6) | sends the next/previous number key |
| D-pad up / down | 1 / 7 | photon family (also resyncs the cycle) / guided missile |
| Back / Start | I / Esc | info / menu |
| LS / RS click | V / G | camera / zoom |

Load it in AntiMicroX and keep AntiMicroX running while you play.

The weapon cycle uses six AntiMicroX sets, one per weapon family, so next and previous always agree. All other buttons are the same in every set, and the set number in the AntiMicroX window changes as you cycle. The cycle assumes you start on family 1. If you change weapons with the keyboard, press D-pad up to resync. A family you don't own yet is skipped by the game, but the cycle still moves on.

A second profile, [`gamepad/Terracide-custom.amgp`](gamepad/Terracide-custom.amgp), is the author's own layout. It uses the same weapon cycle but different buttons:

| Controller | Key | Action |
|---|---|---|
| Left stick | Arrows | pitch / turn |
| Right stick up / down, D-pad up / down | Home / End | strafe up / down |
| X / B | Delete / PageDown | strafe left / right |
| Y / A | A / Z | faster / slower |
| LT | D | roll |
| LB | C | fire right weapon |
| RB | Enter | fire main weapon (not a default key: bind Enter to the main weapon in *Game → Configure Keys*) |
| D-pad right / left | next / previous weapon family | |
| Back | 1 | photon family (resyncs the cycle) |


**Hide the pad from the game under wine.** Terracide also reads the joystick directly (winmm). On an Xbox-style pad the trigger axes rest at one end, not in the centre, so as soon as you touch the pad the ship keeps drifting (e.g. sliding left). Disable the pad for wine only; AntiMicroX still sees it. Either run `wine control joy.cpl`, select the controller and click *Disable*, or set it in the registry (use the name wine shows in `joy.cpl`; an Amazon pad appears as "Amazon Luna Controller"):

```sh
wine reg add 'HKCU\Software\Wine\DirectInput\Joysticks' /v 'Amazon Luna Controller' /t REG_SZ /d disabled /f
```

Restart the game afterwards. On Windows, JoyToKey or similar plus disabling the game's joystick use gives the same result.
If AntiMicroX says it cannot open `/dev/uinput`, don't run it as root. Add a udev rule once instead, then reopen AntiMicroX (or log in again):

```sh
echo 'SUBSYSTEM=="misc", KERNEL=="uinput", OPTIONS+="static_node=uinput", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/60-antimicrox-uinput.rules
sudo udevadm control --reload-rules && sudo udevadm trigger --name-match=uinput
```

## Cheat codes

Found in `TERAWIN.EXE` (checked with a case-insensitive compare). Type them in *Help → Cheats*, preferably during a mission. English and French builds use the English codes, the German build the German ones. The effects come from the game code and its own on-screen messages (`Data/teracide.zap`).

| Code (EN/FR) | Code (DE) | Effect |
|---|---|---|
| `barnsley` | `Hebel` | Invulnerable (toggle) |
| `welk` | `Klage` | All guns available |
| `phaal` | `Otto` | Unlimited ammo (toggle) |
| `clam_chariot` | `Pizza` | "Loads of cheats": invulnerable + unlimited ammo + all guns |
| `batfinc` | `Camp` | Full shields |
| `yams` | `Energie` | Refills energy/consumables (shows the wrong message, "GO ANYWHERE") |
| `top_trumps` | `Mobil` | Refills everything to maximum |
| `popov` | `frei` | Go anywhere: fly through walls (toggle) |
| `nozzle` | `gnade` | Unlocks all episodes and levels |
| `puff` | `Links` | Probably activates the level objective/exit (skip level), once per level |
| `fill` | `fill` | Wireframe mode (toggle) |
| `drugssuck` | `bibel` | Probably toggles a debug overlay |

`puff` and `drugssuck` come from reading the code only and haven't been tried in game. Any cheat marks the game as cheated and zeroes that game's score counters.

## Português (resumo)

Patch não oficial para o Terracide (1997) correr no wine sem dgVoodoo2/DxWnd, com resoluções altas, campo de visão 16:9, troca de resolução com o jogo a correr sem ecrã negro e distância de desenho maior (o fundo dos corredores deixa de ficar negro; ajustável com `--drawdist-scale` / `--drawdist-max`). No Windows basta substituir os dois ficheiros numa pasta com o dgVoodoo2 e correr o TERAWIN.EXE diretamente, sem DxWnd.
Para jogar numa janela no Linux: `./terracide.sh --window 1920x1080`, com *Full Screen* ligado no jogo (a janela ajusta-se à resolução escolhida).
Corre `python3 terracide_patch.py <pasta do jogo>`: faz cópia de segurança e verifica os bytes antes de alterar. Os ficheiros do jogo não estão incluídos.
Para comando tipo Xbox: perfil AntiMicroX em `gamepad/Terracide.amgp`, com setas esquerda/direita do D-pad para percorrer as armas; há também um segundo perfil, `gamepad/Terracide-custom.amgp`, com a disposição do autor (ver tabela acima; regra udev para o `/dev/uinput`, sem correr como root). No wine, desliga o comando em `wine control joy.cpl` (senão o jogo também o lê e a nave anda sozinha).
Códigos de batota (*Help → Cheats*): ver a tabela "Cheat codes" acima (por exemplo `clam_chariot` liga invencível, munição ilimitada e todas as armas).

## Disclaimer

Not affiliated with SIMIS or Eidos. Terracide is a trademark of its respective owners. This repository contains only the patcher, the patch byte offsets and documentation; no game code or data.
