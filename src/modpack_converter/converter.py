from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Iterable

import requests

from .models import ConversionIssue, ConversionReport, PackData, ResolvedMod, SourceMod
from .providers import ApiError, CurseForgeClient, ModrinthClient


class ModpackConverter:
    def __init__(
        self,
        modrinth: ModrinthClient,
        target_loader: str,
        target_minecraft_version: str,
        output_dir: Path,
        curseforge: CurseForgeClient | None = None,
        dry_run: bool = False,
    ) -> None:
        self.modrinth = modrinth
        self.curseforge = curseforge
        self.target_loader = target_loader
        self.target_minecraft_version = target_minecraft_version
        self.output_dir = output_dir
        self.mods_dir = output_dir / "mods"
        self.dry_run = dry_run

    def convert(self, pack: PackData) -> ConversionReport:
        report = ConversionReport(
            input_file=str(pack.input_path),
            target_loader=self.target_loader,
            target_minecraft_version=self.target_minecraft_version,
        )

        self.mods_dir.mkdir(parents=True, exist_ok=True)

        seen_project_ids: set[str] = set()
        for source_mod in pack.mods:
            if source_mod.optional:
                report.excluded.append(
                    ConversionIssue(source=source_mod, reason="optional_mod_excluded")
                )
                continue

            resolved = self._resolve_target_mod(source_mod)
            if isinstance(resolved, ConversionIssue):
                report.failed.append(resolved)
                continue

            if resolved.target_project_id in seen_project_ids:
                report.excluded.append(
                    ConversionIssue(source=source_mod, reason="duplicate_target_project")
                )
                continue

            seen_project_ids.add(resolved.target_project_id)

            if not self.dry_run:
                try:
                    self._download_file(resolved.download_url, self.mods_dir / resolved.filename)
                except Exception as exc:  # noqa: BLE001
                    report.failed.append(
                        ConversionIssue(source=source_mod, reason=f"download_failed:{exc}")
                    )
                    continue

            report.converted.append(resolved)

        return report

    def _resolve_target_mod(self, source_mod: SourceMod) -> ResolvedMod | ConversionIssue:
        source_version = self._resolve_source_modrinth_version(source_mod)
        if source_version is None:
            return ConversionIssue(source=source_mod, reason="source_version_unresolved")

        project_id = source_version.get("project_id")
        if not project_id:
            return ConversionIssue(source=source_mod, reason="missing_source_project_id")

        try:
            versions = self.modrinth.list_project_versions(
                project_id=project_id,
                loader=self.target_loader,
                minecraft_version=self.target_minecraft_version,
            )
        except ApiError as exc:
            return ConversionIssue(source=source_mod, reason=str(exc))

        if not versions:
            return ConversionIssue(source=source_mod, reason="no_target_version_match")

        selected = _pick_preferred_version(versions, source_version.get("version_number"))
        file_obj = _pick_primary_file(selected.get("files", []))
        if file_obj is None:
            return ConversionIssue(source=source_mod, reason="target_version_has_no_files")

        return ResolvedMod(
            source=source_mod,
            target_project_id=project_id,
            target_project_slug=selected.get("project_slug", ""),
            target_project_title=selected.get("name", selected.get("project_slug", project_id)),
            target_version_id=selected.get("id", ""),
            target_version_number=selected.get("version_number", ""),
            download_url=file_obj.get("url", ""),
            filename=file_obj.get("filename", ""),
        )

    def _resolve_source_modrinth_version(self, source_mod: SourceMod) -> dict | None:
        if source_mod.sha1:
            try:
                return self.modrinth.get_version_by_file_hash(source_mod.sha1, algorithm="sha1")
            except ApiError:
                pass

        if source_mod.sha512:
            try:
                return self.modrinth.get_version_by_file_hash(source_mod.sha512, algorithm="sha512")
            except ApiError:
                pass

        if source_mod.source_type == "curseforge_manifest":
            if self.curseforge is None or source_mod.curseforge_project_id is None:
                return None
            try:
                mod_data = self.curseforge.get_mod(source_mod.curseforge_project_id)
            except ApiError:
                return None

            search_text = str(mod_data.get("slug") or mod_data.get("name") or "").strip()
            if not search_text:
                return None

            try:
                hits = self.modrinth.search_projects(search_text)
            except ApiError:
                return None
            if not hits:
                return None

            candidate_project_id = hits[0].project_id
            try:
                versions = self.modrinth.list_project_versions(
                    project_id=candidate_project_id,
                    loader=self.target_loader,
                    minecraft_version=self.target_minecraft_version,
                )
            except ApiError:
                return None
            if not versions:
                return None
            return versions[0]

        return None

    def _download_file(self, url: str, output_path: Path) -> None:
        response = requests.get(url, stream=True, timeout=60)
        response.raise_for_status()
        with output_path.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 128):
                if chunk:
                    handle.write(chunk)


def _pick_primary_file(files: Iterable[dict]) -> dict | None:
    for file_obj in files:
        if file_obj.get("primary") is True:
            return file_obj
    for file_obj in files:
        if file_obj.get("url"):
            return file_obj
    return None


def _pick_preferred_version(versions: list[dict], preferred_version_number: str | None) -> dict:
    if preferred_version_number:
        for version in versions:
            if version.get("version_number") == preferred_version_number:
                return version

    # Modrinth returns newest first by default for this endpoint.
    return versions[0]


def report_to_dict(report: ConversionReport) -> dict:
    return asdict(report)
