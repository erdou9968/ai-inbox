#!/usr/bin/env python3
"""ai-inbox: Cross-platform unified AI inbox setup and management CLI.

Zero third-party dependencies (Python 3.9+ standard library only).
Supports Windows, macOS, and Linux.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

START_MARKER = "<!-- ai-inbox:start -->"
END_MARKER = "<!-- ai-inbox:end -->"
BLOCK_PATTERN = re.compile(
    rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
    re.DOTALL,
)
SUPPORTED_AI_COUNT = 14


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def resolve_home(sandbox: str | None) -> Path:
    if sandbox:
        home = Path(sandbox).expanduser().resolve() / "home"
        home.mkdir(parents=True, exist_ok=True)
        return home
    return Path.home()


def config_file_path(home: Path) -> Path:
    return home / ".config" / "ai-inbox" / "config.json"


def load_config(home: Path) -> dict[str, Any]:
    cfg_path = config_file_path(home)
    if not cfg_path.is_file():
        return {}
    try:
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(home: Path, data: dict[str, Any]) -> None:
    cfg_path = config_file_path(home)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def default_inbox_path(home: Path, sandbox: str | None) -> Path:
    if sandbox:
        return Path(sandbox).expanduser().resolve() / "AI_Inbox"
    if platform.system() == "Windows":
        d_drive = Path("D:/")
        if d_drive.exists():
            return d_drive / "AI_Inbox"
    return home / "AI_Inbox"


def detect_rule_targets(home: Path) -> list[dict[str, Any]]:
    """Detect installed AI tools by their config directories (read-only)."""
    targets: list[dict[str, Any]] = []

    def add_target(
        tool_id: str,
        name: str,
        detect_dir: Path,
        rule_file: Path,
        dedicated_file: bool = False,
    ) -> None:
        if detect_dir.exists():
            targets.append(
                {
                    "id": tool_id,
                    "name": name,
                    "config_dir": str(detect_dir),
                    "rule_file": str(rule_file),
                    "rule_exists": rule_file.is_file(),
                    "dedicated_file": dedicated_file,
                }
            )

    # Antigravity / Gemini: prefer ~/.gemini/config/rules/ai-inbox.md if rules dir exists
    gemini_rules_dir = home / ".gemini" / "config" / "rules"
    gemini_dir = home / ".gemini"
    if gemini_rules_dir.exists():
        add_target(
            "antigravity",
            "Antigravity / Gemini",
            gemini_rules_dir,
            gemini_rules_dir / "ai-inbox.md",
            dedicated_file=True,
        )
    elif gemini_dir.exists():
        add_target(
            "gemini",
            "Antigravity / Gemini",
            gemini_dir,
            gemini_dir / "GEMINI.md",
            dedicated_file=False,
        )

    add_target("codex", "Codex", home / ".codex", home / ".codex" / "AGENTS.md")
    add_target("claude", "Claude Code", home / ".claude", home / ".claude" / "CLAUDE.md")
    add_target(
        "cursor",
        "Cursor",
        home / ".cursor",
        home / ".cursor" / "rules" / "ai-inbox.md",
        dedicated_file=True,
    )
    add_target(
        "windsurf",
        "Windsurf",
        home / ".codeium" / "windsurf",
        home / ".codeium" / "windsurf" / "memories" / "global_rules.md",
    )
    add_target("trae", "Trae", home / ".trae", home / ".trae" / "user_rules.md")
    add_target(
        "opencode",
        "OpenCode",
        home / ".config" / "opencode",
        home / ".config" / "opencode" / "AGENTS.md",
    )
    add_target("kimi", "Kimi Code", home / ".kimi", home / ".kimi" / "AGENTS.md")
    add_target("qwen", "Qwen Code", home / ".qwen", home / ".qwen" / "QWEN.md")

    # DeepSeek Harness: ~/.dsh or ~/.deepseek
    if (home / ".dsh").exists():
        add_target("dsh", "DeepSeek Harness", home / ".dsh", home / ".dsh" / "AGENTS.md")
    elif (home / ".deepseek").exists():
        add_target(
            "deepseek",
            "DeepSeek Harness",
            home / ".deepseek",
            home / ".deepseek" / "AGENTS.md",
        )

    add_target(
        "codebuddy",
        "CodeBuddy",
        home / ".codebuddy",
        home / ".codebuddy" / "CODEBUDDY.md",
    )
    add_target("zcode", "ZCode", home / ".zcode", home / ".zcode" / "AGENTS.md")
    add_target("minimax", "MiniMax", home / ".minimax", home / ".minimax" / "AGENTS.md")
    add_target(
        "workbuddy",
        "WorkBuddy",
        home / ".workbuddy",
        home / ".workbuddy" / "AGENTS.md",
    )

    return targets


def detect_ahk_v2() -> str | None:
    if platform.system() != "Windows":
        return None
    candidates = [
        Path(r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"),
        Path(r"C:\Program Files\AutoHotkey\v2\AutoHotkey32.exe"),
        Path(r"C:\Program Files\AutoHotkey\AutoHotkey64.exe"),
    ]
    localappdata = os.environ.get("LOCALAPPDATA")
    if localappdata:
        candidates.extend(
            [
                Path(localappdata) / "Programs" / "AutoHotkey" / "v2" / "AutoHotkey64.exe",
                Path(localappdata) / "Programs" / "AutoHotkey" / "v2" / "AutoHotkey32.exe",
                Path(localappdata) / "Programs" / "AutoHotkey" / "AutoHotkey64.exe",
            ]
        )
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    for name in ("AutoHotkey64.exe", "AutoHotkey32.exe", "AutoHotkey.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


def detect_hotkey_env(sandbox: str | None) -> dict[str, Any]:
    system = platform.system()
    if system == "Windows":
        ahk = None if sandbox else detect_ahk_v2()
        return {
            "platform": "Windows",
            "tool": "AutoHotkey v2",
            "installed": bool(ahk),
            "executable": ahk,
            "install_hint": None if ahk else "winget install AutoHotkey.AutoHotkey",
        }
    if system == "Darwin":
        pbpaste = shutil.which("pbpaste")
        osascript = shutil.which("osascript")
        return {
            "platform": "macOS",
            "tool": "pbpaste + osascript",
            "installed": bool(pbpaste and osascript),
            "executable": pbpaste,
            "install_hint": None,
        }
    return {
        "platform": system,
        "tool": "xclip / wl-paste",
        "installed": bool(shutil.which("wl-paste") or shutil.which("xclip")),
        "executable": shutil.which("wl-paste") or shutil.which("xclip"),
        "install_hint": "Install wl-clipboard (Wayland) or xclip (X11) if you want hotkey capture.",
    }


def build_rule_block(inbox_path: Path) -> str:
    processed_path = inbox_path / "processed"
    return "\n".join(
        [
            START_MARKER,
            "## 统一 AI 收件箱（ai-inbox）",
            f"- 收件箱目录：`{inbox_path}`；归档目录：`{processed_path}`。",
            "- 平时不主动读取收件箱内文件内容；需要确认时只列文件名与修改时间。",
            "- 当用户说“读收件”“看收件箱”或明确要求处理收件箱时，全量读取根目录待处理文件（忽略 `README.md`、`processed/` 和 `_scripts/`）并按要求执行。",
            "- 处理完成后立刻将已处理文件移入 `processed/`，保持收件箱干净。",
            END_MARKER,
        ]
    )


def build_inbox_readme(inbox_path: Path) -> str:
    return f"""# AI 收件箱（ai-inbox）

