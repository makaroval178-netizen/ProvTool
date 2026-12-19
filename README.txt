ProvTool 1.1.0

New in 1.1.0:
- Launcher guard: when "Province Launcher" starts, ProvTool pauses it and
  shows a "Кто сегодня играет?" picker above all windows (needs 2+ saved
  configs, max 5 configs total). Optional custom launcher path in Settings.
- Applying a config now always writes <folder>/coreconfig.xml (no .bak files).
- Internet required at startup; offline update checks never crash the app.
- Auto-updates from GitHub releases (checked at startup and every 30 min):
  "Обновить" / "Позже" choice, animated download window, auto-restart.
- Hidden developer menu: Ctrl+F1 in the main window, password required.
- Quiet UI sounds (click / success / error), toggle in Settings.
- Fixed theme switching glitches, tray/window icon from icon.ico,
  smoother window resizing, layout adapted to screen resolution.
- installer/dist/ProvTool-Setup.exe: single-file installer that downloads
  all files from GitHub and installs them with a desktop shortcut.

How to run on another Windows PC (no Python needed):
1. Copy the whole folder to a writable place (Desktop or Documents).
2. Run Install-Certificate.cmd once (adds the included ProvTool.cer
   to Trusted Root and Trusted Publisher for the current user).
3. Run ProvTool.exe.

Notes:
- Windows 10/11, 64-bit only.
- settings.enc is bound to this PC/user: on a new PC it is simply
  ignored and default settings are used until you change something.
- Autostart and the desktop shortcut are created automatically.
- Autostart launches silently to tray; the shortcut opens the window.
- Closing the window minimizes ProvTool to tray. Use the tray icon
  ("Show / Exit") to restore or quit.
- In "Configs", select the FOLDER containing coreconfig.xml (usually
  MTA/config), not the file itself. ProvTool writes coreconfig.xml there.
- SmartScreen may still warn until the file gains reputation.
  An EV certificate is the only reliable way to remove that warning.
