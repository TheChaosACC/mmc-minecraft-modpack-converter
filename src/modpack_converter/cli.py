from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .converter import ModpackConverter, report_to_dict
from .pack_readers import read_pack
from .providers import CurseForgeClient, ModrinthClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modpack-converter",
        description=(
            "Convert mods from .mrpack or CurseForge .zip to a target loader and Minecraft version."
        ),
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to .mrpack or .zip pack")
    parser.add_argument(
        "--target-loader",
        required=True,
        choices=["fabric", "forge", "neoforge", "quilt"],
        help="Target mod loader",
    )
    parser.add_argument(
        "--target-mc-version",
        required=True,
        help="Target Minecraft version (example: 1.20.1)",
    )
    parser.add_argument("--output-dir", required=True, type=Path, help="Output directory")
    parser.add_argument(
        "--curseforge-api-key",
        default=os.getenv("CURSEFORGE_API_KEY", ""),
        help="CurseForge API key (or set CURSEFORGE_API_KEY)",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=None,
        help="Path for JSON report (defaults to <output-dir>/conversion-report.json)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Resolve only, do not download")
    parser.add_argument("--timeout", type=int, default=25, help="HTTP timeout in seconds")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if not args.input.exists():
        parser.error(f"Input file not found: {args.input}")

    pack = read_pack(args.input)

    modrinth = ModrinthClient(timeout=args.timeout)
    curseforge = (
        CurseForgeClient(api_key=args.curseforge_api_key, timeout=args.timeout)
        if args.curseforge_api_key
        else None
    )

    converter = ModpackConverter(
        modrinth=modrinth,
        curseforge=curseforge,
        target_loader=args.target_loader,
        target_minecraft_version=args.target_mc_version,
        output_dir=args.output_dir,
        dry_run=args.dry_run,
    )

    report = converter.convert(pack)
    report_path = args.report_path or (args.output_dir / "conversion-report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report_to_dict(report), indent=2), encoding="utf-8")

    print(f"Input: {args.input}")
    print(f"Format: {pack.metadata.format_name}")
    print(f"Target: {args.target_loader} / {args.target_mc_version}")
    print(f"Converted: {len(report.converted)}")
    print(f"Failed: {len(report.failed)}")
    print(f"Excluded: {len(report.excluded)}")
    print(f"Report: {report_path}")

    if report.failed:
        print("\nFailed mods:")
        for item in report.failed:
            print(f"- {item.source.display_name}: {item.reason}")

    if report.excluded:
        print("\nExcluded mods:")
        for item in report.excluded:
            print(f"- {item.source.display_name}: {item.reason}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
