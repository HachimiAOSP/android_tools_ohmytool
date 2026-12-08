# Copyright (C) 2026 The HachimiAOSP Project
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable

from ohmytool.converter import (
    apply_plan,
    discover_device_trees,
    extract_patch_items,
    find_aosp_root,
    format_plan_diff,
    inspect_device_tree,
    plan_lineage_to_hachimi,
    plan_to_lineage,
)
from ohmytool.i18n import Lang, Translator, detect_lang
from ohmytool.models import (
    HACHIMI_COMMON_PROFILES,
    DeviceProfile,
    MigrationOptions,
    MigrationPlan,
)


class Style:
    def __init__(self, enabled: bool | None = None) -> None:
        if enabled is None:
            enabled = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self._wrap("1;97", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)

    def accent(self, text: str) -> str:
        return self._wrap("38;5;216", text)

    def green(self, text: str) -> str:
        return self._wrap("32", text)

    def yellow(self, text: str) -> str:
        return self._wrap("33", text)

    def red(self, text: str) -> str:
        return self._wrap("31", text)

    def cyan(self, text: str) -> str:
        return self._wrap("36", text)


def colorize_diff(diff_text: str, style: Style) -> str:
    if not style.enabled:
        return diff_text
    lines: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith(("+++", "---")):
            lines.append(style.bold(line))
        elif line.startswith("@@"):
            lines.append(style.cyan(line))
        elif line.startswith("+"):
            lines.append(style.green(line))
        elif line.startswith("-"):
            lines.append(style.red(line))
        else:
            lines.append(line)
    return "\n".join(lines)


def _prompt(
    question: str,
    default: str = "",
    input_fn: Callable[[str], str] = input,
) -> str:
    suffix = f" [{default}]" if default else ""
    raw = input_fn(f"{question}{suffix}: ").strip()
    return raw if raw else default