这里是你与本机所有 AI 工具共用的统一收件箱：`{inbox_path}`。

## 使用方式

1. **放东西进来**：选中文字或复制文件按快捷键一键存入，或直接把文件拖到这里。
2. **让任意 AI 处理**：对任意已接通的 AI 说一句“**读收件**”或“**看收件箱**”。
3. **自动归档**：AI 处理完后，会把已处理文件移入 `processed/`，保持根目录清爽。

## 共读协议（给 AI 看）

- **平时只列不抢读**：未被要求读收件箱时，不要主动读取本目录文件内容。
- **口令触发全量处理**：用户说“读收件”或“看收件箱”时，读取根目录全部待处理文件（忽略 `README.md`、`processed/` 和 `_scripts/`）并执行。
- **阅后即归档**：处理完成后立即移入 `processed/`，避免下次重复处理。
"""


def build_ahk_script(inbox_path: Path) -> str:
    # Escape double quotes just in case
    safe_dir = str(inbox_path).replace('"', '`"')
    return f"""; ai-inbox clipboard-to-file helper (AutoHotkey v2)
; Press Alt+C to save selected text (or copied files) into the unified inbox.
#Requires AutoHotkey v2.0
#SingleInstance Force
#MaxThreadsPerHotkey 1

SaveDir := "{safe_dir}"

