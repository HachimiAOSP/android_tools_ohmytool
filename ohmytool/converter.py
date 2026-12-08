# Copyright (C) 2026 The HachimiAOSP Project
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import difflib
import re
from pathlib import Path

from ohmytool.models import (
    HACHIMI_COMMON_PROFILES,
    DeviceProfile,
    Diagnostic,
    FileAction,
    Flavor,
    MigrationOptions,
    MigrationPlan,
)

EXCLUDED_VENDOR_DIRS = {
    "generic",
    "google",
    "google_car",
    "lineage",
    "qcom",
    "sample",
}

PRODUCT_MK_RE = re.compile(r"\$\(LOCAL_DIR\)/([A-Za-z0-9_.-]+\.mk)")
INHERIT_RE = re.compile(
    r"^(\s*\$\(call\s+inherit-product\s*,\s*)([^\s,)]+)(\s*\).*)$"
)
ASSIGN_RE = re.compile(r"^([A-Z0-9_]+)\s*([:?+]?=)\s*(.*)$")
PRODUCT_NAME_RE = re.compile(r"^(\s*PRODUCT_NAME\s*:=\s*)(\S+)(.*)$")
PRODUCT_DEVICE_RE = re.compile(r"^\s*PRODUCT_DEVICE\s*:=\s*(\S+)")
LUNCH_CHOICE_RE = re.compile(r"\b([a-z][a-z0-9]*)_([A-Za-z0-9_-]+)-(user|userdebug|eng)\b")


def find_aosp_root(start: Path | None = None) -> Path | None:
    search_starts = [(start or Path.cwd()).resolve(), Path(__file__).resolve().parent]
    for origin in search_starts:
        for candidate in (origin, *origin.parents):
            if (candidate / "build" / "envsetup.sh").is_file() and (
                candidate / "vendor" / "hachimi"
            ).is_dir():
                return candidate
    return None


def discover_device_trees(root: Path) -> list[DeviceProfile]:
    device_root = root / "device"
    if not device_root.is_dir():
        return []
    found: list[DeviceProfile] = []
    for brand_dir in sorted(device_root.iterdir()):
        if not brand_dir.is_dir() or brand_dir.name in EXCLUDED_VENDOR_DIRS:
            continue
        for dev_dir in sorted(brand_dir.iterdir()):
            if not dev_dir.is_dir():
                continue
            ap = dev_dir / "AndroidProducts.mk"
            if not ap.is_file():
                continue
            try:
                found.append(inspect_device_tree(dev_dir))
            except ValueError:
                continue
    return found