def _confirm(
    question: str,
    tr: Translator,
    default: bool = True,
    input_fn: Callable[[str], str] = input,
) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input_fn(f"{question} ({hint}): ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print(tr.t("enter_yn"))


def _prompt_tri_bool(
    label: str,
    default_desc: str,
    tr: Translator,
    input_fn: Callable[[str], str] = input,
) -> bool | None:
    while True:
        raw = input_fn(
            tr.t("tri_bool_prompt", label=label, default_desc=default_desc)
        ).strip().lower()
        if raw in ("", "i", "inherit", "default"):
            return None
        if raw in ("t", "true", "y", "yes", "1"):
            return True
        if raw in ("f", "false", "n", "no", "0"):
            return False
        print(tr.t("enter_tri_bool"))


def _select_device(
    root: Path | None,
    style: Style,
    tr: Translator,
    input_fn: Callable[[str], str] = input,
) -> DeviceProfile | None:
    devices = discover_device_trees(root) if root else []
    if devices:
        print(style.bold(tr.t("detected_devices")))
        for idx, dev in enumerate(devices, start=1):
            tag = (
                style.green("hachimi")
                if dev.flavor == "hachimi"
                else style.cyan("lineage")
                if dev.flavor == "lineage"
                else style.yellow(f"custom:{dev.prefix or 'unknown'}")
            )
            rel = (
                str(dev.device_dir.relative_to(root))
                if root and dev.device_dir.is_relative_to(root)
                else str(dev.device_dir)
            )
            print(f"  [{idx}] {rel:<34} ({tag}, {dev.product_makefile.name})")
        print()
        default_choice = "1" if len(devices) == 1 else ""
        choice = _prompt(
            tr.t("select_device"),
            default=default_choice,
            input_fn=input_fn,
        )
        if choice.lower() in ("q", "quit"):
            return None
        if choice.isdigit():
            i = int(choice)
            if 1 <= i <= len(devices):
                return devices[i - 1]
            print(style.red(tr.t("invalid_selection", choice=choice)))
            return None
        target = Path(choice).expanduser()
        if root and not target.is_absolute():
            target = root / target
        return inspect_device_tree(target)

    path_str = _prompt(tr.t("enter_device_path"), input_fn=input_fn)
    if not path_str or path_str.lower() in ("q", "quit"):
        return None
    target = Path(path_str).expanduser()
    if root and not target.is_absolute():
        target = root / target
    return inspect_device_tree(target)


def _select_common_profile(
    default_profile: str,
    style: Style,
    tr: Translator,
    input_fn: Callable[[str], str] = input,
) -> str:
    print(style.bold(tr.t("profile_heading")))
    default_idx = 1
    for idx, prof in enumerate(HACHIMI_COMMON_PROFILES, start=1):
        marker = ""
        if prof == default_profile:
            default_idx = idx
            marker = style.accent(tr.t("recommended"))
        print(f"  [{idx}] {prof}{marker}")
    while True:
        choice = _prompt(
            tr.t("choose_profile"),
            default=str(default_idx),
            input_fn=input_fn,
        )
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(HACHIMI_COMMON_PROFILES):
                return HACHIMI_COMMON_PROFILES[idx - 1]
        if choice in HACHIMI_COMMON_PROFILES:
            return choice
        print(style.red(tr.t("invalid_profile")))


def format_marker(marker: str, style: Style) -> str:
    token = f"[{marker}]"
    if marker == "+":
        return style.green(token)
    if marker == "-":
        return style.red(token)
    return style.yellow(token)


def print_patch_summary(plan: MigrationPlan, style: Style, tr: Translator) -> None:
    print(style.bold(tr.t("patching_header")))
    for act in plan.actions:
        file_marker = (
            "-"
            if act.kind == "delete"
            else "+"
            if not act.old_content
            else "*"
        )
        print(f"  {format_marker(file_marker, style)} {act.summary}")
        for marker, detail in extract_patch_items(act):
            print(f"      {format_marker(marker, style)} {detail}")


def _review_and_apply(
    plan: MigrationPlan,
    dry_run: bool,
    style: Style,
    tr: Translator,
    input_fn: Callable[[str], str] = input,
) -> bool:
    print()
    print(style.bold(tr.t("plan_header", stage=plan.stage)))
    print_patch_summary(plan, style, tr)
    diff_text = format_plan_diff(plan)
    if diff_text:
        print()
        print(colorize_diff(diff_text, style))
    if plan.diagnostics:
        print()
        print(style.bold(tr.t("checks_header")))
        for d in plan.diagnostics:
            color = (
                style.red
                if d.severity == "error"
                else style.yellow
                if d.severity == "warn"
                else style.dim
            )
            print(f"  [{color(d.severity.upper())}] {d.message}")
    print()
    if dry_run:
        print(style.yellow(tr.t("dry_run_notice")))
        return False
    if not _confirm(tr.t("apply_confirm"), tr, default=True, input_fn=input_fn):
        print(style.yellow(tr.t("skipped")))
        return False
    print(style.bold(tr.t("applying_header")))
    apply_plan(plan)
    for act in plan.actions:
        marker = "-" if act.kind == "delete" else "+" if not act.old_content else "*"
        target_name = act.src.name if act.kind == "delete" else act.dst.name
        print(f"  {format_marker(marker, style)} {target_name}")
    print(style.green(tr.t("applied_changes", count=len(plan.actions))))
    return True


def run_interactive_migration(
    device_dir: Path | None = None,
    *,
    aosp_root: Path | None = None,
    dry_run: bool = False,
    stage_only: str | None = None,
    lang: Lang | None = None,
    input_fn: Callable[[str], str] = input,
) -> int:
    style = Style()
    tr = Translator(lang or detect_lang())
    root = aosp_root or find_aosp_root(device_dir or Path.cwd())

    print(style.bold("OhMyTool") + " " + style.dim(tr.t("banner_sub")))
    print()

    try:
        profile = (
            inspect_device_tree(device_dir)
            if device_dir is not None
            else _select_device(root, style, tr, input_fn=input_fn)
        )
    except ValueError as exc:
        print(style.red(tr.t("error_prefix", msg=exc)), file=sys.stderr)
        return 1

    if profile is None:
        return 0

    print(
        tr.t(
            "target_line",
            target=style.bold(f"{profile.brand}/{profile.codename}"),
            entry=profile.product_makefile.name,
            flavor=profile.flavor,
        )
    )

    if profile.flavor == "hachimi" and stage_only != "to-los":
        print(style.green(tr.t("already_hachimi")))
        return 0

    carried_maintainer = profile.maintainer
    carried_profile = profile.common_config
    had_stage1 = False

    if profile.flavor != "lineage":
        had_stage1 = True
        print()
        print(
            style.accent(
                tr.t(
                    "step_to_los",
                    old_entry=profile.product_makefile.name,
                    new_entry=f"lineage_{profile.codename}.mk",
                )
            )
        )
        los_profile = _select_common_profile(
            carried_profile, style, tr, input_fn=input_fn
        )
        los_plan = plan_to_lineage(profile, common_config=los_profile)
        applied = _review_and_apply(
            los_plan, dry_run=dry_run, style=style, tr=tr, input_fn=input_fn
        )
        if stage_only == "to-los":
            return 0
        if not applied:
            if dry_run:
                print(style.dim(tr.t("dry_run_stop_stage1")))
            return 0
        carried_profile = los_plan.resolved_common_config
        profile = inspect_device_tree(profile.device_dir)

    if stage_only == "to-los":
        print(style.green(tr.t("already_lineage")))
        return 0

    print()
    step_key = "step_los_to_hachimi_2" if had_stage1 else "step_los_to_hachimi"
    print(style.accent(tr.t(step_key)))

    target_profile = _select_common_profile(
        carried_profile, style, tr, input_fn=input_fn
    )
    maintainer = _prompt(
        "HACHIMI_MAINTAINER",
        default=carried_maintainer,
        input_fn=input_fn,
    )
    with_gms = _prompt_tri_bool("WITH_GMS", "true", tr, input_fn=input_fn)
    with_pixel_ui = _prompt_tri_bool("WITH_PIXEL_UI", "false", tr, input_fn=input_fn)
    remove_deps = False
    if profile.has_lineage_deps:
        remove_deps = _confirm(
            tr.t("remove_lineage_deps"),
            tr,
            default=False,
            input_fn=input_fn,
        )

    options = MigrationOptions(
        common_config=target_profile,
        maintainer=maintainer,
        with_gms=with_gms,
        with_pixel_ui=with_pixel_ui,
        remove_lineage_deps=remove_deps,
    )
    hachimi_plan = plan_lineage_to_hachimi(profile, options, aosp_root=root)
    _review_and_apply(
        hachimi_plan, dry_run=dry_run, style=style, tr=tr, input_fn=input_fn
    )
    return 0
