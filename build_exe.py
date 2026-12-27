#!/usr/bin/env python3
"""Build a standalone Windows executable with PyInstaller.

Usage:
    pip install pyinstaller -r requirements.txt
    python build_exe.py

The executable is written to dist/JobScout/.
"""

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Installing PyInstaller...")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "pyinstaller"]
        )

    dist_dir = os.path.join(HERE, "dist")
    build_dir = os.path.join(HERE, "build")
    for d in (dist_dir, build_dir):
        if os.path.exists(d):
            shutil.rmtree(d)

    entry = os.path.join(HERE, "job_scouter_entry.py")
    print("Creating entry script...")
    with open(entry, "w", encoding="utf-8") as f:
        f.write(
            "from job_scouter.gui import main\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        )

    print("Building executable (this may take a minute)...")
    subprocess.check_call([
        sys.executable, "-m", "PyInstaller",
        "--name", "JobScout",
        "--windowed",
        "--onefile",
        "--add-data", f"{HERE}{os.pathsep}.",
        entry,
        "--distpath", dist_dir,
        "--workpath", build_dir,
        "--specpath", build_dir,
    ])

    os.remove(entry)
    exe_path = os.path.join(dist_dir, "JobScout.exe")
    if os.path.exists(exe_path):
        print(f"\nDone! Executable: {exe_path}")
    else:
        print(f"\nBuild finished. Check {dist_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
