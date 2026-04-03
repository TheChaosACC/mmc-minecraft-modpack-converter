# Modpack Converter

A CLI and desktop GUI tool to read `.mrpack` and CurseForge `.zip` modpacks, resolve compatible mods for a different Minecraft loader/version, download converted mods, and report any mods that could not be converted or were excluded.

## Features

- Reads Modrinth packs (`.mrpack`) and CurseForge packs (`.zip`)
- Resolves source mods to Modrinth projects when possible
- Finds versions compatible with a target loader + Minecraft version
- Downloads converted mod files into an output folder
- Writes a JSON conversion report with `converted`, `failed`, and `excluded` mods

## Install

```bash
pip install -e .
```

## Usage

```bash
modpack-converter \
  --input ./pack.mrpack \
  --target-loader fabric \
  --target-mc-version 1.20.1 \
  --output-dir ./converted
```

## GUI

Launch the desktop window:

```bash
modpack-converter-gui
```

If `tkinter` is not installed on your system, use the browser GUI instead:

```bash
modpack-converter-web --host 127.0.0.1 --port 8765
```

Then open `http://127.0.0.1:8765`.

The web GUI will auto-open your browser by default. Disable with:

```bash
modpack-converter-web --no-open-browser
```

The GUI lets you:

- Choose input `.mrpack` or `.zip`
- Pick output directory
- Select target loader and Minecraft version
- Provide optional CurseForge API key
- Run conversion and see live logs with failed/excluded mods

### CurseForge API key (optional)

CurseForge packs usually only include project/file IDs. Provide an API key to improve conversion success from CurseForge manifests:

```bash
export CURSEFORGE_API_KEY="your-key"
modpack-converter --input ./pack.zip --target-loader neoforge --target-mc-version 1.21.1 --output-dir ./converted
```

## Output

- Downloaded jars: `<output-dir>/mods/*.jar`
- Conversion report: `<output-dir>/conversion-report.json`

## Notes

- Some mods do not exist on the target loader/version and will be listed under `failed`.
- Some entries are intentionally skipped (for example, unsupported manifest-only entries with no resolvable metadata) and will be listed under `excluded`.

## Releases

Prebuilt app bundles are published in GitHub Releases for this project.
