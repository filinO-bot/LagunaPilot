# Laguna Pilot

[Русский](README.md) · **English** · [GPL v3.0](LICENSE)

An unofficial Windows x64 assistant for the “Нашествие осьминожек” puzzle in Laguna Rosa. It reads the visible board, suggests moves and can control the mouse when you enable Autopilot. The application interface is in English (the game itself is expected to run in Russian, which the reward-panel recognition relies on; an English game client is also recognized on Linux).

> [!WARNING]
> **Account ban risk.** [Sections 4.C and 4.D of the Steam Subscriber Agreement](https://store.steampowered.com/subscriber_agreement/#4) prohibit gameplay automation, including earning rewards without player input. You may lose access to a game or account. Use Autopilot only where automation is permitted. Check the game and platform rules. The source code license does not grant permission to automate gameplay.

![Demo board, suggested moves and Autopilot controls](docs/demo.png)

## Run from source

Install Python 3.12 x64 with the `py` launcher on Windows x64. Extract the project to a separate folder and run these commands there in PowerShell.

```powershell
.\setup.bat
.\run.bat
```

Setup creates a local `.venv`, downloads pinned dependencies from PyPI and runs the tests. Use `run.bat` for subsequent launches. The app opens on a generated demo board with mouse control disabled.

## Linux (X11)

Experimental. Requires an X11 session (or XWayland with `DISPLAY` set; native Wayland cannot capture or inject input). Python 3.12.

```bash
./setup.sh
./run.sh
```

Uses `python-xlib` (XTest) instead of Win32. The window must have WM class or process name containing `lagunarosa` (e.g. under Wine/Proton), or be a browser tab titled Laguna Rosa. **Hold F8 (or Esc) to stop.** The journal is stored in `~/.local/share/LagunaRosaAssistant/`.

The interface language (English or Russian) is chosen with the **English / Русский** buttons at the top right. The choice is remembered. The game client can be in either language.

## Modes

| Control | Function |
| --- | --- |
| Open frame | Open a local image for offline analysis and optional manual correction. |
| Observe | Observe the active game window and log board changes without moving the mouse. |
| Start autopilot | Drag blocks and single shells, wait for cascades to finish and recalculate the next move. |

1. Open a round already in progress. Keep the full 8 × 10 board, border and preview strip visible. Select `LagunaRosa.exe` or the experimental browser mode for a tab titled Laguna Rosa.
2. Start with observation to check recognition. For Autopilot, choose 1–1000 moves or **No limit** for unlimited moves in the current round. Acknowledge the account risk.
3. Automatic reward confirmation is enabled by default. Autopilot can press **Ок** on a recognized Russian **НАГРАДЫ** panel at startup or after a move. If the panel persists, it can retry once after verifying it again.
4. Start the mode and switch to the game within **6 seconds**. Keep the mouse free and the window stationary while Autopilot runs.

**Hold F8 to stop** until the assistant returns. Losing focus also stops the session. Input already delivered to the game cannot be undone. The app does not start new rounds or purchase attempts.

## Changes in 0.8

- When a prediction fails, Autopilot checks the new board before planning another move. If one score counter is unreadable, a rise in the other counter plus a changed preview or evidence of a cascade can confirm progress. Conflicting readings may still stop the session.
- Recovery history stays on your computer. It helps rank safe moves in similar positions. The app does not retry unconfirmed drags.
- **Spend shells when stuck, up to 58,000 points** allows spending a gold or turquoise shell when no safe slide is available and the round score is below 58,000. Autopilot checks stock and simulates splitting the blocks first. It can use at most one shell before the next slide. This option starts off and resets after each session. The music box is never used.

## Troubleshooting

If the session stops, check focus and board visibility. Wait for animations to finish, inspect the current position and restart the mode. The app does not repeat an unconfirmed drag. A dash in the wave counter means the exact number of waves after a refill is unknown. Changes in scale, language or game artwork can affect recognition.

## Privacy

Images are processed locally. The GUI journal is stored at `%LOCALAPPDATA%\LagunaRosaAssistant\laguna.sqlite`. Saving board crops is off by default. When enabled, retention limits of 7 days and 120 MB are applied when saving. The database and manual exports are outside these limits. Keep databases, screenshots and logs containing personal information out of public issues.

## Build and license

Run `build.bat` to install dependencies, run tests, package with PyInstaller and perform a startup check. The executable is `dist\LagunaPilot\LagunaPilot.exe`. Building replaces that output directory. Keep the entire folder, including `_internal`, together.

Project code is distributed under [GNU GPL version 3](LICENSE) (`GPL-3.0-only`), without warranty. See [third-party components and materials](THIRD_PARTY.md). This project is independent of Valve and the game developers.
