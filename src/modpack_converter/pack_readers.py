from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from .models import PackData, PackMetadata, SourceMod


def read_pack(input_path: Path) -> PackData:
    suffix = input_path.suffix.lower()
    if suffix == ".mrpack":
        return _read_mrpack(input_path)
    if suffix == ".zip":
        return _read_curseforge_zip(input_path)
    raise ValueError(f"Unsupported pack format: {input_path.name}")


def _read_mrpack(input_path: Path) -> PackData:
    with ZipFile(input_path, "r") as archive:
        index_raw = archive.read("modrinth.index.json").decode("utf-8")
        index = json.loads(index_raw)

    deps = index.get("dependencies", {})
    minecraft_version = deps.get("minecraft")
    loader = _extract_loader_from_modrinth_dependencies(deps)

    mods: list[SourceMod] = []
    for file_entry in index.get("files", []):
        path = file_entry.get("path", "")
        if not path.startswith("mods/"):
            continue

        hashes = file_entry.get("hashes", {})
        mods.append(
            SourceMod(
                source_type="mrpack",
                display_name=Path(path).name,
                source_reference=path,
                sha1=hashes.get("sha1"),
                sha512=hashes.get("sha512"),
            )
        )

    return PackData(
        input_path=input_path,
        metadata=PackMetadata(
            format_name="mrpack",
            minecraft_version=minecraft_version,
            loader=loader,
        ),
        mods=mods,
    )


def _read_curseforge_zip(input_path: Path) -> PackData:
    with ZipFile(input_path, "r") as archive:
        manifest_raw = archive.read("manifest.json").decode("utf-8")
        manifest = json.loads(manifest_raw)

        mods = _read_curseforge_manifest_files(manifest)
        mods.extend(_read_override_mod_jars(archive, manifest))

    minecraft_info = manifest.get("minecraft", {})
    minecraft_version = minecraft_info.get("version")
    loader = _extract_loader_from_curseforge_manifest(minecraft_info)

    return PackData(
        input_path=input_path,
        metadata=PackMetadata(
            format_name="curseforge_zip",
            minecraft_version=minecraft_version,
            loader=loader,
        ),
        mods=mods,
    )


def _read_curseforge_manifest_files(manifest: dict) -> list[SourceMod]:
    mods: list[SourceMod] = []
    for item in manifest.get("files", []):
        project_id = item.get("projectID")
        file_id = item.get("fileID")
        required = item.get("required", True)

        if project_id is None or file_id is None:
            continue

        mods.append(
            SourceMod(
                source_type="curseforge_manifest",
                display_name=f"curseforge:{project_id}",
                source_reference=f"projectID={project_id},fileID={file_id}",
                curseforge_project_id=int(project_id),
                curseforge_file_id=int(file_id),
                optional=not required,
            )
        )
    return mods


def _read_override_mod_jars(archive: ZipFile, manifest: dict) -> list[SourceMod]:
    overrides_dir = manifest.get("overrides", "overrides").rstrip("/")
    prefix = f"{overrides_dir}/mods/"

    mods: list[SourceMod] = []
    for name in archive.namelist():
        if not name.startswith(prefix) or not name.endswith(".jar"):
            continue

        content = archive.read(name)
        sha1 = hashlib.sha1(content).hexdigest()
        rel = name[len(overrides_dir) + 1 :] if name.startswith(f"{overrides_dir}/") else name

        mods.append(
            SourceMod(
                source_type="curseforge_override",
                display_name=Path(name).name,
                source_reference=rel,
                sha1=sha1,
            )
        )

    return mods


def _extract_loader_from_modrinth_dependencies(dependencies: dict) -> str | None:
    for key in dependencies:
        if key == "minecraft":
            continue
        if key.endswith("-loader"):
            return key.removesuffix("-loader")
        return key
    return None


def _extract_loader_from_curseforge_manifest(minecraft_info: dict) -> str | None:
    mod_loaders = minecraft_info.get("modLoaders", [])
    for loader_entry in mod_loaders:
        loader_id = loader_entry.get("id", "")
        if "-" in loader_id:
            return loader_id.split("-", 1)[0].lower()
        if loader_id:
            return loader_id.lower()
    return None
