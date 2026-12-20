# PyInstaller recipe for the ET-Notes people download: one ET-Notes.exe on Windows, ET-Notes.app on a Mac. Neither
# needs Python. (setup.cmd's T-Notes.exe is something else: a small starter for a copy from GitHub, with its .venv;
# it keeps its old name, like the data folder and the start-with-Windows entry: ET-Notes was T-Notes until 1.6.0.)
#
#   Windows:  tools\build_exe.cmd                                               -> dist\ET-Notes.exe
#             or: .venv\Scripts\python.exe -m PyInstaller tnotes.spec --noconfirm --clean
#   macOS:    tools/build_mac.sh arm64 | x86_64                                  -> dist-*/ET-Notes-mac-*.dmg
# GitHub builds all three for a release (.github/workflows/build.yml).
import platform
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
VERSION = re.search(r'^VERSION = "([^"]+)"', (ROOT / "tnotes.py").read_text(encoding="utf-8"), re.M).group(1)
MAC = sys.platform == "darwin"

datas = [(str(ROOT / "locales" / "*.json"), "locales"),
         (str(ROOT / "assets" / ("t-notes.png" if MAC else "t-notes.ico")), "assets")]
# Of Pillow only its core is needed (draw mode's GIFs and JPGs): not its fonts, colour profiles, AVIF and WebP parts
PIL_EXTRAS = ["PIL._avif", "PIL._webp", "PIL._imagingft", "PIL._imagingcms", "PIL._imagingmath", "PIL._imagingtk",
              "PIL._imagingmorph", "PIL.ImageQt", "PIL.ImageTk", "PIL.ImageFont", "PIL.ImageCms"]
# The other system's helpers stay out. keyring (the Mac's Keychain) finds its backends at run time: name it.
OTHER_SYSTEM = ["winkeys"] if MAC else ["mackeys", "keyring", "objc", "AppKit", "Foundation", "Quartz",
                                        "AVFoundation", "CoreMedia"]
a = Analysis([str(ROOT / "tnotes.py")], pathex=[str(ROOT)], datas=datas,
             hiddenimports=["keyring.backends.macOS"] if MAC else [],
             excludes=["tkinter", "unittest", "pydoc_data", "xmlrpc", *PIL_EXTRAS, *OTHER_SYSTEM], noarchive=False)

if MAC:
    a.datas = [entry for entry in a.datas if "/translations/" not in entry[0].replace("\\", "/").lower()]
    pyz = PYZ(a.pure)
    intel = platform.machine() == "x86_64"
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ET-Notes", console=False, upx=False,
              argv_emulation=False)
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="ET-Notes")
    app = BUNDLE(coll, name="ET-Notes.app", icon=str(ROOT / "assets" / "t-notes.png"),
                 bundle_identifier="com.tproduction.tnotes", version=VERSION,
                 info_plist={
                     "CFBundleName": "ET-Notes",
                     "CFBundleDisplayName": "ET-Notes",
                     "CFBundleShortVersionString": VERSION,
                     "CFBundleVersion": VERSION,
                     "LSUIElement": True,           # lives in the menu bar (like the tray on Windows), no Dock icon
                     "LSMinimumSystemVersion": "10.15" if intel else "11.0",
                     "NSHighResolutionCapable": True,
                     "NSHumanReadableCopyright": "© 2026 TahirjanAnwar, MIT License",
                 })
else:
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)

    # Left out: what ET-Notes never uses (Qt's own translations, TLS and network plugins, SVG (only a Mac draws its
    # icons with it), OpenGL, picture formats other than its .ico and what draw mode pastes: JPEG, GIF and WebP; PNG
    # and BMP are built into Qt), and what a build PC's PATH can slip in, like Git's OpenSSL or another program's
    # copy of the Windows C runtime (Windows 10 and 11 have that built in).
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
            StringStruct("FileDescription", "ET-Notes: day plan, notes, screenshots, clipboard and codes"),
            StringStruct("FileVersion", VERSION),
            StringStruct("InternalName", "ET-Notes"),
            StringStruct("LegalCopyright", "© 2026 TahirjanAnwar, MIT License"),
            StringStruct("OriginalFilename", "ET-Notes.exe"),
            StringStruct("ProductName", "ET-Notes"),
            StringStruct("ProductVersion", VERSION)])]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])])])
    version_file = Path(workpath) / "version_info.txt"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(str(info), encoding="utf-8")

    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="ET-Notes", console=False, upx=False,
              icon=str(ROOT / "assets" / "t-notes.ico"), version=str(version_file))