def inspect_device_tree(device_dir: Path) -> DeviceProfile:
    device_dir = device_dir.resolve()
    ap = device_dir / "AndroidProducts.mk"
    if not ap.is_file():
        raise ValueError(f"AndroidProducts.mk not found in {device_dir}")

    ap_text = ap.read_text(encoding="utf-8")
    mk_matches = PRODUCT_MK_RE.findall(ap_text)
    if not mk_matches:
        raise ValueError(f"No product makefile referenced in {ap}")

    product_mk = device_dir / mk_matches[0]
    if not product_mk.is_file():
        raise ValueError(f"Referenced product makefile missing: {product_mk}")

    mk_text = product_mk.read_text(encoding="utf-8")
    codename = device_dir.name
    brand = device_dir.parent.name

    for line in mk_text.splitlines():
        m = PRODUCT_DEVICE_RE.match(line)
        if m:
            codename = m.group(1)
            break

    stem = product_mk.stem
    if "_" in stem:
        prefix, _ = stem.split("_", 1)
    else:
        prefix = ""

    flavor: Flavor
    if prefix == "lineage":
        flavor = "lineage"
    elif prefix == "hachimi":
        flavor = "hachimi"
    elif prefix:
        flavor = "custom"
    else:
        flavor = "unknown"

    common_config = ""
    maintainer = ""
    is_tablet = False
    supports_telephony = True

    for line in mk_text.splitlines():
        im = INHERIT_RE.match(line)
        if im:
            target = im.group(2)
            if "/config/common" in target:
                common_config = Path(target).name
        am = ASSIGN_RE.match(line.strip())
        if am:
            var, _, val = am.groups()
            val = val.strip()
            if var.endswith("_MAINTAINER") and val:
                maintainer = val
            elif var.endswith("_DEVICE_TYPE") and val.lower() == "tablet":
                is_tablet = True
            elif var == "TARGET_IS_TABLET" and val.lower() == "true":
                is_tablet = True
            elif var.endswith("_SUPPORTS_TELEPHONY") and val.lower() == "false":
                supports_telephony = False
            elif var == "WITH_GMS_COMMS_SUITE" and val.lower() == "false":
                supports_telephony = False

    device_mk = device_dir / "device.mk"
    if device_mk.is_file():
        dmk_text = device_mk.read_text(encoding="utf-8")
        if re.search(r"PRODUCT_CHARACTERISTICS\s*:?=\s*.*\btablet\b", dmk_text):
            is_tablet = True
        if "tablet_core_hardware.xml" in dmk_text:
            is_tablet = True

    if "tablet" in common_config:
        is_tablet = True
    if "wifionly" in common_config:
        supports_telephony = False

    if not common_config or common_config == "common.mk":
        common_config = infer_common_profile(is_tablet, supports_telephony, mk_text)

    board_mk = device_dir / "BoardConfig.mk"
    return DeviceProfile(
        device_dir=device_dir,
        brand=brand,
        codename=codename,
        flavor=flavor,
        prefix=prefix,
        product_makefile=product_mk,
        android_products_mk=ap,
        common_config=common_config,
        maintainer=maintainer,
        is_tablet=is_tablet,
        supports_telephony=supports_telephony,
        has_lineage_deps=(device_dir / "lineage.dependencies").is_file(),
        board_config_mk=board_mk if board_mk.is_file() else None,
        device_mk=device_mk if device_mk.is_file() else None,
    )


def infer_common_profile(
    is_tablet: bool, supports_telephony: bool, product_mk_text: str
) -> str:
    if is_tablet:
        if not supports_telephony or "full_base_telephony.mk" not in product_mk_text:
            return "common_full_tablet_wifionly.mk"
        return "common_full_tablet.mk"
    return "common_full_phone.mk"


def _rewrite_android_products(
    content: str, old_mk_name: str, new_mk_name: str, old_prefix: str, new_prefix: str
) -> str:
    out = content.replace(f"$(LOCAL_DIR)/{old_mk_name}", f"$(LOCAL_DIR)/{new_mk_name}")
    if old_prefix and old_prefix != new_prefix:
        out = re.sub(
            rf"\b{re.escape(old_prefix)}_([A-Za-z0-9_-]+)-(user|userdebug|eng)\b",
            rf"{new_prefix}_\1-\2",
            out,
        )
    return out


