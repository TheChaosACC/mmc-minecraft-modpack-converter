from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SourceMod:
    source_type: str
    display_name: str
    source_reference: str
    sha1: str | None = None
    sha512: str | None = None
    project_id: str | None = None
    version_id: str | None = None
    curseforge_project_id: int | None = None
    curseforge_file_id: int | None = None
    optional: bool = False


@dataclass
class PackMetadata:
    format_name: str
    minecraft_version: str | None
    loader: str | None


@dataclass
class PackData:
    input_path: Path
    metadata: PackMetadata
    mods: list[SourceMod]


@dataclass
class ResolvedMod:
    source: SourceMod
    target_project_id: str
    target_project_slug: str
    target_project_title: str
    target_version_id: str
    target_version_number: str
    download_url: str
    filename: str


@dataclass
class ConversionIssue:
    source: SourceMod
    reason: str


@dataclass
class ConversionReport:
    input_file: str
    target_loader: str
    target_minecraft_version: str
    converted: list[ResolvedMod] = field(default_factory=list)
    failed: list[ConversionIssue] = field(default_factory=list)
    excluded: list[ConversionIssue] = field(default_factory=list)