#HotIf !WinActive("ahk_exe WindowsTerminal.exe") && !WinActive("ahk_exe powershell.exe") && !WinActive("ahk_exe pwsh.exe") && !WinActive("ahk_exe cmd.exe") && !WinActive("ahk_exe mintty.exe") && !WinActive("ahk_exe wezterm-gui.exe")
!c:: {{
    global SaveDir
    static lastText := "", lastFile := "", lastTick := 0

    ; Wait for Alt+C release to prevent key repeat or Alt interfering with Ctrl+C
    KeyWait("c")
    KeyWait("Alt")

    oldClip := ClipboardAll()
    A_Clipboard := ""
    Send("^c")
    gotNew := ClipWait(0.6, 1)
    if !gotNew
        A_Clipboard := oldClip

    DirCreate(SaveDir)
    stamp := FormatTime(A_Now, "yyyyMMdd-HHmmss")

    if DllCall("IsClipboardFormatAvailable", "UInt", 15) {{
        ; CF_HDROP: copied files from Explorer
        copiedCount := 0
        lastDest := ""
        for path in StrSplit(A_Clipboard, "`n", "`r") {{
            if (path != "" && FileExist(path) && !InStr(FileExist(path), "D")) {{
                SplitPath(path, &name)
                dest := SaveDir "\\" name
                if FileExist(dest)
                    dest := SaveDir "\\" stamp "_" name
                FileCopy(path, dest)
                lastDest := dest
                copiedCount++
            }}
        }}
        if (copiedCount = 1)
            ShowToast("已存入 1 个文件", lastDest, true)
        else if (copiedCount > 1)
            ShowToast("已存入 " copiedCount " 个文件", SaveDir, true)
        else
            ShowToast("未找到可复制的文件", "请先选中文件后再按 Alt+C", false)
    }} else {{
        text := A_Clipboard
        if (text = lastText && A_TickCount - lastTick < 3000 && FileExist(lastFile)) {{
            ShowToast("相同内容刚刚已保存", lastFile, false)
        }} else if (Trim(text) = "") {{
            ShowToast("剪贴板里没有文字", "请先选中文字或复制文件后再按 Alt+C", false)
        }} else {{
            head := RegExReplace(SubStr(Trim(text), 1, 20), '[\\\\/:*?"<>|\\r\\n\\t#]', " ")
            head := Trim(RegExReplace(head, "\\s+", " "))
            suffix := (head != "") ? ("_" head) : ""
            file := SaveDir "\\clip_" stamp suffix ".md"
            baseFile := file
            num := 1
            while FileExist(file) {{
                file := SubStr(baseFile, 1, -3) "_" num ".md"
                num++
            }}
            FileAppend(text, file, "UTF-8-RAW")
            lastText := text
            lastFile := file
            lastTick := A_TickCount
            ShowToast("已存入统一收件箱", file, true)
        }}
    }}

    ; Restore original clipboard so user's clipboard is untouched
    if gotNew
        A_Clipboard := oldClip
}}
#HotIf