def plan_to_lineage(
    profile: DeviceProfile, common_config: str | None = None
) -> MigrationPlan:
    if profile.flavor == "lineage":
        return MigrationPlan(
            stage="to-los",
            device_dir=profile.device_dir,
            detected_maintainer=profile.maintainer,
            resolved_common_config=profile.common_config,
            diagnostics=[
                Diagnostic(
                    "info",
                    f"{profile.device_dir.name} is already a standard LineageOS device tree.",
                )
            ],
        )

    target_profile = common_config or profile.common_config
    if target_profile not in HACHIMI_COMMON_PROFILES:
        target_profile = infer_common_profile(
            profile.is_tablet,
            profile.supports_telephony,
            profile.product_makefile.read_text(encoding="utf-8"),
        )

    old_mk = profile.product_makefile
    new_mk = profile.device_dir / f"lineage_{profile.codename}.mk"
    old_text = old_mk.read_text(encoding="utf-8")
    old_prefix_upper = profile.prefix.upper() if profile.prefix else ""

    new_lines: list[str] = []
    inherited_lineage = False
    for line in old_text.splitlines():
        stripped = line.strip()

        # Drop non-Lineage ROM-specific variables before normalizing to LOS
        am = ASSIGN_RE.match(stripped)
        if am and old_prefix_upper and old_prefix_upper not in ("LINEAGE", "PRODUCT", "TARGET"):
            var = am.group(1)
            if var.startswith(f"{old_prefix_upper}_"):
                continue

        # Update comment mentioning old ROM configuration
        if stripped.startswith("#") and re.search(
            r"inherit.*common\b", stripped, re.IGNORECASE
        ):
            new_lines.append("# Inherit some common Lineage stuff.")
            continue

        # Replace vendor/<old>/config/*.mk with vendor/lineage/config/<target_profile>
        im = INHERIT_RE.match(line)
        if im and re.match(r"vendor/[^/]+/config/common.*\.mk$", im.group(2)):
            new_lines.append(
                f"{im.group(1)}vendor/lineage/config/{target_profile}{im.group(3)}"
            )
            inherited_lineage = True
            continue

        pm = PRODUCT_NAME_RE.match(line)
        if pm:
            new_lines.append(f"{pm.group(1)}lineage_{profile.codename}{pm.group(3)}")
            continue

        new_lines.append(line)

    if not inherited_lineage:
        new_lines.append(
            f"$(call inherit-product, vendor/lineage/config/{target_profile})"
        )

    new_mk_text = "\n".join(new_lines) + "\n"
    ap_old = profile.android_products_mk.read_text(encoding="utf-8")
    ap_new = _rewrite_android_products(
        ap_old, old_mk.name, new_mk.name, profile.prefix, "lineage"
    )

    actions = [
        FileAction(
            kind="rename_write" if old_mk != new_mk else "write",
            src=old_mk,
            dst=new_mk,
            old_content=old_text,
            new_content=new_mk_text,
            summary=f"Normalize {old_mk.name} -> {new_mk.name} (vendor/lineage/config/{target_profile})",
        ),
        FileAction(
            kind="write",
            src=profile.android_products_mk,
            dst=profile.android_products_mk,
            old_content=ap_old,
            new_content=ap_new,
            summary=f"Point AndroidProducts.mk to {new_mk.name}",
        ),
    ]

    return MigrationPlan(
        stage="to-los",
        device_dir=profile.device_dir,
        actions=actions,
        detected_maintainer=profile.maintainer,
        resolved_common_config=target_profile,
    )


