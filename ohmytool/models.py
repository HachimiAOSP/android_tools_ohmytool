# Copyright (C) 2026 The HachimiAOSP Project
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Flavor = Literal["lineage", "hachimi", "custom", "unknown"]
Severity = Literal["info", "warn", "error"]

HACHIMI_COMMON_PROFILES: tuple[str, ...] = (
    "common_full_phone.mk",
    "common_mini_phone.mk",
    "common_full_tablet.mk",
    "common_full_tablet_wifionly.mk",
    "common_mini_tablet_wifionly.mk",
    "common_full_foldable_book_telephony.mk",
)


@dataclass
class DeviceProfile:
    device_dir: Path
    brand: str
    codename: str
    flavor: Flavor
    prefix: str
    product_makefile: Path
    android_products_mk: Path
    common_config: str
    maintainer: str = ""
    is_tablet: bool = False
    supports_telephony: bool = True
    has_lineage_deps: bool = False
    board_config_mk: Path | None = None
    device_mk: Path | None = None


@dataclass
class FileAction:
    kind: Literal["write", "rename_write", "delete"]
    src: Path
    dst: Path
    old_content: str = ""
    new_content: str = ""
    summary: str = ""


@dataclass
class Diagnostic:
    severity: Severity
    message: str
    path: Path | None = None


@dataclass
class MigrationOptions:
    common_config: str
    maintainer: str = ""
    with_gms: bool | None = None
    with_pixel_ui: bool | None = None
    remove_lineage_deps: bool = False


@dataclass
class MigrationPlan:
    stage: Literal["to-los", "los-to-hachimi"]
    device_dir: Path
    actions: list[FileAction] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    detected_maintainer: str = ""
    resolved_common_config: str = ""