; Truncate long file paths cleanly while keeping drive/prefix and filename
ShortenPath(text, maxLen := 50) {{
    if (StrLen(text) <= maxLen)
        return text
    if InStr(text, "\\") {{
        SplitPath(text, &fileName, &dirPath)
        if (StrLen(fileName) >= maxLen - 6)
            return SubStr(fileName, 1, maxLen - 3) "..."
        keepLeft := maxLen - StrLen(fileName) - 5
        if (keepLeft >= 6)
            return SubStr(dirPath, 1, keepLeft) "...\\" fileName
        return "...\\" fileName
    }}
    return SubStr(text, 1, maxLen - 3) "..."
}}

; Modern light translucent rounded card toast (Windows 11 DWM rounded corners + smooth fade)
ShowToast(title, detail := "", isSuccess := true) {{
    static toastGui := ""
    static toastTimer := ""
    static alpha := 0
    static phase := ""

    if IsObject(toastTimer) {{
        SetTimer(toastTimer, 0)
        toastTimer := ""
    }}
    if IsObject(toastGui) {{
        toastGui.Destroy()
        toastGui := ""
    }}

    winW := 420
    padX := 18
    padY := 14
    hintW := 46
    contentW := winW - (padX * 2)

    g := Gui("+AlwaysOnTop -Caption +ToolWindow +E0x20")
    g.BackColor := "FFFFFF"
    g.MarginX := padX
    g.MarginY := padY

    ; Apply Windows 11 native rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2)
    ; and hairline light-gray border (DWMWA_BORDER_COLOR = 34, COLORREF 0x00E1D5CB = RGB #CBD5E1)
    try {{
        DllCall("dwmapi\\DwmSetWindowAttribute", "Ptr", g.Hwnd, "Int", 33, "Int*", 2, "Int", 4)
        DllCall("dwmapi\\DwmSetWindowAttribute", "Ptr", g.Hwnd, "Int", 34, "Int*", 0x00E1D5CB, "Int", 4)
    }}

    ; Row 1: Emerald check badge + dark charcoal title + subtle right-aligned Alt+C hint
    badgeText := isSuccess ? "✓" : "•"
    badgeColor := isSuccess ? "16A34A" : "D97706"
    g.SetFont("s12 Bold c" badgeColor, "Segoe UI")
    g.AddText("x" padX " y" padY " w18 h22 Center BackgroundTrans", badgeText)

    g.SetFont("s11 Bold c111827", "Microsoft YaHei UI")
    g.AddText("x" (padX + 24) " y" padY " w" (contentW - 24 - hintW - 8) " h22 +0x8000 BackgroundTrans", title)

    g.SetFont("s9 Norm c94A3B8", "Segoe UI")
    g.AddText("x" (winW - padX - hintW) " y" (padY + 2) " w" hintW " h18 Right BackgroundTrans", "Alt+C")

    ; Row 2: Medium gray saved path / subtitle with ellipsis fallback
    if (detail != "") {{
        g.SetFont("s9 Norm c64748B", "Microsoft YaHei UI")
        g.AddText("x" padX " y" (padY + 27) " w" contentW " h18 +0x8000 BackgroundTrans", ShortenPath(detail, 54))
    }}

    winH := (detail != "") ? 72 : 50

    ; Position dead-center on the primary work area
    MonitorGetWorkArea(, &workLeft, &workTop, &workRight, &workBottom)
    x := (workLeft + workRight - winW) // 2
    y := (workTop + workBottom - winH) // 2

    toastGui := g
    alpha := 0
    phase := "in"

    g.Show("NoActivate Hide w" winW " h" winH)
    WinSetTransparent(0, g)
    g.Show("NoActivate x" x " y" y " w" winW " h" winH)

    toastTimer := ToastTick
    SetTimer(toastTimer, 16)

    ToastTick() {{
        if !IsObject(toastGui) {{
            if IsObject(toastTimer) {{
                SetTimer(toastTimer, 0)
                toastTimer := ""
            }}
            return
        }}

        if (phase = "in") {{
            alpha += 26
            if (alpha >= 230) {{
                alpha := 230
                WinSetTransparent(alpha, toastGui)
                phase := "hold"
                SetTimer(toastTimer, -1600)
                return
            }}
            WinSetTransparent(alpha, toastGui)
        }} else if (phase = "hold") {{
            phase := "out"
            SetTimer(toastTimer, 16)
        }} else if (phase = "out") {{
            alpha -= 22
            if (alpha <= 0) {{
                SetTimer(toastTimer, 0)
                toastTimer := ""
                toastGui.Destroy()
                toastGui := ""
                return
            }}
            WinSetTransparent(alpha, toastGui)
        }}
    }}
}}
"""


def build_mac_script(inbox_path: Path) -> str:
    safe_dir = str(inbox_path).replace('"', '\\"')
    folder_name = inbox_path.name.replace('"', '\\"')
    return f"""#!/usr/bin/env bash