def plan_lineage_to_hachimi(
    profile: DeviceProfile, options: MigrationOptions, aosp_root: Path | None = None
) -> MigrationPlan:
    if profile.flavor != "lineage":
        raise ValueError(
            f"Expected a LineageOS device tree (lineage_*.mk), found {profile.product_makefile.name}. "
            "Run to-los first."
        )

    target_profile = options.common_config
    if target_profile not in HACHIMI_COMMON_PROFILES:
        raise ValueError(
            f"Unsupported Hachimi common config: {target_profile}. "
            f"Expected one of: {', '.join(HACHIMI_COMMON_PROFILES)}"
        )

    old_mk = profile.product_makefile
    new_mk = profile.device_dir / f"hachimi_{profile.codename}.mk"
    old_text = old_mk.read_text(encoding="utf-8")

    new_lines: list[str] = []
    inherited_hachimi = False
    has_maintainer = False
    has_with_gms = False
    has_with_pixel_ui = False

    for line in old_text.splitlines():
        stripped = line.strip()

        if stripped.startswith("#") and re.search(
            r"inherit.*common.*lineage", stripped, re.IGNORECASE
        ):
            new_lines.append("# Inherit common HachimiAOSP configuration.")
            continue

        im = INHERIT_RE.match(line)
        if im and im.group(2).startswith("vendor/lineage/config/common"):
            new_lines.append(
                f"{im.group(1)}vendor/hachimi/config/{target_profile}{im.group(3)}"
            )
            inherited_hachimi = True
            if options.maintainer:
                new_lines.append(f"HACHIMI_MAINTAINER := {options.maintainer}")
                has_maintainer = True
            if options.with_gms is not None:
                new_lines.append(
                    f"WITH_GMS := {'true' if options.with_gms else 'false'}"
                )
                has_with_gms = True
            if options.with_pixel_ui is not None:
                new_lines.append(
                    f"WITH_PIXEL_UI := {'true' if options.with_pixel_ui else 'false'}"
                )
                has_with_pixel_ui = True
            continue

        pm = PRODUCT_NAME_RE.match(line)
        if pm:
            new_lines.append(f"{pm.group(1)}hachimi_{profile.codename}{pm.group(3)}")
            continue

        am = ASSIGN_RE.match(stripped)
        if am:
            var = am.group(1)
            if var == "HACHIMI_MAINTAINER":
                if options.maintainer:
                    new_lines.append(f"HACHIMI_MAINTAINER := {options.maintainer}")
                    has_maintainer = True
                continue
            if var == "WITH_GMS" and options.with_gms is not None:
                new_lines.append(
                    f"WITH_GMS := {'true' if options.with_gms else 'false'}"
                )
                has_with_gms = True
                continue
            if var == "WITH_PIXEL_UI" and options.with_pixel_ui is not None:
                new_lines.append(
                    f"WITH_PIXEL_UI := {'true' if options.with_pixel_ui else 'false'}"
                )
                has_with_pixel_ui = True
                continue

        new_lines.append(line)

    if not inherited_hachimi:
        new_lines.append("")
        new_lines.append("# Inherit common HachimiAOSP configuration.")
        new_lines.append(
            f"$(call inherit-product, vendor/hachimi/config/{target_profile})"
        )
    if options.maintainer and not has_maintainer:
        new_lines.append(f"HACHIMI_MAINTAINER := {options.maintainer}")
    if options.with_gms is not None and not has_with_gms:
        new_lines.append(f"WITH_GMS := {'true' if options.with_gms else 'false'}")
    if options.with_pixel_ui is not None and not has_with_pixel_ui:
        new_lines.append(
            f"WITH_PIXEL_UI := {'true' if options.with_pixel_ui else 'false'}"
        )

    new_mk_text = "\n".join(new_lines) + "\n"
    ap_old = profile.android_products_mk.read_text(encoding="utf-8")
    ap_new = _rewrite_android_products(
        ap_old, old_mk.name, new_mk.name, "lineage", "hachimi"
    )

    actions: list[FileAction] = [
        FileAction(
            kind="rename_write" if old_mk != new_mk else "write",
            src=old_mk,
            dst=new_mk,
            old_content=old_text,
            new_content=new_mk_text,
            summary=f"Convert {old_mk.name} -> {new_mk.name} (vendor/hachimi/config/{target_profile})",
        ),
        FileAction(
            kind="write",
            src=profile.android_products_mk,
            dst=profile.android_products_mk,
            old_content=ap_old,
            new_content=ap_new,
            summary=f"Update AndroidProducts.mk for {new_mk.name}",
        ),
    ]

    if options.remove_lineage_deps and profile.has_lineage_deps:
        deps_path = profile.device_dir / "lineage.dependencies"
        actions.append(
            FileAction(
                kind="delete",
                src=deps_path,
                dst=deps_path,
                old_content=deps_path.read_text(encoding="utf-8"),
                summary="Remove lineage.dependencies",
            )
        )

    diagnostics = check_device_tree(profile.device_dir, aosp_root=aosp_root, post_target="hachimi")
    return MigrationPlan(
        stage="los-to-hachimi",
        device_dir=profile.device_dir,
        actions=actions,
        diagnostics=diagnostics,
        detected_maintainer=options.maintainer or profile.maintainer,
        resolved_common_config=target_profile,
    )


def apply_plan(plan: MigrationPlan) -> None:
    for action in plan.actions:
        if action.kind == "write":
            action.dst.write_text(action.new_content, encoding="utf-8")
        elif action.kind == "rename_write":
            action.dst.write_text(action.new_content, encoding="utf-8")
            if action.src != action.dst and action.src.exists():
                action.src.unlink()
        elif action.kind == "delete":
            if action.src.exists():
                action.src.unlink()


