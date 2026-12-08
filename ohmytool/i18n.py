# Copyright (C) 2026 The HachimiAOSP Project
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import os
from typing import Literal

Lang = Literal["zh", "en"]

MESSAGES: dict[str, dict[Lang, str]] = {
    "banner_sub": {
        "zh": "设备树迁移工具",
        "en": "Device Tree Migration",
    },
    "cli_desc": {
        "zh": "OhMyTool - 设备树迁移工具",
        "en": "OhMyTool - Device tree migration toolkit",
    },
    "detected_devices": {
        "zh": "检测到以下设备树：",
        "en": "Detected device trees:",
    },
    "select_device": {
        "zh": "输入编号或设备树路径 (q 退出)",
        "en": "Select device number or enter path (q to quit)",
    },
    "enter_device_path": {
        "zh": "请输入设备树目录路径 (q 退出)",
        "en": "Device tree directory path (q to quit)",
    },
    "invalid_selection": {
        "zh": "无效选择：{choice}",
        "en": "Invalid selection: {choice}",
    },
    "enter_yn": {
        "zh": "请输入 y 或 n。",
        "en": "Please enter y or n.",
    },
    "enter_tri_bool": {
        "zh": "请输入 inherit、true 或 false。",
        "en": "Please enter inherit, true, or false.",
    },
    "tri_bool_prompt": {
        "zh": "{label} (inherit / true / false) [默认继承 ({default_desc})]: ",
        "en": "{label} (inherit / true / false) [inherit ({default_desc})]: ",
    },
    "profile_heading": {
        "zh": "选择 Hachimi 通用配置模板：",
        "en": "Hachimi common product profile:",
    },
    "recommended": {
        "zh": " (推荐)",
        "en": " (recommended)",
    },
    "choose_profile": {
        "zh": "选择模板编号",
        "en": "Choose profile number",
    },
    "invalid_profile": {
        "zh": "无效的模板选项。",
        "en": "Invalid profile choice.",
    },
    "plan_header": {
        "zh": "=== 变更计划 ({stage}) ===",
        "en": "=== Plan ({stage}) ===",
    },
    "checks_header": {
        "zh": "检查项：",
        "en": "Checks:",
    },
    "dry_run_notice": {
        "zh": "已启用预览模式 (--dry-run)，未写入任何文件。",
        "en": "Dry-run enabled; no files modified.",
    },
    "apply_confirm": {
        "zh": "确认应用以上修改？",
        "en": "Apply these changes?",
    },
    "skipped": {
        "zh": "已跳过。",
        "en": "Skipped.",
    },
    "applied_changes": {
        "zh": "已应用 {count} 处文件修改。",
        "en": "Applied {count} file change(s).",
    },
    "patching_header": {
        "zh": "修补内容：",
        "en": "Patch details:",
    },
    "applying_header": {
        "zh": "正在修补设备树：",
        "en": "Patching device tree:",
    },
    "error_prefix": {
        "zh": "错误：{msg}",
        "en": "Error: {msg}",
    },
    "target_line": {
        "zh": "目标：{target} ({entry}, 类型={flavor})",
        "en": "Target: {target} ({entry}, flavor={flavor})",
    },
    "already_hachimi": {
        "zh": "该设备树已是 HachimiAOSP 格式。",
        "en": "Device tree is already in HachimiAOSP format.",
    },
    "already_lineage": {
        "zh": "该设备树已是标准 LineageOS 格式。",
        "en": "Device tree is already in standard LineageOS format.",
    },
    "step_to_los": {
        "zh": "步骤 1/2：先将 {old_entry} 规整为标准 LineageOS 格式 ({new_entry})",
        "en": "Step 1/2: Normalize {old_entry} -> {new_entry} (LineageOS)",
    },
    "dry_run_stop_stage1": {
        "zh": "预览模式下在阶段 1 后停止（去掉 --dry-run 可连续执行阶段 1 -> 阶段 2）。",
        "en": "Stop after Stage 1 preview in dry-run mode (re-run without --dry-run to execute Stage 1 -> Stage 2).",
    },
    "step_los_to_hachimi_2": {
        "zh": "步骤 2/2：从 LineageOS 迁移至 HachimiAOSP",
        "en": "Step 2/2: Migrate LineageOS -> HachimiAOSP",
    },
    "step_los_to_hachimi": {
        "zh": "从 LineageOS 迁移至 HachimiAOSP",
        "en": "Migrate LineageOS -> HachimiAOSP",
    },
    "remove_lineage_deps": {
        "zh": "是否移除 lineage.dependencies？",
        "en": "Remove lineage.dependencies?",
    },
    "no_root": {
        "zh": "无法定位 HachimiAOSP 源码根目录。",
        "en": "Could not locate HachimiAOSP source root.",
    },
    "no_devices": {
        "zh": "device/ 目录下未检测到设备树。",
        "en": "No device trees found under device/.",
    },
    "all_checks_passed": {
        "zh": "所有检查通过。",
        "en": "All checks passed.",
    },
    "device_required_yes": {
        "zh": "非交互或预览模式必须指定设备树目录。",
        "en": "device directory is required with --yes/--dry-run.",
    },
    "normalized_los": {
        "zh": "已将 {target} 规整为标准 LineageOS 格式。",
        "en": "Normalized {target} to LineageOS format.",
    },
    "migrated_hachimi": {
        "zh": "已将 {target} 迁移至 {entry}。",
        "en": "Migrated {target} -> {entry}",
    },
    "stage1_header": {
        "zh": "=== 阶段 1：规整为 LineageOS ===",
        "en": "=== Stage 1: Normalize -> LineageOS ===",
    },
    "stage2_header": {
        "zh": "=== 阶段 2：LineageOS -> HachimiAOSP ===",
        "en": "=== Stage 2: LineageOS -> HachimiAOSP ===",
    },
    "unset": {
        "zh": "(未设置)",
        "en": "(unset)",
    },
}


def detect_lang(explicit: str | None = None, env: dict[str, str] | None = None) -> Lang:
    source = env if env is not None else os.environ
    raw = explicit if explicit and explicit != "auto" else ""
    if not raw:
        for key in ("OMT_LANG", "LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
            val = source.get(key, "").strip()
            if val:
                raw = val
                break
    low = raw.lower()
    if low.startswith("zh"):
        return "zh"
    return "en"


class Translator:
    def __init__(self, lang: Lang) -> None:
        self.lang: Lang = lang

    def t(self, key: str, **kwargs: object) -> str:
        entry = MESSAGES.get(key)
        if not entry:
            return key
        template = entry.get(self.lang) or entry["en"]
        return template.format(**kwargs) if kwargs else template