# ai-inbox clipboard-to-file helper for macOS
# Bind this script to a hotkey via macOS Shortcuts / Automator / Raycast.
set -euo pipefail

SAVE_DIR="{safe_dir}"
INBOX_LABEL="{folder_name}"
mkdir -p "$SAVE_DIR"

TEXT="$(pbpaste || true)"
TRIMMED="$(printf '%s' "$TEXT" | tr -d '[:space:]')"
if [ -z "$TRIMMED" ]; then
  osascript -e 'display notification "剪贴板里没有文字" with title "ai-inbox"'
  exit 0
fi

STAMP="$(date '+%Y%m%d-%H%M%S')"
HEAD="$(printf '%s' "$TEXT" | tr '\\r\\n\\t' '   ' | sed 's/^ *//' | cut -c1-20 | sed 's/[\\/:*?"<>|#]/ /g' | tr -s ' ' | sed 's/^ *//;s/ *$//')"

if [ -n "$HEAD" ]; then
  FILE="$SAVE_DIR/clip_${{STAMP}}_${{HEAD}}.md"
else
  FILE="$SAVE_DIR/clip_${{STAMP}}.md"
fi

BASE="$FILE"
NUM=1
while [ -e "$FILE" ]; do
  FILE="${{BASE%.md}}_${{NUM}}.md"
  NUM=$((NUM + 1))
done

