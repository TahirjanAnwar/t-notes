# PyInstaller recipe for the T-Notes.exe people download: one file that runs without Python.
# (setup.cmd's T-Notes.exe is something else: a small starter for a copy from GitHub, with its own .venv.)
#
#   tools\build_exe.cmd                                                        -> dist\T-Notes.exe
#   or: .venv\Scripts\python.exe -m PyInstaller tnotes.spec --noconfirm --clean
import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ROOT = Path(SPECPATH)
VERSION = re.search(r'^VERSION = "([^"]+)"', (ROOT / "tnotes.py").read_text(encoding="utf-8"), re.M).group(1)

datas = [(str(ROOT / "locales" / "*.json"), "locales"),
         (str(ROOT / "assets" / "t-notes.ico"), "assets")]
# Of Pillow only its core is needed (draw mode's GIFs): not its fonts, colour profiles, AVIF and WebP parts
PIL_EXTRAS = ["PIL._avif", "PIL._webp", "PIL._imagingft", "PIL._imagingcms", "PIL._imagingmath", "PIL._imagingtk",
              "PIL._imagingmorph", "PIL.ImageQt", "PIL.ImageTk", "PIL.ImageFont", "PIL.ImageCms"]
a = Analysis([str(ROOT / "tnotes.py")], pathex=[str(ROOT)], datas=datas,
             excludes=["tkinter", "unittest", "pydoc_data", "xmlrpc", *PIL_EXTRAS], noarchive=False)


# Left out: what T-Notes never uses (Qt's own translations, TLS and network plugins, SVG, OpenGL, picture formats
# other than its .ico and what draw mode pastes: JPEG, GIF and WebP; PNG and BMP are built into Qt), and what a build
# PC's PATH can slip in, like Git's OpenSSL or another program's copy of the Windows C runtime (Windows 10 and 11
# have that built in).
SKIP_FOLDERS = ("pyside6/translations/", "pyside6/plugins/tls/", "pyside6/plugins/networkinformation/",
                "pyside6/plugins/iconengines/", "pyside6/plugins/generic/", "pyside6/plugins/styles/")
ONLY_THESE = {"pyside6/plugins/platforms/": {"qwindows.dll"},
              "pyside6/plugins/imageformats/": {"qico.dll", "qjpeg.dll", "qgif.dll", "qwebp.dll"}}
SKIP_FILES = {"ucrtbase.dll", "libssl-3-x64.dll", "libcrypto-3-x64.dll", "opengl32sw.dll", "qt6svg.dll"}


def needed(entry) -> bool:
    name = entry[0].replace("\\", "/").lower()
    for folder, keep in ONLY_THESE.items():
        if name.startswith(folder):
            return name[len(folder):] in keep
    file = name.rsplit("/", 1)[-1]
    return not (name.startswith(SKIP_FOLDERS) or file.startswith("api-ms-win-") or file in SKIP_FILES)


a.binaries = [entry for entry in a.binaries if needed(entry)]
a.datas = [entry for entry in a.datas if needed(entry)]
pyz = PYZ(a.pure)

numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("CompanyName", "T-production"),
        StringStruct("FileDescription", "T-Notes: day plan, notes, codes and clipboard"),
        StringStruct("FileVersion", VERSION),
        StringStruct("InternalName", "T-Notes"),
        StringStruct("LegalCopyright", "© 2026 TahirjanAnwar, MIT License"),
        StringStruct("OriginalFilename", "T-Notes.exe"),
        StringStruct("ProductName", "T-Notes"),
        StringStruct("ProductVersion", VERSION)])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])
version_file = Path(workpath) / "version_info.txt"
version_file.parent.mkdir(parents=True, exist_ok=True)
version_file.write_text(str(info), encoding="utf-8")

exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="T-Notes", console=False, upx=False,
          icon=str(ROOT / "assets" / "t-notes.ico"), version=str(version_file))
