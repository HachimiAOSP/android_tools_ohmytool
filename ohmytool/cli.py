# Copyright (C) 2026 The HachimiAOSP Project
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ohmytool import __version__
from ohmytool.converter import (
    apply_plan,
    check_device_tree,
    discover_device_trees,
    find_aosp_root,
    format_plan_diff,
    inspect_device_tree,
    plan_lineage_to_hachimi,
    plan_to_lineage,
)
from ohmytool.i18n import Lang, Translator, detect_lang
from ohmytool.interactive import (
    Style,
    colorize_diff,
    print_patch_summary,
    run_interactive_migration,
)
from ohmytool.models import HACHIMI_COMMON_PROFILES, MigrationOptions


def _parse_optional_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    low = value.strip().lower()
    if low in ("true", "1", "yes"):
        return True
    if low in ("false", "0", "no"):
        return False
    if low in ("inherit", "default"):
        return None
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {value}")


def _resolve_device_dir(raw: str | None, root: Path | None) -> Path | None:
    if raw is None:
        return None
    p = Path(raw).expanduser()
    if not p.is_absolute() and not p.exists() and root is not None:
        candidate = root / p
        if candidate.exists():
            return candidate
        for dev in discover_device_trees(root):
            if dev.codename == raw or f"{dev.brand}/{dev.codename}" == raw:
                return dev.device_dir
    return p


def _cmd_list(root: Path | None, tr: Translator) -> int:
    if root is None:
        print(tr.t("error_prefix", msg=tr.t("no_root")), file=sys.stderr)
        return 1
    devices = discover_device_trees(root)
    if not devices:
        print(tr.t("no_devices"))
        return 0
    for dev in devices:
        rel = dev.device_dir.relative_to(root)
        print(
            f"{str(rel):<34} flavor={dev.flavor:<8} "
            f"entry={dev.product_makefile.name:<22} profile={dev.common_config}"
        )
    return 0


def _cmd_check(device_dir: Path, root: Path | None, tr: Translator) -> int:
    style = Style()
    try:
        profile = inspect_device_tree(device_dir)
        diags = check_device_tree(device_dir, aosp_root=root)
    except ValueError as exc:
        print(style.red(tr.t("error_prefix", msg=exc)), file=sys.stderr)
        return 1

    print(
        f"{profile.brand}/{profile.codename}: "
        f"flavor={profile.flavor}, entry={profile.product_makefile.name}, "
        f"profile={profile.common_config}, maintainer={profile.maintainer or tr.t('unset')}"
    )
    if not diags:
        print(style.green(tr.t("all_checks_passed")))
        return 0
    for d in diags:
        print(f"  [{d.severity.upper()}] {d.message}")
    return 1 if any(d.severity == "error" for d in diags) else 0


def _cmd_to_los(args: argparse.Namespace, root: Path | None, lang: Lang, tr: Translator) -> int:
    device_dir = _resolve_device_dir(args.device, root)
    if not args.yes and not args.dry_run:
        return run_interactive_migration(
            device_dir,
            aosp_root=root,
            dry_run=args.dry_run,
            stage_only="to-los",
            lang=lang,
        )
    if device_dir is None:
        print(tr.t("error_prefix", msg=tr.t("device_required_yes")), file=sys.stderr)
        return 1
    style = Style()
    profile = inspect_device_tree(device_dir)
    plan = plan_to_lineage(profile, common_config=args.profile)
    if plan.actions:
        print_patch_summary(plan, style, tr)
    diff = format_plan_diff(plan)
    if diff:
        print()
        print(colorize_diff(diff, style))
    if args.dry_run or not plan.actions:
        return 0
    apply_plan(plan)
    print(
        style.green(
            tr.t("normalized_los", target=f"{profile.brand}/{profile.codename}")
        )
    )
    return 0


