# T-Notes

Your day plan, notes, codes and clipboard in one small window.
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

## Install

1. Python 3.12 is needed (`py -3.12`).
2. Double-click `setup.cmd`. It builds `T-Notes.exe`, puts T-Notes on the desktop and in the Start menu, and starts it.

T-Notes starts with Windows and waits in the tray, near the clock. You can turn that off in the ⋯ menu.

## Your data

Everything stays on this PC, in `%APPDATA%\T-Notes\t-notes.db`, with a copy each day in `backups\` (the last 14 days).
Secret codes are locked with your PIN and your Windows account, so they open only on this PC.
If you forget the PIN, the locked codes can't be opened: "Forgot PIN?" deletes them and you make a new PIN.
Bank passwords belong in a password manager, not here.

## Languages

English, Uyghur, Turkish, Arabic and Dutch (⋯ menu → Language).

![T-Notes in Uyghur](docs/screenshot-ug.png)

## Checks

- `.venv\Scripts\python.exe tools\check_store.py`: the data part (tasks, notes, codes, clipboard, PIN lock)
- `.venv\Scripts\python.exe tools\check_app.py`: the real window with real keystrokes, in a test copy with its own data
- `tnotes.py --screenshot DIR` with `T_NOTES_HOME` set: pictures of the window in every language, with sample data