printf '%s' "$TEXT" > "$FILE"
osascript -e "display notification \\"✓ 已存到 ${{INBOX_LABEL}}\\" with title \\"ai-inbox\\""
"""


def inject_rule_file(rule_path: Path, block: str, dry_run: bool) -> str:
    """Idempotently inject or update the marked rule block. Returns action label."""
    if rule_path.is_file():
        original = rule_path.read_text(encoding="utf-8")
        if BLOCK_PATTERN.search(original):
            updated = BLOCK_PATTERN.sub(lambda _: block, original, count=1)
            if updated == original:
                return "unchanged"
            if not dry_run:
                rule_path.write_text(updated, encoding="utf-8")
            return "updated"
        sep = "\n\n" if original and not original.endswith("\n\n") else ("" if not original else "\n")
        if original and not original.endswith("\n"):
            sep = "\n\n"
        updated = f"{original}{sep}{block}\n"
        if not dry_run:
            rule_path.write_text(updated, encoding="utf-8")
        return "appended"

    if not dry_run:
        rule_path.parent.mkdir(parents=True, exist_ok=True)
        rule_path.write_text(block + "\n", encoding="utf-8")
    return "created"


def remove_rule_block(rule_path: Path, dedicated_file: bool, dry_run: bool) -> str:
    """Remove only the ai-inbox marked block from a rule file."""
    if not rule_path.is_file():
        return "missing"
    original = rule_path.read_text(encoding="utf-8")
    if not BLOCK_PATTERN.search(original):
        return "not_found"

    cleaned = BLOCK_PATTERN.sub("", original)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    if not cleaned and dedicated_file:
        if not dry_run:
            rule_path.unlink()
        return "deleted_empty_dedicated_file"

    new_content = (cleaned + "\n") if cleaned else ""
    if not dry_run:
        rule_path.write_text(new_content, encoding="utf-8")
    return "removed_block"


def create_windows_startup_shortcut(
    ahk_exe: str, script_path: Path, dry_run: bool
) -> dict[str, Any]:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return {"created": False, "reason": "APPDATA not set"}
    startup_dir = (
        Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    )
    shortcut_path = startup_dir / "ai-inbox-clip2file.lnk"
    if dry_run:
        return {"created": False, "dry_run": True, "shortcut_path": str(shortcut_path)}
    if not startup_dir.exists():
        return {"created": False, "reason": "Startup directory not found"}

    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{str(shortcut_path).replace(chr(39), chr(39)*2)}'); "
        f"$s.TargetPath = '{ahk_exe.replace(chr(39), chr(39)*2)}'; "
        f"$s.Arguments = '\"{str(script_path).replace(chr(39), chr(39)*2)}\"'; "
        f"$s.WorkingDirectory = '{str(script_path.parent).replace(chr(39), chr(39)*2)}'; "
        "$s.Description = 'ai-inbox Alt+C clipboard saver'; "
        "$s.Save()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        return {"created": True, "shortcut_path": str(shortcut_path)}
    except Exception as exc:
        return {"created": False, "reason": str(exc), "shortcut_path": str(shortcut_path)}


def cmd_scan(args: argparse.Namespace) -> dict[str, Any]:
    t0 = time.perf_counter()
    home = resolve_home(args.sandbox)
    rule_targets = detect_rule_targets(home)
    hotkey = detect_hotkey_env(args.sandbox)
    elapsed_s = time.perf_counter() - t0

    return {
        "command": "scan",
        "platform": platform.system(),
        "sandbox": str(Path(args.sandbox).resolve()) if args.sandbox else None,
        "default_inbox": str(default_inbox_path(home, args.sandbox)),
        "scanned_tools_count": SUPPORTED_AI_COUNT,
        "detected_count": len(rule_targets),
        "elapsed_ms": round(elapsed_s * 1000, 2),
        "elapsed_sec": round(elapsed_s, 2),
        "rule_targets": rule_targets,
        "hotkey": hotkey,
    }


def cmd_install(args: argparse.Namespace) -> dict[str, Any]:
    t0 = time.perf_counter()
    home = resolve_home(args.sandbox)
    existing_cfg = load_config(home)

    if args.inbox:
        raw_inbox = Path(args.inbox).expanduser()
        if args.sandbox and not raw_inbox.is_absolute():
            inbox_path = (Path(args.sandbox).expanduser().resolve() / raw_inbox).resolve()
        else:
            inbox_path = raw_inbox.resolve()
    elif existing_cfg.get("inbox_path"):
        inbox_path = Path(existing_cfg["inbox_path"])
    else:
        inbox_path = default_inbox_path(home, args.sandbox)

    processed_dir = inbox_path / "processed"
    scripts_dir = inbox_path / "_scripts"
    readme_path = inbox_path / "README.md"

    if not args.dry_run:
        inbox_path.mkdir(parents=True, exist_ok=True)
        processed_dir.mkdir(parents=True, exist_ok=True)
        scripts_dir.mkdir(parents=True, exist_ok=True)
        readme_path.write_text(build_inbox_readme(inbox_path), encoding="utf-8")

    # Generate platform hotkey helper scripts
    generated_scripts: list[str] = []
    ahk_path = scripts_dir / "clip2file.ahk"
    mac_path = scripts_dir / "clip2file_mac.sh"

    if platform.system() == "Windows":
        if not args.dry_run:
            ahk_path.write_text(build_ahk_script(inbox_path), encoding="utf-8")
        generated_scripts.append(str(ahk_path))
    elif platform.system() == "Darwin":
        if not args.dry_run:
            mac_path.write_text(build_mac_script(inbox_path), encoding="utf-8")
            mac_path.chmod(mac_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        generated_scripts.append(str(mac_path))
    else:
        # On Linux, still generate macOS shell reference script for portability
        if not args.dry_run:
            mac_path.write_text(build_mac_script(inbox_path), encoding="utf-8")
            mac_path.chmod(mac_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        generated_scripts.append(str(mac_path))

    # Detect and inject rules idempotently
    rule_targets = detect_rule_targets(home)
    block = build_rule_block(inbox_path)
    injected_results: list[dict[str, Any]] = []

    seen_rule_files: set[str] = set()
    for target in rule_targets:
        rpath = Path(target["rule_file"])
        action = inject_rule_file(rpath, block, args.dry_run)
        seen_rule_files.add(str(rpath))
        injected_results.append(
            {
                "id": target["id"],
                "name": target["name"],
                "rule_file": str(rpath),
                "dedicated_file": target["dedicated_file"],
                "action": action,
            }
        )

    # Also refresh any previously recorded rule files that still exist
    for prev in existing_cfg.get("injected_rules", []):
        prev_file = prev.get("rule_file")
        if prev_file and prev_file not in seen_rule_files and Path(prev_file).is_file():
            action = inject_rule_file(Path(prev_file), block, args.dry_run)
            injected_results.append(
                {
                    "id": prev.get("id", "custom"),
                    "name": prev.get("name", "Previously configured"),
                    "rule_file": prev_file,
                    "dedicated_file": bool(prev.get("dedicated_file", False)),
                    "action": action,
                }
            )

    # Hotkey status and optional Windows Startup shortcut (never touched in sandbox/dry-run)
    hotkey = detect_hotkey_env(args.sandbox)
    startup_info: dict[str, Any] | None = None
    if platform.system() == "Windows" and hotkey["installed"] and hotkey["executable"]:
        if args.sandbox:
            startup_info = {
                "created": False,
                "skipped_reason": "sandbox mode (real Windows Startup untouched)",
            }
        else:
            startup_info = create_windows_startup_shortcut(
                hotkey["executable"], ahk_path, args.dry_run
            )

    if not args.dry_run:
        save_config(
            home,
            {
                "inbox_path": str(inbox_path),
                "processed_path": str(processed_dir),
                "scripts": generated_scripts,
                "injected_rules": [
                    {
                        "id": item["id"],
                        "name": item["name"],
                        "rule_file": item["rule_file"],
                        "dedicated_file": item["dedicated_file"],
                    }
                    for item in injected_results
                ],
                "startup_shortcut": (
                    startup_info.get("shortcut_path")
                    if startup_info and startup_info.get("created")
                    else existing_cfg.get("startup_shortcut")
                ),
                "updated_at": utc_now_iso(),
            },
        )

    elapsed_s = time.perf_counter() - t0
    return {
        "command": "install",
        "dry_run": bool(args.dry_run),
        "sandbox": str(Path(args.sandbox).resolve()) if args.sandbox else None,
        "inbox_path": str(inbox_path),
        "processed_path": str(processed_dir),
        "readme_path": str(readme_path),
        "generated_scripts": generated_scripts,
        "scanned_tools_count": SUPPORTED_AI_COUNT,
        "detected_count": len(rule_targets),
        "elapsed_ms": round(elapsed_s * 1000, 2),
        "elapsed_sec": round(elapsed_s, 2),
        "injected_rules": injected_results,
        "hotkey": hotkey,
        "startup_shortcut": startup_info,
    }


def cmd_status(args: argparse.Namespace) -> dict[str, Any]:
    home = resolve_home(args.sandbox)
    cfg = load_config(home)
    if not cfg:
        return {
            "command": "status",
            "installed": False,
            "message": "ai-inbox is not configured yet. Run `setup.py install` first.",
        }

    inbox_path = Path(cfg["inbox_path"])
    pending_files: list[dict[str, Any]] = []
    if inbox_path.is_dir():
        for entry in sorted(inbox_path.iterdir(), key=lambda p: p.name.lower()):
            if entry.is_dir():
                continue
            if entry.name.lower() == "readme.md" or entry.name.startswith("."):
                continue
            st = entry.stat()
            mtime = datetime.datetime.fromtimestamp(
                st.st_mtime, tz=datetime.timezone.utc
            ).isoformat(timespec="seconds")
            pending_files.append(
                {
                    "name": entry.name,
                    "size_bytes": st.st_size,
                    "modified_utc": mtime,
                }
            )

    return {
        "command": "status",
        "installed": True,
        "inbox_path": str(inbox_path),
        "inbox_exists": inbox_path.is_dir(),
        "processed_path": cfg.get("processed_path"),
        "pending_count": len(pending_files),
        "pending_files": pending_files,
        "injected_rules_count": len(cfg.get("injected_rules", [])),
        "updated_at": cfg.get("updated_at"),
    }


def cmd_uninstall(args: argparse.Namespace) -> dict[str, Any]:
    home = resolve_home(args.sandbox)
    cfg = load_config(home)

    targets_by_path: dict[str, bool] = {}
    for item in cfg.get("injected_rules", []):
        if item.get("rule_file"):
            targets_by_path[item["rule_file"]] = bool(item.get("dedicated_file", False))
    for target in detect_rule_targets(home):
        targets_by_path.setdefault(target["rule_file"], bool(target["dedicated_file"]))

    cleaned: list[dict[str, str]] = []
    for rfile, dedicated in targets_by_path.items():
        action = remove_rule_block(Path(rfile), dedicated, args.dry_run)
        if action not in ("missing", "not_found"):
            cleaned.append({"rule_file": rfile, "action": action})

    shortcut_removed = False
    shortcut_path = cfg.get("startup_shortcut")
    if shortcut_path and not args.sandbox:
        sp = Path(shortcut_path)
        if sp.is_file():
            if not args.dry_run:
                sp.unlink()
            shortcut_removed = True

    cfg_path = config_file_path(home)
    config_removed = False
    if cfg_path.is_file():
        if not args.dry_run:
            cfg_path.unlink()
        config_removed = True

    return {
        "command": "uninstall",
        "dry_run": bool(args.dry_run),
        "sandbox": str(Path(args.sandbox).resolve()) if args.sandbox else None,
        "cleaned_rules": cleaned,
        "startup_shortcut_removed": shortcut_removed,
        "config_removed": config_removed,
        "inbox_preserved": True,
        "inbox_path": cfg.get("inbox_path"),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="setup.py",
        description="ai-inbox: Unified AI inbox scanner & configurator.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_scan = sub.add_parser("scan", help="Read-only scan of local AI tool rule directories.")
    p_scan.add_argument("--sandbox", help="Run against an isolated sandbox directory.")

    p_install = sub.add_parser("install", help="Create inbox, inject rules, and generate hotkey helper.")
    p_install.add_argument("--inbox", help="Custom inbox directory path.")
    p_install.add_argument("--dry-run", action="store_true", help="Preview changes without writing files.")
    p_install.add_argument("--sandbox", help="Run against an isolated sandbox directory.")

    p_status = sub.add_parser("status", help="List pending inbox files without reading contents.")
    p_status.add_argument("--sandbox", help="Run against an isolated sandbox directory.")

    p_uninstall = sub.add_parser("uninstall", help="Remove injected rule blocks without deleting inbox files.")
    p_uninstall.add_argument("--dry-run", action="store_true", help="Preview uninstall without modifying files.")
    p_uninstall.add_argument("--sandbox", help="Run against an isolated sandbox directory.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "scan": cmd_scan,
        "install": cmd_install,
        "status": cmd_status,
        "uninstall": cmd_uninstall,
    }
    result = handlers[args.subcommand](args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
