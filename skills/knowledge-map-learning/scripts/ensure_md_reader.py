"""Check and install the offline Markdown HTML Reader bundled with knowledge-map-learning."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "md-html-reader"
ASSET_FILES = (
    "md-reader.html",
    "md2html.py",
    "MdHtmlReader.cs",
    "generate_icon.ps1",
    "install_context_menu.ps1",
    "uninstall_context_menu.ps1",
    "app.ico",
)


def default_install_dir() -> Path:
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            return Path(local_app) / "MdHtmlReader"
        return Path.home() / "AppData" / "Local" / "MdHtmlReader"
    return Path.home() / ".local" / "share" / "md-html-reader"


def find_csc() -> Path | None:
    candidates = [
        Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"),
        Path(r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def _check_win_registry_cmd() -> tuple[bool, Path | None]:
    if sys.platform != "win32":
        return False, None
    import winreg

    keys = [
        r"Software\Classes\SystemFileAssociations\.md\shell\MdHtmlReader\command",
        r"Software\Classes\Applications\MdHtmlReader.exe\shell\open\command",
    ]
    for subkey in keys:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as k:
                val, _ = winreg.QueryValueEx(k, "")
                exe_str = str(val).strip()
                if exe_str.startswith('"'):
                    exe_str = exe_str.split('"', 2)[1]
                else:
                    exe_str = exe_str.split(" ", 1)[0]
                exe_path = Path(exe_str)
                if exe_path.is_file():
                    return True, exe_path
        except OSError:
            continue
    return False, None


def check_reader(target: Path | None = None) -> dict:
    """Check whether the Markdown HTML Reader (and Windows context menu) is installed."""
    candidates: list[Path] = []
    if target is not None:
        candidates.append(target)
    else:
        candidates.append(default_install_dir())
        if sys.platform == "win32":
            candidates.append(Path(r"D:\develop\tools\md-html-reader"))

    found_dir: Path | None = None
    found_exe: Path | None = None
    for d in candidates:
        html_ok = (d / "md-reader.html").is_file()
        if sys.platform == "win32":
            exe_p = d / "MdHtmlReader.exe"
            if html_ok and exe_p.is_file():
                found_dir = d
                found_exe = exe_p
                break
        elif html_ok:
            found_dir = d
            break

    reg_ok, reg_exe = _check_win_registry_cmd()
    if target is None and reg_ok and reg_exe is not None and found_dir is None:
        if (reg_exe.parent / "md-reader.html").is_file():
            found_dir = reg_exe.parent
            found_exe = reg_exe

    installed = found_dir is not None
    return {
        "installed": installed,
        "context_menu_registered": reg_ok if sys.platform == "win32" else True,
        "reader_dir": str(found_dir) if found_dir else None,
        "exe_path": str(found_exe) if found_exe else None,
        "default_target": str(target or default_install_dir()),
        "platform": sys.platform,
    }


def install_reader(target: Path | None = None, skip_registry: bool = False) -> dict:
    """Install bundled reader assets, compile MdHtmlReader.exe on Windows, and register context menu."""
    if not ASSETS_DIR.is_dir():
        raise FileNotFoundError(f"找不到內附閱讀器資產目錄：{ASSETS_DIR}")

    dest = (target or default_install_dir()).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    for fname in ASSET_FILES:
        src = ASSETS_DIR / fname
        if src.is_file():
            shutil.copy2(src, dest / fname)

    exe_path: Path | None = None
    compiled = False
    registered = False

    if sys.platform == "win32":
        ico_path = dest / "app.ico"
        if not ico_path.is_file() and (dest / "generate_icon.ps1").is_file():
            subprocess.run(
                ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(dest / "generate_icon.ps1")],
                check=True,
                capture_output=True,
                text=True,
            )

        csc = find_csc()
        cs_file = dest / "MdHtmlReader.cs"
        if csc and cs_file.is_file():
            out_exe = dest / "MdHtmlReader.exe"
            cmd = [str(csc), "/nologo", "/optimize+", "/target:winexe"]
            if ico_path.is_file():
                cmd.append(f"/win32icon:{ico_path}")
            cmd.extend([f"/out:{out_exe}", str(cs_file)])
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            exe_path = out_exe
            compiled = out_exe.is_file()

        if compiled and not skip_registry and (dest / "install_context_menu.ps1").is_file():
            subprocess.run(
                ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(dest / "install_context_menu.ps1")],
                check=True,
                capture_output=True,
                text=True,
            )
            registered = True

    return {
        "ok": True,
        "reader_dir": str(dest),
        "exe_path": str(exe_path) if exe_path else None,
        "compiled": compiled,
        "context_menu_registered": registered,
        "platform": sys.platform,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="檢查或安裝離線 Markdown HTML 閱讀器")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="檢查本機是否已安裝閱讀器")
    p_check.add_argument("--target", help="指定檢查目標資料夾")

    p_inst = sub.add_parser("install", help="安裝閱讀器並註冊右鍵選單")
    p_inst.add_argument("--target", help="指定安裝資料夾")
    p_inst.add_argument("--skip-registry", action="store_true", help="僅部署檔案與編譯，不寫入 Windows 登錄檔")

    args = parser.parse_args(argv)
    target = Path(args.target).resolve() if args.target else None

    if args.cmd == "check":
        print(json.dumps(check_reader(target), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "install":
        print(json.dumps(install_reader(target, skip_registry=args.skip_registry), ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
