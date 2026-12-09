#!/usr/bin/env python3
"""Sync Quickshell ii Material 3 colors into ~/.config/roshzen palette files."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def real_home() -> Path:
    home = os.path.expanduser("~")
    if "/.config/agy-accounts/profiles/" in home:
        home = home.split("/.config/agy-accounts/profiles/", 1)[0]
    return Path(home)


def atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def sync_palette(colors_file: Path, roshzen_dir: Path, theme_name: str = "dynamic") -> bool:
    if not colors_file.is_file() or not roshzen_dir.is_dir():
        return False

    colors = json.loads(colors_file.read_text(encoding="utf-8"))
    bg = str(colors.get("background") or "#07070B").upper()
    bg_sec = str(colors.get("surface_container_low") or colors.get("surface") or "#181822").upper()
    surface = str(colors.get("surface_container") or "#20202A").upper()
    primary = str(colors.get("primary") or "#8B5CF6").upper()
    secondary = str(colors.get("secondary") or "#A78BFA").upper()
    highlight = str(colors.get("tertiary") or "#22D3EE").upper()
    bright_sec = str(colors.get("primary_fixed_dim") or secondary).upper()
    bright_hi = str(colors.get("tertiary_fixed_dim") or highlight).upper()
    text_primary = str(colors.get("on_surface") or "#FFFFFF").upper()
    text_secondary = str(colors.get("on_surface_variant") or "#A1A1AA").upper()
    border = str(colors.get("outline_variant") or "#2E2E3A").upper()

    short_name = theme_name.removeprefix("roshzen_")
    palette_label = {
        "violet": "ROSHZEN OS",
        "cyan": "ROSHZEN Cyber Cyan",
        "emerald": "ROSHZEN Emerald",
        "crimson": "ROSHZEN Crimson",
        "mocha": "Pure Black Mocha",
    }.get(short_name, "ROSHZEN OS (Shell Sync)")

    atomic_write(
        roshzen_dir / "active-theme.json",
        json.dumps(
            {
                "name": short_name,
                "palette_name": palette_label,
                "bg": bg,
                "surface": bg_sec,
                "primary": primary,
                "secondary": secondary,
                "highlight": highlight,
                "bright_secondary": bright_sec,
                "bright_highlight": bright_hi,
                "cursor": secondary,
            },
            indent=2,
        )
        + "\n",
    )

    atomic_write(
        roshzen_dir / "palette.json",
        json.dumps(
            {
                "bg_primary": bg,
                "bg_secondary": bg_sec,
                "surface": surface,
                "accent_primary": primary,
                "accent_secondary": secondary,
                "highlight": highlight,
                "text_primary": text_primary,
                "text_secondary": text_secondary,
                "border": border,
            },
            indent=2,
        )
        + "\n",
    )

    atomic_write(
        roshzen_dir / "palette.css",
        "/* ROSHZEN OS Color System (Synced from Quickshell) */\n"
        f"@define-color roshzen_bg_primary {bg};\n"
        f"@define-color roshzen_bg_secondary {bg_sec};\n"
        f"@define-color roshzen_surface {surface};\n"
        f"@define-color roshzen_accent_primary {primary};\n"
        f"@define-color roshzen_accent_secondary {secondary};\n"
        f"@define-color roshzen_text_primary {text_primary};\n"
        f"@define-color roshzen_text_secondary {text_secondary};\n"
        f"@define-color roshzen_border {border};\n",
    )

    atomic_write(
        roshzen_dir / "palette.sh",
        "# ROSHZEN OS Color System (Synced from Quickshell)\n"
        f'export ROSHZEN_BG_PRIMARY="{bg}"\n'
        f'export ROSHZEN_BG_SECONDARY="{bg_sec}"\n'
        f'export ROSHZEN_SURFACE="{surface}"\n'
        f'export ROSHZEN_ACCENT_PRIMARY="{primary}"\n'
        f'export ROSHZEN_ACCENT_SECONDARY="{secondary}"\n'
        f'export ROSHZEN_TEXT_PRIMARY="{text_primary}"\n'
        f'export ROSHZEN_TEXT_SECONDARY="{text_secondary}"\n'
        f'export ROSHZEN_BORDER="{border}"\n',
    )
    return True


def main() -> int:
    home = real_home()
    state_dir = Path(os.environ.get("XDG_STATE_HOME") or (home / ".local/state"))
    config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--colors", type=Path, default=state_dir / "quickshell/user/generated/colors.json")
    parser.add_argument("--roshzen-dir", type=Path, default=config_dir / "roshzen")
    parser.add_argument("--name", default="")
    args = parser.parse_args()

    theme_name = args.name
    if not theme_name:
        cfg = config_dir / "illogical-impulse/config.json"
        if cfg.is_file():
            try:
                theme_name = str(json.loads(cfg.read_text(encoding="utf-8")).get("appearance", {}).get("palette", {}).get("type", "dynamic"))
            except (OSError, ValueError):
                theme_name = "dynamic"

    if sync_palette(args.colors, args.roshzen_dir, theme_name or "dynamic"):
        gnome_sync = home / ".local/bin/roshzen-gnome-sync"
        if gnome_sync.is_file() and os.access(gnome_sync, os.X_OK):
            import subprocess
            subprocess.Popen([str(gnome_sync)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
