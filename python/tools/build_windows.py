"""Build a standalone Windows folder in a disposable build directory."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    build = ROOT / "build-python"
    build.mkdir(exist_ok=True)
    metadata = build / "version.txt"
    metadata.write_text('''VSVersionInfo(
  ffi=FixedFileInfo(filevers=(0,2,0,25), prodvers=(0,2,0,25), mask=0x3f,
      flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)),
  kids=[StringFileInfo([StringTable('080404B0', [
      StringStruct('CompanyName','Owfulw 哦好风'),
      StringStruct('FileDescription','余岸 Stillshore · Python 版'),
      StringStruct('FileVersion','0.2.0.25'),
      StringStruct('ProductName','余岸 Stillshore'),
      StringStruct('ProductVersion','0.2.0-python.25'),
      StringStruct('OriginalFilename','Stillshore.exe')])]),
      VarFileInfo([VarStruct('Translation',[2052,1200])])])
''', encoding="utf-8")
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
               "--name", "Stillshore", "--version-file", str(metadata),
               "--icon", str(ROOT / "bin/images/Stillshore.ico"), "--paths", str(ROOT / "python"),
               "--copy-metadata", "pygame-ce", "--distpath", str(ROOT / "build-python-dist"),
               "--workpath", str(build), "--specpath", str(ROOT / "build-python-spec")]
    for source, destination in (("bin/images", "bin/images"), ("bin/sounds", "bin/sounds"),
                                ("python/stillshore/data.json", "stillshore")):
        command += ["--add-data", str(ROOT / source) + ";" + destination]
    command.append(str(ROOT / "python/run.py"))
    environment = os.environ.copy()
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONUSERBASE"] = str(build / "user")
    subprocess.run(command, cwd=ROOT, env=environment, check=True)


if __name__ == "__main__":
    main()
