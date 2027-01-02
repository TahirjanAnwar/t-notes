# ET-Notes

ET-Notes was called T-Notes until version 1.6.0: an update keeps all your notes, codes and settings.

Your day plan, notes, screenshots, clipboard and codes in one small window, for Windows 10 and 11 and for Macs.
Press **Ctrl+Alt+N** in any program to open it, and again (or Esc) to hide it (on a Mac: **⌘⌥N**).
Press **Ctrl+Alt+D** to draw on the screen: to show something in a presentation, a video call or a recording.
It can also record the screen as a video, or as a short GIF.

![ET-Notes in English](docs/screenshot-en.png)

## The panels

- **Today**: the plan for the day, as a checklist. What you don't finish moves to the next day by itself.
  The arrows show other days. Double-click a task to change it; right-click to move it.
- **Notes**: just write: it saves by itself. The first line is the note's name.
  Ctrl + the mouse wheel makes the text bigger or smaller, as in Notepad (also Ctrl + plus / minus; Ctrl+0 goes
  back to 100%).
- **Quick view**: your screenshots and recordings, each with a little picture: what you save or copy in draw mode,
  its videos and GIFs, and pictures you copy anywhere (a Win+Shift+S screenshot, Copy image in a browser).
  Click the little picture to open it. Its buttons copy it again (to paste in a chat, an email or a folder), show
  it in its folder, or delete it: deleted files go to the **Recycle Bin**, so you can still get them back.
  **Clean all** (the bin at the top) moves them all there, after asking. Copied pictures are kept in
  `%APPDATA%\T-Notes\quick` (the last 50; older ones go to the Recycle Bin).
- **Clipboard**: the last 50 texts you copied (Ctrl+C). Click to copy one again, or keep it in Codes.
  Copies that password managers mark as private are not kept.
- **Codes**: commands, code and keys. One click copies them. It opens from the ⋯ menu (**Codes**), as a window of
  its own. Tick **Secret** for passwords and API keys: they are locked with a PIN, and a copied secret
  leaves the clipboard after 30 seconds (it is not kept in the Win+V history either).

The search box looks in all of them; a closed panel with matches gets a button next to the search box that opens
it. The ⤢ button shows one panel big. The pin keeps ET-Notes on top of other windows.
Both shortcuts can be changed: ⋯ menu → **Change shortcuts**.

### Your own layout: panels and workspaces

- **Move a panel**: drag its title to another place in the window. Drop it on another panel and they share the
  place as tabs. Drag it out of the window, double-click its title, or click its ⧉ button, and it becomes a window of
  its own (the same button puts it back). Panel windows hide and come back with ET-Notes.
- **Close a panel** with its ✕ button; ⋯ menu → **Panels** opens it again.
- **Workspaces**: ⋯ menu → **Workspace** → **Save as a new workspace…** keeps where the panels are now, under a
  name. Pick it there later to get that layout back; **Default** puts everything back as at first.
- ET-Notes remembers the layout, also after a restart.

### Picture type

⋯ menu → **Picture type** (in draw mode: right-click the save button) chooses how pictures are saved:

- **PNG**: the best quality (nothing is lost). The default.
- **JPG**: a smaller file that looks the same (quality 92, all colour detail kept).
- **Smallest file**: ET-Notes makes both and keeps the smaller one.

Tested on screenshots and photos: for photos and video frames a JPG is 4 to 10 times smaller than a PNG. For
screenshots of apps and text, the PNG is usually the smaller file: a JPG that looks just as sharp is 1.5 to 5 times
bigger. **Smallest file** picks the right one for each picture.

## Draw on the screen

Press **Ctrl+Alt+D** in any program, or click the pen button in ET-Notes (it steps aside and comes back after).
The screen holds still and you draw on it. **Esc** ends it.

![Draw mode](docs/screenshot-draw.png)

- **Tools**: pen, highlighter, laser pen (its line fades away), arrow, box, circle, text box, eraser, and move (the
  tapping finger).
  Shift keeps an arrow level (or at 45°), a box square and a circle round. Dragging with the right mouse button rubs
  out.
- **Move**: click the tapping finger (or press M) and drag anything you drew, wrote or pasted: a line at the line itself,
  an empty box or circle also from inside. Drag a corner to make it bigger or smaller (an arrow: one of its ends), and
  press Delete to remove it.
