from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests


class ApiError(RuntimeError):
    pass


@dataclass
class ModrinthProjectHit:
    project_id: str
    slug: str
    title: str


class ModrinthClient:
    def __init__(self, timeout: int = 20, user_agent: str = "modpack-converter/0.1.0") -> None:
        self.base_url = "https://api.modrinth.com/v2"
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

    def get_version_by_file_hash(self, file_hash: str, algorithm: str = "sha1") -> dict[str, Any]:
        url = f"{self.base_url}/version_file/{file_hash}"
        response = self.session.get(url, params={"algorithm": algorithm}, timeout=self.timeout)
        if response.status_code == 404:
            raise ApiError("version_not_found")
        if response.status_code >= 400:
            raise ApiError(f"modrinth_version_file_failed:{response.status_code}")
        return response.json()

    def search_projects(self, query: str, limit: int = 5) -> list[ModrinthProjectHit]:
        facets = [["project_type:mod"]]
        response = self.session.get(
            f"{self.base_url}/search",
            params={"query": query, "limit": limit, "facets": __import__("json").dumps(facets)},
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise ApiError(f"modrinth_search_failed:{response.status_code}")

        hits = response.json().get("hits", [])
        result: list[ModrinthProjectHit] = []
        for hit in hits:
            result.append(
                ModrinthProjectHit(
                    project_id=hit["project_id"],
                    slug=hit.get("slug", ""),
                    title=hit.get("title", ""),
                )
            )
        return result

    def list_project_versions(self, project_id: str, loader: str, minecraft_version: str) -> list[dict[str, Any]]:
        params = {
            "loaders": __import__("json").dumps([loader]),
            "game_versions": __import__("json").dumps([minecraft_version]),
        }
        response = self.session.get(
            f"{self.base_url}/project/{project_id}/version",
            params=params,
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise ApiError(f"modrinth_versions_failed:{response.status_code}")
        return response.json()


class CurseForgeClient:
    def __init__(self, api_key: str, timeout: int = 20) -> None:
        self.base_url = "https://api.curseforge.com/v1"
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"x-api-key": api_key})

    def get_mod(self, mod_id: int) -> dict[str, Any]:
        response = self.session.get(f"{self.base_url}/mods/{mod_id}", timeout=self.timeout)
        if response.status_code >= 400:
            raise ApiError(f"curseforge_mod_failed:{response.status_code}")
        return response.json().get("data", {})