def _cmd_migrate(args: argparse.Namespace, root: Path | None, lang: Lang, tr: Translator) -> int:
    device_dir = _resolve_device_dir(args.device, root)
    if not args.yes:
        return run_interactive_migration(
            device_dir, aosp_root=root, dry_run=args.dry_run, lang=lang
        )
    if device_dir is None:
        print(tr.t("error_prefix", msg=tr.t("device_required_yes")), file=sys.stderr)
        return 1

    style = Style()
    profile = inspect_device_tree(device_dir)
    carried_maintainer = (
        args.maintainer if args.maintainer is not None else profile.maintainer
    )
    target_profile = args.profile or profile.common_config

    if profile.flavor != "lineage":
        if profile.flavor == "hachimi":
            print(style.green(tr.t("already_hachimi")))
            return 0
        los_plan = plan_to_lineage(profile, common_config=target_profile)
        diff1 = format_plan_diff(los_plan)
        if los_plan.actions:
            print(style.bold(tr.t("stage1_header")))
            print_patch_summary(los_plan, style, tr)
        if diff1:
            print()
            print(colorize_diff(diff1, style))
        if args.dry_run:
            return 0
        apply_plan(los_plan)
        profile = inspect_device_tree(device_dir)

    options = MigrationOptions(
        common_config=target_profile,
        maintainer=carried_maintainer,
        with_gms=args.with_gms,
        with_pixel_ui=args.with_pixel_ui,
        remove_lineage_deps=args.remove_lineage_deps,
    )
    hachimi_plan = plan_lineage_to_hachimi(profile, options, aosp_root=root)
    diff2 = format_plan_diff(hachimi_plan)
    if hachimi_plan.actions:
        print(style.bold(tr.t("stage2_header")))
        print_patch_summary(hachimi_plan, style, tr)
    if diff2:
        print()
        print(colorize_diff(diff2, style))
    for d in hachimi_plan.diagnostics:
        print(f"  [{d.severity.upper()}] {d.message}")
    if args.dry_run:
        return 0
    apply_plan(hachimi_plan)
    print(
        style.green(
            tr.t(
                "migrated_hachimi",
                target=f"{profile.brand}/{profile.codename}",
                entry=f"hachimi_{profile.codename}.mk",
            )
        )
    )
    return 0


def build_parser(tr: Translator) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omt",
        description=tr.t("cli_desc"),
    )
    parser.add_argument("--version", action="version", version=f"OhMyTool {__version__}")
    parser.add_argument(
        "--lang",
        choices=("auto", "zh", "en"),
        default="auto",
        help="UI language (default: auto from system locale)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Path to HachimiAOSP source root (auto-detected by default)",
    )

    sub = parser.add_subparsers(dest="command")

    p_mig = sub.add_parser(
        "migrate",
        aliases=["los2hachimi", "dt"],
        help="Migrate a LineageOS (or custom) device tree to HachimiAOSP",
    )
    p_mig.add_argument("device", nargs="?", help="Device tree path or codename")
    p_mig.add_argument(
        "--profile",
        choices=HACHIMI_COMMON_PROFILES,
        help="Hachimi common product profile",
    )
    p_mig.add_argument("--maintainer", help="Value for HACHIMI_MAINTAINER")
    p_mig.add_argument(
        "--with-gms",
        type=_parse_optional_bool,
        default=None,
        help="Explicitly set WITH_GMS (true/false/inherit)",
    )
    p_mig.add_argument(
        "--with-pixel-ui",
        type=_parse_optional_bool,
        default=None,
        help="Explicitly set WITH_PIXEL_UI (true/false/inherit)",
    )
    p_mig.add_argument(
        "--remove-lineage-deps",
        action="store_true",
        help="Delete lineage.dependencies if present",
    )
    p_mig.add_argument("--dry-run", action="store_true", help="Preview changes without writing")
    p_mig.add_argument("-y", "--yes", action="store_true", help="Non-interactive mode")

    p_los = sub.add_parser(
        "to-los",
        help="Normalize a non-Lineage product entry to standard LineageOS format",
    )
    p_los.add_argument("device", nargs="?", help="Device tree path or codename")
    p_los.add_argument(
        "--profile",
        choices=HACHIMI_COMMON_PROFILES,
        help="Lineage common product profile",
    )
    p_los.add_argument("--dry-run", action="store_true", help="Preview changes without writing")
    p_los.add_argument("-y", "--yes", action="store_true", help="Non-interactive mode")

    p_chk = sub.add_parser("check", help="Check device tree compatibility with HachimiAOSP")
    p_chk.add_argument("device", help="Device tree path or codename")

    sub.add_parser("list", help="List detected device trees in the source tree")

    return parser


def main(argv: list[str] | None = None) -> int:
    initial_lang = detect_lang()
    parser = build_parser(Translator(initial_lang))
    args = parser.parse_args(argv)
    lang = detect_lang(args.lang)
    tr = Translator(lang)
    root = args.root.resolve() if args.root else find_aosp_root()

    if args.command is None:
        return run_interactive_migration(aosp_root=root, lang=lang)
    if args.command == "list":
        return _cmd_list(root, tr)
    if args.command == "check":
        dev_dir = _resolve_device_dir(args.device, root)
        if dev_dir is None:
            print(tr.t("error_prefix", msg=tr.t("device_required_yes")), file=sys.stderr)
            return 1
        return _cmd_check(dev_dir, root, tr)
    if args.command == "to-los":
        return _cmd_to_los(args, root, lang, tr)
    if args.command in ("migrate", "los2hachimi", "dt"):
        return _cmd_migrate(args, root, lang, tr)

    parser.print_help()
    return 2
