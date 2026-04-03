from __future__ import annotations

import json
import os
import threading
import traceback
from pathlib import Path
from queue import Empty, Queue
from typing import TYPE_CHECKING, Any

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
except ModuleNotFoundError:
    tk = None  # type: ignore[assignment]
    filedialog = None  # type: ignore[assignment]
    messagebox = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]
    ScrolledText = Any  # type: ignore[misc,assignment]

if TYPE_CHECKING:
    from tkinter import BooleanVar, StringVar, Tk

from .converter import ModpackConverter, report_to_dict
from .pack_readers import read_pack
from .providers import CurseForgeClient, ModrinthClient


class ConverterApp:
    def __init__(self, root: "Tk") -> None:
        self.root = root
        self.root.title("Modpack Converter")
        self.root.geometry("900x680")

        self.input_path = tk.StringVar()  # type: ignore[union-attr]
        self.output_dir = tk.StringVar()  # type: ignore[union-attr]
        self.target_loader = tk.StringVar(value="fabric")  # type: ignore[union-attr]
        self.target_mc_version = tk.StringVar(value="1.20.1")  # type: ignore[union-attr]
        self.curseforge_api_key = tk.StringVar(value=os.getenv("CURSEFORGE_API_KEY", ""))  # type: ignore[union-attr]
        self.timeout = tk.StringVar(value="25")  # type: ignore[union-attr]
        self.dry_run = tk.BooleanVar(value=False)  # type: ignore[union-attr]

        self.log_queue: Queue[tuple[str, str]] = Queue()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self._poll_queue()

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)

        title = ttk.Label(main, text="Minecraft Modpack Converter", font=("TkDefaultFont", 13, "bold"))
        title.pack(anchor="w")

        subtitle = ttk.Label(
            main,
            text="Convert .mrpack or CurseForge .zip mods to another loader/version.",
        )
        subtitle.pack(anchor="w", pady=(2, 12))

        form = ttk.Frame(main)
        form.pack(fill="x")

        self._row_with_entry_and_button(
            container=form,
            row=0,
            label_text="Input pack (.mrpack/.zip)",
            variable=self.input_path,
            button_text="Browse",
            button_command=self._choose_input_file,
        )

        self._row_with_entry_and_button(
            container=form,
            row=1,
            label_text="Output directory",
            variable=self.output_dir,
            button_text="Browse",
            button_command=self._choose_output_dir,
        )

        ttk.Label(form, text="Target loader").grid(row=2, column=0, sticky="w", pady=(8, 0))
        loader_combo = ttk.Combobox(
            form,
            textvariable=self.target_loader,
            state="readonly",
            values=["fabric", "forge", "neoforge", "quilt"],
            width=16,
        )
        loader_combo.grid(row=2, column=1, sticky="w", pady=(8, 0), padx=(8, 0))

        ttk.Label(form, text="Target MC version").grid(row=2, column=2, sticky="w", pady=(8, 0), padx=(16, 0))
        ttk.Entry(form, textvariable=self.target_mc_version, width=20).grid(
            row=2, column=3, sticky="w", pady=(8, 0), padx=(8, 0)
        )

        ttk.Label(form, text="CurseForge API key (optional)").grid(
            row=3, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Entry(form, textvariable=self.curseforge_api_key, width=55, show="*").grid(
            row=3, column=1, columnspan=3, sticky="we", pady=(8, 0), padx=(8, 0)
        )

        ttk.Label(form, text="Timeout (seconds)").grid(row=4, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(form, textvariable=self.timeout, width=10).grid(
            row=4, column=1, sticky="w", pady=(8, 0), padx=(8, 0)
        )

        ttk.Checkbutton(form, variable=self.dry_run, text="Dry run (resolve only, do not download)").grid(
            row=4, column=2, columnspan=2, sticky="w", pady=(8, 0), padx=(16, 0)
        )

        form.grid_columnconfigure(1, weight=1)
        form.grid_columnconfigure(3, weight=1)

        button_bar = ttk.Frame(main)
        button_bar.pack(fill="x", pady=(12, 8))

        self.run_button = ttk.Button(button_bar, text="Start Conversion", command=self._start_conversion)
        self.run_button.pack(side="left")

        self.clear_button = ttk.Button(button_bar, text="Clear Log", command=self._clear_log)
        self.clear_button.pack(side="left", padx=(8, 0))

        self.status_label = ttk.Label(button_bar, text="Idle")
        self.status_label.pack(side="right")

        self.log_box = ScrolledText(main, height=24, wrap="word")
        self.log_box.pack(fill="both", expand=True)
        self.log_box.configure(state="disabled")

    def _row_with_entry_and_button(
        self,
        container: ttk.Frame,
        row: int,
        label_text: str,
        variable,
        button_text: str,
        button_command,
    ) -> None:
        ttk.Label(container, text=label_text).grid(row=row, column=0, sticky="w", pady=(0 if row == 0 else 8, 0))
        ttk.Entry(container, textvariable=variable).grid(
            row=row,
            column=1,
            columnspan=2,
            sticky="we",
            padx=(8, 8),
            pady=(0 if row == 0 else 8, 0),
        )
        ttk.Button(container, text=button_text, command=button_command).grid(
            row=row,
            column=3,
            sticky="e",
            pady=(0 if row == 0 else 8, 0),
        )

    def _choose_input_file(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select modpack",
            filetypes=[("Modpack files", "*.mrpack *.zip"), ("All files", "*.*")],
        )
        if chosen:
            self.input_path.set(chosen)
            if not self.output_dir.get().strip():
                self.output_dir.set(str(Path(chosen).with_suffix("")) + "-converted")

    def _choose_output_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Select output directory")
        if chosen:
            self.output_dir.set(chosen)

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _start_conversion(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showinfo("Conversion running", "A conversion is already running.")
            return

        input_path = Path(self.input_path.get().strip())
        output_dir = Path(self.output_dir.get().strip())
        target_version = self.target_mc_version.get().strip()

        if not input_path:
            messagebox.showerror("Missing input", "Select an input .mrpack or .zip file.")
            return
        if not input_path.exists():
            messagebox.showerror("Missing input", f"Input file does not exist:\n{input_path}")
            return
        if not output_dir:
            messagebox.showerror("Missing output", "Select an output directory.")
            return
        if not target_version:
            messagebox.showerror("Missing version", "Enter a target Minecraft version.")
            return

        try:
            timeout = int(self.timeout.get().strip())
            if timeout <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid timeout", "Timeout must be a positive integer.")
            return

        self._log("info", "Starting conversion...")
        self._set_running(True)

        args = {
            "input_path": input_path,
            "output_dir": output_dir,
            "target_loader": self.target_loader.get().strip(),
            "target_mc_version": target_version,
            "curseforge_api_key": self.curseforge_api_key.get().strip(),
            "timeout": timeout,
            "dry_run": self.dry_run.get(),
        }

        self.worker_thread = threading.Thread(target=self._convert_worker, kwargs=args, daemon=True)
        self.worker_thread.start()

    def _convert_worker(
        self,
        input_path: Path,
        output_dir: Path,
        target_loader: str,
        target_mc_version: str,
        curseforge_api_key: str,
        timeout: int,
        dry_run: bool,
    ) -> None:
        try:
            self.log_queue.put(("info", f"Input: {input_path}"))
            self.log_queue.put(("info", f"Target: {target_loader} / {target_mc_version}"))
            self.log_queue.put(("info", "Reading pack..."))
            pack = read_pack(input_path)
            self.log_queue.put(("info", f"Detected format: {pack.metadata.format_name}"))
            self.log_queue.put(("info", f"Mods found: {len(pack.mods)}"))

            modrinth = ModrinthClient(timeout=timeout)
            curseforge = (
                CurseForgeClient(api_key=curseforge_api_key, timeout=timeout)
                if curseforge_api_key
                else None
            )

            converter = ModpackConverter(
                modrinth=modrinth,
                curseforge=curseforge,
                target_loader=target_loader,
                target_minecraft_version=target_mc_version,
                output_dir=output_dir,
                dry_run=dry_run,
            )

            self.log_queue.put(("info", "Resolving and converting mods..."))
            report = converter.convert(pack)

            report_path = output_dir / "conversion-report.json"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report_to_dict(report), indent=2), encoding="utf-8")

            self.log_queue.put(("success", "Conversion finished."))
            self.log_queue.put(("success", f"Converted: {len(report.converted)}"))
            self.log_queue.put(("warn", f"Failed: {len(report.failed)}"))
            self.log_queue.put(("warn", f"Excluded: {len(report.excluded)}"))
            self.log_queue.put(("info", f"Report: {report_path}"))

            if report.failed:
                self.log_queue.put(("warn", "Failed mods:"))
                for item in report.failed:
                    self.log_queue.put(("warn", f"- {item.source.display_name}: {item.reason}"))

            if report.excluded:
                self.log_queue.put(("warn", "Excluded mods:"))
                for item in report.excluded:
                    self.log_queue.put(("warn", f"- {item.source.display_name}: {item.reason}"))

            self.log_queue.put(("done", "ok"))
        except Exception as exc:  # noqa: BLE001
            self.log_queue.put(("error", f"Conversion failed: {exc}"))
            self.log_queue.put(("error", traceback.format_exc()))
            self.log_queue.put(("done", "error"))

    def _poll_queue(self) -> None:
        try:
            while True:
                level, text = self.log_queue.get_nowait()
                if level == "done":
                    self._set_running(False)
                    if text == "ok":
                        self.status_label.configure(text="Completed")
                    else:
                        self.status_label.configure(text="Failed")
                    continue
                self._log(level, text)
        except Empty:
            pass
        finally:
            self.root.after(120, self._poll_queue)

    def _set_running(self, running: bool) -> None:
        self.run_button.configure(state="disabled" if running else "normal")
        self.status_label.configure(text="Running..." if running else "Idle")

    def _log(self, level: str, text: str) -> None:
        prefix = {
            "info": "[INFO]",
            "success": "[OK]",
            "warn": "[WARN]",
            "error": "[ERROR]",
        }.get(level, "[LOG]")
        line = f"{prefix} {text}\n"

        self.log_box.configure(state="normal")
        self.log_box.insert("end", line)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")


def main() -> int:
    if tk is None or ttk is None:
        print("tkinter is not installed. Use 'modpack-converter-web --host 127.0.0.1 --port 8765' instead.")
        return 1

    root = tk.Tk()
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    app = ConverterApp(root)
    root.minsize(760, 560)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