def extract_patch_items(action: FileAction) -> list[tuple[str, str]]:
    """Extract structured patch markers ('+', '-', '*') for a file action."""
    items: list[tuple[str, str]] = []
    if action.kind == "delete":
        items.append(("-", f"{action.src.name}"))
        return items
    if action.kind == "rename_write" and action.src != action.dst:
        items.append(("*", f"{action.src.name} -> {action.dst.name}"))

    old_lines = action.old_content.splitlines()
    new_lines = action.new_content.splitlines()
    sm = difflib.SequenceMatcher(None, old_lines, new_lines)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "insert":
            for line in new_lines[j1:j2]:
                if line.strip():
                    items.append(("+", line.strip()))
        elif tag == "delete":
            for line in old_lines[i1:i2]:
                if line.strip():
                    items.append(("-", line.strip()))
        elif tag == "replace":
            old_chunk = [l.strip() for l in old_lines[i1:i2] if l.strip()]
            new_chunk = [l.strip() for l in new_lines[j1:j2] if l.strip()]
            if len(old_chunk) == 1 and len(new_chunk) == 1:
                items.append(("*", f"{old_chunk[0]} -> {new_chunk[0]}"))
            else:
                for line in old_chunk:
                    items.append(("-", line))
                for line in new_chunk:
                    items.append(("+", line))
    return items


def format_plan_diff(plan: MigrationPlan) -> str:
    chunks: list[str] = []
    for action in plan.actions:
        if action.kind == "delete":
            chunks.append(f"--- a/{action.src.name}\n+++ /dev/null\n(delete file)")
            continue
        diff = difflib.unified_diff(
            action.old_content.splitlines(keepends=True),
            action.new_content.splitlines(keepends=True),
            fromfile=f"a/{action.src.name}",
            tofile=f"b/{action.dst.name}",
        )
        chunks.append("".join(diff).rstrip("\n"))
    return "\n\n".join(c for c in chunks if c)


def check_device_tree(
    device_dir: Path,
    aosp_root: Path | None = None,
    post_target: str | None = None,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    root = aosp_root or find_aosp_root(device_dir)
    profile = inspect_device_tree(device_dir)

    if post_target is None:
        if profile.flavor != "hachimi":
            diagnostics.append(
                Diagnostic(
                    "warn",
                    f"Product entry is {profile.product_makefile.name} (flavor={profile.flavor}), not hachimi_{profile.codename}.mk.",
                    profile.product_makefile,
                )
            )
        if not profile.maintainer:
            diagnostics.append(
                Diagnostic(
                    "info",
                    "HACHIMI_MAINTAINER is not set in product makefile.",
                    profile.product_makefile,
                )
            )

    if root is not None:
        vendor_dev = root / "vendor" / profile.brand / profile.codename
        if not vendor_dev.is_dir():
            diagnostics.append(
                Diagnostic(
                    "warn",
                    f"Vendor blobs directory missing: {vendor_dev.relative_to(root)}",
                    vendor_dev,
                )
            )
        if profile.board_config_mk and profile.board_config_mk.is_file():
            bc_text = profile.board_config_mk.read_text(encoding="utf-8")
            m = re.search(r"^\s*KERNEL_PATH\s*:=\s*(\S+)", bc_text, re.MULTILINE)
            if m:
                kpath = root / m.group(1)
                if not kpath.is_dir():
                    diagnostics.append(
                        Diagnostic(
                            "warn",
                            f"Prebuilt kernel directory missing: {m.group(1)}",
                            kpath,
                        )
                    )
            m_inc = re.findall(r"^\s*include\s+(vendor/\S+\.mk)", bc_text, re.MULTILINE)
            for inc in m_inc:
                inc_path = root / inc
                if not inc_path.is_file():
                    diagnostics.append(
                        Diagnostic(
                            "warn",
                            f"Included BoardConfig makefile missing: {inc}",
                            inc_path,
                        )
                    )

    if profile.has_lineage_deps:
        diagnostics.append(
            Diagnostic(
                "info",
                "lineage.dependencies is present (optional to remove for HachimiAOSP).",
                device_dir / "lineage.dependencies",
            )
        )

    return diagnostics