- **Turn**: with the move tool, hold the mouse a little outside a corner of what you chose (an arrow: past one of its
  ends): it becomes a round arrow, and dragging turns the line, shape, text or picture. The round arrow in its middle
  turns it too. Shift turns in steps of 15°. A turned text is straight while you type in it.
- **Round corners**: hold the box button down (or right-click it), and click the box with round corners below it. The
  button then draws those; hold it again for the square one.
- **Colours**: red, yellow, green, blue, white and black. Turn the mouse wheel over a colour to make it lighter or
  darker. ET-Notes remembers it.
- **Laser pen**: turn the mouse wheel to change its colour, all around the colour circle. Over its button on the bar
  this works with every tool.
- **Size**: the mouse wheel (or + and −) makes the pen, the highlighter, the shapes, the text or the eraser bigger or
  smaller, and shows the new size next to the mouse. It works over the bar's tools too, and on the line you are drawing.
- **Text**: click the **T** button (or press T), click where you want to write, and type. The wheel changes the size and
  a colour of the bar the colour. **Esc**, or a click beside it, finishes the text. Click a text to change it, drag it to
  move it. Drag a box first to get lines of that width. Uyghur and Arabic are written from the right.
  On Windows with more than one keyboard language, a small sign at the text shows which one you type now. Alt+Shift and
  Win+Space change it as always, and so do a click on the sign and Ctrl+Space.
- **Boards**: W shows an empty white board, K a black one; the same key goes back to the screen.
  Each one keeps its own drawing until draw mode ends.
- **Pictures**: Ctrl+V pastes a screenshot (Win+Shift+S) or a copied picture. You can also drag picture files in.
  Drag a picture to move it, or a corner to make it bigger or smaller; drag just outside a corner to turn it.
- **Copy and save**: Ctrl+C copies the screen (or board) with your drawing as one picture, to paste in a chat or
  a document.
  Ctrl+S saves it in `Pictures\ET-Notes`, as the picture type says (right-click the save button to change it).
  (Pictures saved before the new name stay in `Pictures\T-Notes`; Quick view still shows them.)
  Both also show up in Quick view.
- **Only one part**: press **S** (or click the crop button) and drag over the part you want. Drag inside it to move
  it, or a corner or a side to make it bigger or smaller. Copy and Save (also the buttons next to it) then take only
  that part. Press S (or the crop button) again to turn it off; Esc removes the area too.
- **The mouse button** (next to the pen) clears the screen and gives you the normal mouse back, to click and type in
  your other windows. Everything you drew or wrote is gone, on the boards too, and only the bar stays. (Undo brings a
  drawing back.) To draw again, click a pen, or press Ctrl+Alt+D: you draw on the screen as it is then.
- **The house button** opens ET-Notes, and your drawing stays over the screen (with the normal mouse). Ctrl+Alt+N does
  the same while you draw.
- **Record**: the record button records a video, the GIF button a GIF of up to 5 seconds (for short movements).
  They record the whole screen, or only the area if you chose one (a red frame shows it). After 3, 2, 1 you have
  the normal mouse: what you do in your windows is recorded, with your drawing over it. Click a pen to draw more
  (the screen holds still while you draw). Click the button again, or press Esc, to stop: a GIF also stops by
  itself after 5 seconds.
  Videos go in `Videos\ET-Notes`, GIFs in `Pictures\ET-Notes`, and each one is also copied, so you can paste it
  straight into a chat, an email or a folder, and shows in Quick view. The bar and the 3, 2, 1 are not in the
  recording.
  Videos have no sound.
- Ctrl+Z undoes, Ctrl+Y does it again. The bin button clears the page. A mouse, a pen or a touch screen all work.

![Copy or save only one part](docs/screenshot-area.png)

| Key | | Key | |
|---|---|---|---|
| P | pen | M | move anything on the page |
| H | highlighter | S | area: copy or save only one part (again: off) |
| L | laser pen (wheel: its colour) | 1 to 6 | colours |
| A | arrow | W / K | white / black board |
| R | box | Ctrl+C / Ctrl+S | copy / save as a picture |
| C | circle | Delete | remove what the move tool chose |
| T | text box | wheel, + / − | bigger or smaller |
| E | eraser | Esc | end draw mode (also the ✕ button) |

Draw mode is a window over the whole screen, so people see your drawing when you share your whole screen in Zoom,
Teams or Meet, and screen recordings have it too.

## Download

