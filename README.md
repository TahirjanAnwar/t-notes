# T-Notes

Your day plan, notes, codes and clipboard in one small window, for Windows 10 and 11.
Press **Ctrl+Alt+N** in any program to open it, and again (or Esc) to hide it.

![T-Notes in English](docs/screenshot-en.png)

## The four parts

- **Today**: the plan for the day, as a checklist. What you don't finish moves to the next day by itself.
  The arrows show other days. Double-click a task to change it; right-click to move it.
- **Notes**: just write: it saves by itself. The first line is the note's name.
- **Codes**: commands, code and keys. One click copies them.
  Tick **Secret** for passwords and API keys: they are locked with a PIN, and a copied secret
  leaves the clipboard after 30 seconds (it is not kept in the Win+V history either).
- **Clipboard**: the last 50 texts you copied (Ctrl+C). Click to copy one again, or keep it in Codes.
  Copies that password managers mark as private are not kept.

The search box looks in all four. The ⤢ button shows one part big. The pin keeps T-Notes on top of other windows.

## Download

Get **`T-Notes.exe`** from the **[Releases page](https://github.com/TahirjanAnwar/t-notes/releases/latest)**.
Nothing else is needed: no Python, no Git. It works on Windows 10 and 11 (64-bit).

1. Put `T-Notes.exe` where you want to keep it (Documents, for example) and double-click it.
2. The first time, Windows may say **"Windows protected your PC"**: click **More info**, then **Run anyway**.
   Windows says this about programs that aren't signed with a paid certificate.
3. T-Notes opens. From then on it starts with Windows and waits in the tray, near the clock.
   You can turn that off in the ⋯ menu (**Start T-Notes when Windows starts**).

If you move `T-Notes.exe` to another folder later, double-click it once in its new place.

### From GitHub with Python

For a copy you can change: you need [Python 3.12](https://www.python.org/downloads/) and
[Git](https://git-scm.com/download/win).

1. `git clone https://github.com/TahirjanAnwar/t-notes.git T-Notes`
2. Double-click **`setup.cmd`** in the `T-Notes` folder. It installs Qt for Python into `.venv`, builds a small
   `T-Notes.exe` starter, puts T-Notes on the desktop and in the Start menu, and starts it.

## Updates

T-Notes looks for a new version on GitHub when it starts, and every 6 hours after that. When there is one, a blue
**Update** button shows up at the top of the window, and Windows shows a message.
Click it, then **Install update**: T-Notes downloads the new `T-Notes.exe`, checks it, puts it in place of the old
one and starts again. Your notes, codes and settings stay as they are.
You can also look yourself: ⋯ menu → **Check for updates**.
The check only asks GitHub which version is the newest: nothing about you or your notes is sent.

A copy from GitHub (with Python) updates itself the same way, with `git pull`.

T-Notes 1.0.0 doesn't have the button yet. To get 1.1.0 once by hand: quit T-Notes (⋯ menu → **Quit**), download
the new `T-Notes.exe`, put it in place of the old one and start it.

## Your data

Everything stays on this PC, in `%APPDATA%\T-Notes\t-notes.db`, with a copy each day in `backups\` (the last 14 days).
Secret codes are locked with your PIN and your Windows account, so they open only on this PC.
If you forget the PIN, the locked codes can't be opened: "Forgot PIN?" deletes them and you make a new PIN.
Bank passwords belong in a password manager, not here.

## Remove T-Notes

1. In the ⋯ menu, untick **Start T-Notes when Windows starts**, then click **Quit**.
2. Delete `T-Notes.exe` (or the folder of a GitHub copy).
3. Your notes stay in `%APPDATA%\T-Notes`. Delete that folder too if you don't need them anymore.

## Languages

English, Uyghur, Turkish, Arabic and Dutch (⋯ menu → Language).

![T-Notes in Uyghur](docs/screenshot-ug.png)

## For developers

- `tnotes.py`: the window, the tray icon and the clipboard list (Qt for Python, PySide6)
- `store.py`: everything T-Notes keeps, in one SQLite file; `vault.py`: the PIN lock (Windows DPAPI + scrypt)
- `winkeys.py`: the system-wide shortcut and bringing the window to the front (Win32 through ctypes)
- `locales/*.json`: the app's texts in five languages
- `tnotes.spec` and `tools\build_exe.cmd`: build the one-file `dist\T-Notes.exe` for the Releases page (PyInstaller)

Checks:

```
.venv\Scripts\python.exe tools\check_store.py
.venv\Scripts\python.exe tools\check_app.py [--exe dist\T-Notes.exe]
.venv\Scripts\python.exe tools\check_update.py
```

- `check_store.py`: the data part (tasks, notes, codes, clipboard, PIN lock)
- `check_app.py`: the real window with real keystrokes, in a test copy with its own data. With `--exe` it checks
  the built `T-Notes.exe` the same way.
- `check_update.py`: the update button for real. A copy of the built `T-Notes.exe` updates itself from a little
  server on this PC that plays GitHub (a damaged download is refused, a good one is swapped in), and a test clone
  updates itself with `git pull`. Build `dist\T-Notes.exe` first.
- `tnotes.py --screenshot DIR` with `T_NOTES_HOME` set: pictures of the window in every language, with sample data

## License

T-Notes' own code is under the [MIT License](LICENSE): you may use, change and share it, as long as you keep the
copyright notice. `T-Notes.exe` also contains Python (PSF License) and Qt for Python (LGPL v3), which keep their
own licenses. The code and the build recipe are here, so anyone can build it again with their own copy of them.
