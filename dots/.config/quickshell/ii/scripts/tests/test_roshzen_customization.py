#!/usr/bin/env python3
"""Contract and functional unit tests for ROSHZEN OS customizations in ii-p3drovfx."""

from __future__ import annotations

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
THEMES_DIR = ROOT / "defaults/themes"
SYNC_SCRIPT = ROOT / "scripts/colors/sync_roshzen_palette.py"
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

ROSHZEN_THEMES = (
    "roshzen_violet",
    "roshzen_cyan",
    "roshzen_emerald",
    "roshzen_crimson",
    "roshzen_mocha",
)


def _load_sync_module():
    spec = importlib.util.spec_from_file_location("sync_roshzen_palette", SYNC_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RoshzenThemeTests(unittest.TestCase):
    def test_theme_json_schemas_match_mocha_exactly(self):
        mocha = json.loads((THEMES_DIR / "mocha.json").read_text(encoding="utf-8"))
        expected_keys = set(mocha.keys())
        self.assertEqual(len(expected_keys), 53)

        for name in ROSHZEN_THEMES:
            path = THEMES_DIR / f"{name}.json"
            self.assertTrue(path.is_file(), f"Missing theme JSON: {path}")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(data.keys()), expected_keys, f"Key mismatch in {name}.json")
            for key, value in data.items():
                self.assertRegex(str(value), HEX_COLOR_RE, f"Invalid hex color for {name}.{key}: {value}")

    def test_roshzen_themes_registered_in_color_grids_and_config(self):
        grid_files = (
            ROOT / "modules/common/widgets/ColorPreviewGrid.qml",
            ROOT / "modules/welcome/WelcomeColorPreviewGrid.qml",
            ROOT / "modules/ii/background/desktopMenu/DesktopMenuColorsPage.qml",
        )
        for path in grid_files:
            content = path.read_text(encoding="utf-8")
            for name in ROSHZEN_THEMES:
                self.assertIn(f'"{name}"', content, f"{name} missing from {path.name}")

        config_qml = (ROOT / "modules/common/Config.qml").read_text(encoding="utf-8")
        self.assertIn('property string type: "roshzen_violet"', config_qml)

        preview_btn = (ROOT / "modules/common/widgets/ColorPreviewButton.qml").read_text(encoding="utf-8")
        self.assertIn("sync_roshzen_palette.py", preview_btn)

        applycolor = (ROOT / "scripts/colors/applycolor.sh").read_text(encoding="utf-8")
        self.assertIn("sync_roshzen_palette.py", applycolor)

    def test_sync_roshzen_palette_writes_valid_outputs(self):
        mod = _load_sync_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            colors_file = tmp_path / "colors.json"
            colors_file.write_text(
                (THEMES_DIR / "roshzen_cyan.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            roshzen_dir = tmp_path / "roshzen"
            roshzen_dir.mkdir()

            self.assertTrue(mod.sync_palette(colors_file, roshzen_dir, "roshzen_cyan"))

            active = json.loads((roshzen_dir / "active-theme.json").read_text(encoding="utf-8"))
            self.assertEqual(active["name"], "cyan")
            self.assertEqual(active["palette_name"], "ROSHZEN Cyber Cyan")
            self.assertEqual(active["primary"], "#0891B2")

            palette = json.loads((roshzen_dir / "palette.json").read_text(encoding="utf-8"))
            self.assertEqual(palette["bg_primary"], "#060A0F")
            self.assertEqual(palette["accent_primary"], "#0891B2")

            css_text = (roshzen_dir / "palette.css").read_text(encoding="utf-8")
            self.assertIn("@define-color roshzen_accent_primary #0891B2;", css_text)

            sh_text = (roshzen_dir / "palette.sh").read_text(encoding="utf-8")
            self.assertIn('export ROSHZEN_ACCENT_PRIMARY="#0891B2"', sh_text)

    def test_sync_roshzen_palette_returns_false_when_missing_dirs(self):
        mod = _load_sync_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            self.assertFalse(mod.sync_palette(tmp_path / "missing.json", tmp_path, "roshzen_violet"))
            colors_file = tmp_path / "colors.json"
            colors_file.write_text("{}", encoding="utf-8")
            self.assertFalse(mod.sync_palette(colors_file, tmp_path / "no-such-dir", "roshzen_violet"))

    def test_real_home_strips_agy_profile_prefix(self):
        mod = _load_sync_module()
        with mock.patch("os.path.expanduser", return_value="/home/user/.config/agy-accounts/profiles/rosh"):
            self.assertEqual(mod.real_home(), Path("/home/user"))


class RoshzenBarAndGpuContractTests(unittest.TestCase):
    def test_gpu_monitoring_and_resource_widgets_wired(self):
        config_qml = (ROOT / "modules/common/Config.qml").read_text(encoding="utf-8")
        self.assertIn("property bool alwaysShowGpu: false", config_qml)
        self.assertIn("property int gpuWarningThreshold: 90", config_qml)

        resource_usage = (ROOT / "services/ResourceUsage.qml").read_text(encoding="utf-8")
        self.assertIn("gpuUsageHistory", resource_usage)
        self.assertIn("updateGpuUsageHistory", resource_usage)
        self.assertIn('case "gpu":', resource_usage)
        self.assertIn("requestGpuMonitoring", resource_usage)

        sys_cfg = (ROOT / "modules/settings/configs/widgets/SystemMonitorConfig.qml").read_text(encoding="utf-8")
        self.assertIn("alwaysShowGpu", sys_cfg)

        for rel in (
            "modules/ii/bar/widgets/resources/ExpressiveResources.qml",
            "modules/ii/bar/widgets/resources/Resources.qml",
            "modules/ii/bar/widgets/resources/SculptResources.qml",
            "modules/ii/verticalBar/Resources.qml",
        ):
            content = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("alwaysShowGpu", content, f"alwaysShowGpu missing in {rel}")

    def test_roshzen_oled_bar_theme_registered(self):
        registry = (ROOT / "modules/ii/bar/registry/BarWidgetRegistry.qml").read_text(encoding="utf-8")
        bar_cfg = (ROOT / "modules/settings/configs/widgets/BarAppearanceConfig.qml").read_text(encoding="utf-8")
        bar_sec = (ROOT / "modules/settings/configs/sections/BarAppearanceSection.qml").read_text(encoding="utf-8")
        for text, name in (
            (registry, "BarWidgetRegistry.qml"),
            (bar_cfg, "BarAppearanceConfig.qml"),
            (bar_sec, "BarAppearanceSection.qml"),
        ):
            self.assertIn('"roshzen"', text, f'"roshzen" bar theme missing in {name}')
            self.assertIn("ROSHZEN OLED", text, f'"ROSHZEN OLED" label missing in {name}')


class RoshzenBrandingAndLinkContractTests(unittest.TestCase):
    def test_branding_and_fork_presets(self):
        contributors = json.loads((ROOT / "CONTRIBUTORS.json").read_text(encoding="utf-8"))
        logins = {entry.get("login") for entry in contributors.get("contributors", [])}
        self.assertIn("roshzxn", logins)

        welcome = (ROOT / "modules/welcome/WelcomeHelloPage.qml").read_text(encoding="utf-8")
        self.assertIn("ROSHZEN OS", welcome)

        updates = (ROOT / "services/ShellUpdates.qml").read_text(encoding="utf-8")
        self.assertIn('case "roshzen":', updates)
        self.assertIn('property string activeFork: "roshzen"', updates)

        about = (ROOT / "modules/settings/configs/AboutConfig.qml").read_text(encoding="utf-8")
        self.assertIn("ROSHZEN OS", about)

        welcome_links = (ROOT / "modules/welcome/WelcomeProjectLinks.qml").read_text(encoding="utf-8")
        self.assertIn("https://github.com/roshzxn/roshzen-desktop", welcome_links)

        promo_card = (ROOT / "modules/settings/configs/devices/IiToolsPromoCard.qml").read_text(encoding="utf-8")
        self.assertIn("https://github.com/roshzxn/roshzen-tools", promo_card)
        self.assertIn('"ROSHZEN Tools"', promo_card)

        hypr_vars = (ROOT.parents[1] / "hypr/hyprland/variables.lua").read_text(encoding="utf-8")
        self.assertIn("'ptyxis --new-window'", hypr_vars)

        hypr_conf = (ROOT.parents[1] / "hypr/hyprland.conf").read_text(encoding="utf-8")
        self.assertIn("'ptyxis --new-window'", hypr_conf)
        self.assertIn("quickshell:searchToggleRelease", hypr_conf)

        rust_helpers = (ROOT / "scripts/rust-helpers.sh").read_text(encoding="utf-8")
        self.assertIn("roshzxn/roshzen-desktop", rust_helpers)

        # Qt 6.10 QML parser rejects JS reserved words (`short`/`long`) as identifiers
        mpris = (ROOT / "services/MprisController.qml").read_text(encoding="utf-8")
        timer = (ROOT / "services/TimerService.qml").read_text(encoding="utf-8")
        dialog = (ROOT / "modules/ii/background/shortcuts/DesktopShortcutContextDialog.qml").read_text(encoding="utf-8")
        self.assertNotIn("const short =", mpris)
        self.assertNotIn("const long =", timer)
        self.assertNotIn("(label, value, sub, long)", dialog)

    def test_ii_link_roshzen_theme_contract(self):
        link_qml = (ROOT / "services/IiLinkService.qml").read_text(encoding="utf-8")
        self.assertIn('"roshzenTheme"', link_qml)
        self.assertIn("_applyRoshzenTheme", link_qml)
        self.assertIn('"roshzen"', link_qml)

        protocol = (ROOT / "scripts/iiLink/PROTOCOL.md").read_text(encoding="utf-8")
        self.assertIn('"t":"roshzen"', protocol)
        self.assertIn("`roshzenTheme`", protocol)

        main_rs = (ROOT / "scripts/iiLink/ii_link_src/src/main.rs").read_text(encoding="utf-8")
        self.assertIn('"edition": "roshzen"', main_rs)
        self.assertIn("--version", main_rs)

    def test_ubuntu_hypr053_and_optional_qml_runtime_compat(self):
        patch_0013 = ROOT / "scripts/quickshell-build/patches/0013-hypr-compat-hl-dsp-translation.patch"
        self.assertTrue(patch_0013.is_file(), f"Missing patch: {patch_0013}")

        config_qml = (ROOT / "modules/common/Config.qml").read_text(encoding="utf-8")
        self.assertNotIn("property bool verbose: true\n                property bool vertical: true", config_qml)

        updates = (ROOT / "services/ShellUpdates.qml").read_text(encoding="utf-8")
        self.assertIn('root.activeFork = (parts[2] ?? "").trim() || "roshzen";', updates)

        code_block = (ROOT / "services/ai/blocks/AiMessageCodeBlock.qml").read_text(encoding="utf-8")
        self.assertNotRegex(code_block, re.compile(r"^import org\.kde\.syntaxhighlighting$", re.M))

        self.assertIn("property int translator: 0", (ROOT / "modules/common/Config.qml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