Get it from the **[Releases page](https://github.com/TahirjanAnwar/t-notes/releases/latest)**. Nothing else is needed:
no Python, no Git.

- Windows 10 and 11 (64-bit): **`ET-Notes.exe`**
- Mac with Apple Silicon (M1 and newer), macOS 11 and newer: **`ET-Notes-mac-AppleSilicon.dmg`**
- Mac with Intel, macOS 10.15 Catalina and newer: **`ET-Notes-mac-Intel.dmg`**

### On Windows

1. Put `ET-Notes.exe` where you want to keep it (Documents, for example) and double-click it.
2. The first time, Windows may say **"Windows protected your PC"**: click **More info**, then **Run anyway**.
   Windows says this about programs that aren't signed with a paid certificate.
3. ET-Notes opens. From then on it starts with Windows and waits in the tray, near the clock.
   You can turn that off in the ⋯ menu (**Start ET-Notes when Windows starts**).

If you move `ET-Notes.exe` to another folder later, double-click it once in its new place.

### On a Mac

1. Open the `.dmg` and drag **ET-Notes** onto **Applications**.
2. The first time, macOS says it can't check the app, because ET-Notes isn't signed with a paid Apple account:
   - macOS 10.15 to 14: in Applications, right-click (or Control-click) **ET-Notes**, choose **Open**, then **Open**.
   - macOS 15 and newer: open ET-Notes once, then go to **System Settings → Privacy & Security** and click
     **Open Anyway**.
3. ET-Notes lives in the menu bar at the top (its blue note). Press **⌘⌥N** in any app to open it, **⌘⌥D** to draw.
   It starts by itself when you log in; untick **Start ET-Notes when Windows starts** in the ⋯ menu to stop that.
4. Draw mode and recording need the **Screen Recording** permission. macOS asks the first time: switch ET-Notes on
   under **System Settings → Privacy & Security → Screen Recording**, then quit ET-Notes (⋯ menu → **Quit**) and open
   it again. Without it, draw mode only sees your desktop picture (the white and black boards still work).

On a Mac the keys use ⌘ where Windows uses Ctrl: ⌘C and ⌘S copy and save in draw mode, ⌘ + the mouse wheel zooms a
note. A new version doesn't install itself there: its Update button opens the download page.

### From GitHub with Python

For a copy you can change: you need [Python 3.12](https://www.python.org/downloads/) and
[Git](https://git-scm.com/download/win).

1. `git clone https://github.com/TahirjanAnwar/t-notes.git ET-Notes`
2. Double-click **`setup.cmd`** in the `ET-Notes` folder. It installs Qt for Python and Pillow into `.venv`, builds a small
   `T-Notes.exe` starter (it keeps the old name), puts ET-Notes on the desktop and in the Start menu, and starts it.

## Updates

New versions install themselves (on Windows, from version 1.9.0):

- ET-Notes looks for a new version on GitHub when it starts, and every hour after that.
- It downloads the new `ET-Notes.exe` in the background, checks it, and starts it once out of sight. A new version that
  doesn't start on your PC isn't used.
- Then it waits until you aren't using the computer: nobody has touched the keyboard and the mouse for 30 seconds
  (5 minutes when ET-Notes' window is open), nothing is half typed, and draw mode is closed. Then it restarts, and its
  window comes back where it was.
- Until then a blue **Restart** button is at the top of the window: with it you don't have to wait.

**On a Mac** you do it yourself: a message and a blue **Update** button tell you about a new version, and the button
opens the download page.

Your notes, codes and settings stay as they are.
You can also look yourself: ⋯ menu → **Check for updates**. It shows what is new.
The check only asks GitHub which version is the newest: nothing about you or your notes is sent.

A copy from GitHub (with Python) updates itself the same way, with `git pull`: every new commit on GitHub, not only the
releases.

A `T-Notes.exe` from before the new name updates itself the same way and keeps its file name; it is ET-Notes inside.
Version 1.0.0 doesn't have the button yet. To get the new version once by hand: quit it (⋯ menu → **Quit**),
download the new `ET-Notes.exe`, put it in place of the old one and start it.

## Your data

Everything stays on this PC, in `%APPDATA%\T-Notes\t-notes.db` (on a Mac `~/Library/Application Support/T-Notes`),
with a copy each day in `backups\` (the last 14 days). The folder keeps the old name, so nothing has to move.
Secret codes are locked with your PIN and your Windows account (on a Mac: a key in your Keychain), so they open only
on this computer.
If you forget the PIN, the locked codes can't be opened: "Forgot PIN?" deletes them and you make a new PIN.
Bank passwords belong in a password manager, not here.

## Remove ET-Notes

1. In the ⋯ menu, untick **Start ET-Notes when Windows starts**, then click **Quit**.
2. Delete `ET-Notes.exe` (or the folder of a GitHub copy).
3. Your notes stay in `%APPDATA%\T-Notes`. Delete that folder too if you don't need them anymore.

## Languages

English, Uyghur, Turkish, Arabic and Dutch (⋯ menu → Language).

![ET-Notes in Uyghur](docs/screenshot-ug.png)

## For developers

- `tnotes.py`: the window and its panels (Qt dock widgets), Quick view, the tray icon and the clipboard list (Qt for
  Python, PySide6)
- `draw.py`: draw mode (the drawing window, its tools, boards and pictures)
- `record.py`: draw mode's recordings: the screen through Windows (GDI), videos with Windows' own H.264 encoder
  (Media Foundation), GIFs with Pillow
- `pictures.py`: saving pictures as PNG, JPG (Pillow) or the smaller of the two; Quick view's little pictures; the
  Recycle Bin
- `store.py`: everything ET-Notes keeps, in one SQLite file; `vault.py`: the PIN lock (Windows DPAPI + scrypt; on a
  Mac a Keychain key + scrypt)
- `winkeys.py`: the system-wide shortcuts, bringing a window to the front and the keyboard's language (Win32 through
  ctypes); `mackeys.py` the shortcuts and windows on a Mac (Carbon hot keys, AppKit), and draw mode's place over the
  menu bar
- `icons.py`: the icons as small drawings, where the Windows icon font isn't there (a Mac)
- `locales/*.json`: the app's texts in five languages
- `tnotes.spec` and `tools\build_exe.cmd`: build the one-file `dist\ET-Notes.exe` for the Releases page (PyInstaller);
  `tools/build_mac.sh` builds `ET-Notes.app` and its `.dmg` on a Mac (with `requirements-mac.txt`). GitHub builds all
  three for a release (`.github/workflows/build.yml`): a tag like `v1.7.0` makes a draft release with them

Checks:

```
.venv\Scripts\python.exe tools\check_store.py
.venv\Scripts\python.exe tools\check_draw.py
.venv\Scripts\python.exe tools\check_app.py [--exe dist\ET-Notes.exe]
.venv\Scripts\python.exe tools\check_update.py
```

- `check_store.py`: the data part (tasks, notes, codes, clipboard, Quick view's list, PIN lock)
- `check_draw.py`: draw mode on a made-up screen: every tool, the wheel's sizes, the colours' and the laser's wheel, the
  held box button, text boxes and their language sign, undo, the boards, pasting, moving and resizing everything on the
  page, copy and save (PNG, JPG, the smaller one), the area for one part, the mouse and house buttons, recording a video
  and a GIF (from made-up frames), the keys, the speed with many lines, and its texts in all five languages. `--part`
  runs one of its six parts, so they can run at the same time
- `check_app.py`: the real window with real keystrokes and mouse (draw mode too, and its mouse button over Notepad;
  recording a GIF of the white board, and a GIF and a video inside the test's own Notepad; the note's text size; Quick
  view's buttons and the Recycle Bin; moving panels, panel windows and workspaces; how the window comes back after an
  update by itself), in a test copy with its own data. With `--exe` it checks the built `ET-Notes.exe` the same way.
- `check_update.py`: the updates for real. A copy of the built `ET-Notes.exe` updates itself from a little server on
  this PC that plays GitHub (a damaged download and a program that doesn't start are refused, a good one waits until
  nobody uses the PC and is swapped in), and a test clone updates itself with `git pull`. Build `dist\ET-Notes.exe`
  first.
- `tnotes.py --screenshot DIR` with `T_NOTES_HOME` set: pictures of the window in every language, and of draw mode,
  with sample data
- `check_mac.py` (on a Mac; GitHub runs it before each Mac build): the shortcuts, the Keychain lock, the login item,
  recording through Apple's encoder, the icons and the clipboard's private mark

## License

ET-Notes' own code is under the [MIT License](LICENSE): you may use, change and share it, as long as you keep the
copyright notice. `ET-Notes.exe` also contains Python (PSF License), Qt for Python (LGPL v3) and Pillow (MIT-CMU
License), which keep their own licenses. The code and the build recipe are here, so anyone can build it again with their own copy of them.
