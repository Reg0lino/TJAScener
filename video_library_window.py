"""Tkinter Video Library browser with display names, multi-selection and bulk tags."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from video_library import (
    VideoAsset, VideoLibraryIndex, format_duration, format_size, make_thumbnail,
)

DEFAULT_LIBRARY = Path(r"I:\YataiDON-Windows\VideoLibrary")
COLORS = {
    "background": "#090909", "panel": "#141414", "panel_alt": "#1b1b1b",
    "input": "#202020", "border": "#303030", "text": "#eeeeee",
    "muted": "#b8b8b8", "subtle": "#858585", "accent": "#8daeff",
    "selected": "#293b59", "success": "#a8d5b5", "warning": "#e5c58d",
    "error": "#e6a0a0",
}


def _display_name(asset: VideoAsset) -> str:
    return asset.display_name.strip() or asset.path.stem


def _parse_tags(value: str) -> list[str]:
    return list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))


class VideoLibraryWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, library_root: Path | str = DEFAULT_LIBRARY, *, standalone: bool = False):
        super().__init__(parent)
        self.title("TJAScener — Video Library")
        self.configure(bg=COLORS["background"])
        self.geometry("1500x900")
        self.minsize(1180, 700)
        if not standalone:
            self.transient(parent)

        self.library_var = tk.StringVar(value=str(library_root))
        self.search_var = tk.StringVar()
        self.collection_var = tk.StringVar(value="All collections")
        self.type_var = tk.StringVar(value="All asset types")
        self.status_var = tk.StringVar(value="Choose Scan Library to index your videos.")
        self.summary_var = tk.StringVar(value="No library scan loaded")
        self.tags_var = tk.StringVar()
        self.display_name_var = tk.StringVar()
        self.records: list[VideoAsset] = []
        self.records_by_iid: dict[str, VideoAsset] = {}
        self.selected_asset: VideoAsset | None = None
        self.preview_image: tk.PhotoImage | None = None
        self.worker_queue: queue.Queue = queue.Queue()
        self.worker_running = False
        self.sort_column = "display_name"
        self.sort_reverse = False

        self._configure_style()
        self._build_ui()
        self.search_var.trace_add("write", lambda *_: self._apply_filters())

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Video.TFrame", background=COLORS["background"])
        style.configure("Video.Panel.TFrame", background=COLORS["panel"])
        style.configure("Video.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Video.Muted.TLabel", background=COLORS["background"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Video.Panel.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Video.Title.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 20, "bold"))
        style.configure("Video.Section.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI", 9, "bold"))
        style.configure("Video.TButton", padding=(9, 6), font=("Segoe UI", 9, "bold"), background=COLORS["panel_alt"], foreground=COLORS["text"])
        style.map("Video.TButton", background=[("active", COLORS["border"]), ("disabled", COLORS["panel"])])
        style.configure("Video.Accent.TButton", padding=(11, 7), font=("Segoe UI", 9, "bold"), background=COLORS["accent"], foreground="#101010")
        style.configure("Video.TEntry", fieldbackground=COLORS["input"], foreground=COLORS["text"], insertcolor=COLORS["text"], padding=6)
        style.configure("Video.TCombobox", fieldbackground=COLORS["input"], background=COLORS["panel_alt"], foreground=COLORS["text"], padding=5)
        style.configure("Video.Treeview", background=COLORS["panel"], fieldbackground=COLORS["panel"], foreground=COLORS["text"], rowheight=28, borderwidth=0, font=("Segoe UI", 9))
        style.map("Video.Treeview", background=[("selected", COLORS["selected"])])
        style.configure("Video.Treeview.Heading", background=COLORS["panel_alt"], foreground=COLORS["muted"], relief="flat", padding=(7, 7), font=("Segoe UI", 8, "bold"))
        style.configure("Video.Horizontal.TProgressbar", troughcolor=COLORS["panel_alt"], background=COLORS["accent"])

    def _build_ui(self) -> None:
        outer = ttk.Frame(self, style="Video.TFrame", padding=16)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer, style="Video.TFrame")
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Video Library", style="Video.Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="Organize visual assets without changing source filenames.", style="Video.Muted.TLabel").pack(anchor="w", pady=(2, 0))

        path_panel = tk.Frame(outer, bg=COLORS["panel"], padx=10, pady=9, highlightbackground=COLORS["border"], highlightthickness=1)
        path_panel.pack(fill="x", pady=(0, 9))
        tk.Label(path_panel, text="VIDEO LIBRARY FOLDER", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 5))
        path_row = ttk.Frame(path_panel, style="Video.Panel.TFrame")
        path_row.pack(fill="x")
        ttk.Entry(path_row, textvariable=self.library_var, style="Video.TEntry").pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="Browse…", style="Video.TButton", command=self._browse).pack(side="left", padx=(6, 0))
        self.scan_button = ttk.Button(path_row, text="Scan Library", style="Video.Accent.TButton", command=self._start_scan)
        self.scan_button.pack(side="left", padx=(6, 0))
        ttk.Button(path_row, text="Generate Missing Thumbnails", style="Video.TButton", command=self._start_thumbnail_batch).pack(side="left", padx=(6, 0))

        filter_row = ttk.Frame(outer, style="Video.TFrame")
        filter_row.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_row, text="Search", style="Video.Muted.TLabel").pack(side="left", padx=(0, 5))
        ttk.Entry(filter_row, textvariable=self.search_var, width=31, style="Video.TEntry").pack(side="left")
        ttk.Label(filter_row, text="Collection", style="Video.Muted.TLabel").pack(side="left", padx=(10, 5))
        self.collection_combo = ttk.Combobox(filter_row, textvariable=self.collection_var, state="readonly", width=21, style="Video.TCombobox", values=("All collections",))
        self.collection_combo.pack(side="left")
        self.collection_combo.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())
        ttk.Label(filter_row, text="Type", style="Video.Muted.TLabel").pack(side="left", padx=(10, 5))
        self.type_combo = ttk.Combobox(filter_row, textvariable=self.type_var, state="readonly", width=17, style="Video.TCombobox", values=("All asset types",))
        self.type_combo.pack(side="left")
        self.type_combo.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())
        ttk.Label(filter_row, textvariable=self.summary_var, style="Video.Muted.TLabel").pack(side="right")

        main_pane = ttk.Panedwindow(outer, orient="horizontal")
        main_pane.pack(fill="both", expand=True)
        list_panel = tk.Frame(main_pane, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
        detail_panel = tk.Frame(main_pane, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1, width=470)
        main_pane.add(list_panel, weight=4)
        main_pane.add(detail_panel, weight=2)

        selection_row = ttk.Frame(list_panel, style="Video.Panel.TFrame")
        selection_row.pack(fill="x", padx=9, pady=(8, 5))
        ttk.Button(selection_row, text="Select All", style="Video.TButton", command=self._select_all).pack(side="left")
        ttk.Button(selection_row, text="Select None", style="Video.TButton", command=self._select_none).pack(side="left", padx=(5, 0))
        ttk.Label(selection_row, text="Ctrl/Shift select · Click a column heading to sort", style="Video.Muted.TLabel").pack(side="right")

        columns = ("display_name", "filename", "collection", "asset_type", "duration", "resolution", "size", "tags")
        self.tree = ttk.Treeview(list_panel, columns=columns, show="headings", selectmode="extended", style="Video.Treeview")
        headings = {"display_name": "DISPLAY NAME", "filename": "SOURCE FILE", "collection": "COLLECTION", "asset_type": "TYPE", "duration": "DURATION", "resolution": "RESOLUTION", "size": "SIZE", "tags": "TAGS"}
        widths = {"display_name": 175, "filename": 180, "collection": 130, "asset_type": 105, "duration": 72, "resolution": 90, "size": 82, "tags": 170}
        for col in columns:
            self.tree.heading(col, text=headings[col], anchor="w", command=lambda c=col: self._sort_by(c))
            self.tree.column(col, width=widths[col], minwidth=55, anchor="w", stretch=(col in ("display_name", "tags")))
        self.tree.tag_configure("probe_error", foreground=COLORS["warning"])
        yscroll = ttk.Scrollbar(list_panel, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(list_panel, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.pack(side="top", fill="both", expand=True, padx=(8, 0))
        yscroll.place(relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
        xscroll.pack(fill="x", padx=8, pady=(0, 7))
        self.tree.bind("<<TreeviewSelect>>", self._show_details)
        self.tree.bind("<Double-1>", lambda _e: self._open_video())

        preview_frame = tk.Frame(detail_panel, bg=COLORS["panel_alt"], width=420, height=244)
        preview_frame.pack(fill="x", padx=12, pady=(12, 9))
        preview_frame.pack_propagate(False)
        self.preview_label = tk.Label(preview_frame, text="Select a video to inspect", bg=COLORS["panel_alt"], fg=COLORS["muted"], font=("Segoe UI", 9))
        self.preview_label.pack(expand=True)
        self.detail_text = tk.StringVar(value="No video selected.")
        tk.Label(detail_panel, textvariable=self.detail_text, bg=COLORS["panel"], fg=COLORS["text"], justify="left", anchor="nw", wraplength=440, font=("Consolas", 8)).pack(fill="x", padx=12, pady=(0, 8))

        edit = tk.Frame(detail_panel, bg=COLORS["panel"], padx=12)
        edit.pack(fill="x", pady=(0, 7))
        tk.Label(edit, text="APP DISPLAY NAME (SOURCE FILE IS NOT RENAMED)", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(2, 4))
        ttk.Entry(edit, textvariable=self.display_name_var, style="Video.TEntry").pack(fill="x")
        ttk.Button(edit, text="Save Display Name", style="Video.TButton", command=self._save_display_name).pack(anchor="w", pady=(5, 8))
        tk.Label(edit, text="TAGS (comma-separated)", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(2, 4))
        ttk.Entry(edit, textvariable=self.tags_var, style="Video.TEntry").pack(fill="x")
        buttons = ttk.Frame(edit, style="Video.Panel.TFrame")
        buttons.pack(fill="x", pady=(5, 8))
        ttk.Button(buttons, text="Save Tags", style="Video.TButton", command=self._save_tags).pack(side="left")
        ttk.Button(buttons, text="Add to Selected", style="Video.TButton", command=self._bulk_add_tags).pack(side="left", padx=(5, 0))
        ttk.Button(buttons, text="Replace Selected", style="Video.TButton", command=self._bulk_replace_tags).pack(side="left", padx=(5, 0))
        ttk.Button(buttons, text="Clear Selected", style="Video.TButton", command=self._bulk_clear_tags).pack(side="left", padx=(5, 0))

        action_row = ttk.Frame(detail_panel, style="Video.Panel.TFrame")
        action_row.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Button(action_row, text="Make Thumbnail", style="Video.TButton", command=self._make_selected_thumbnail).pack(side="left")
        ttk.Button(action_row, text="Open Video", style="Video.TButton", command=self._open_video).pack(side="left", padx=(5, 0))
        ttk.Button(action_row, text="Open Folder", style="Video.TButton", command=self._open_folder).pack(side="left", padx=(5, 0))

        self.progress = ttk.Progressbar(outer, mode="determinate", style="Video.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(8, 3))
        ttk.Label(outer, textvariable=self.status_var, style="Video.Muted.TLabel").pack(anchor="w")

    def _browse(self) -> None:
        selected = filedialog.askdirectory(parent=self, title="Select VideoLibrary folder")
        if selected:
            self.library_var.set(selected)

    def _start_scan(self) -> None:
        if self.worker_running:
            return
        root = Path(self.library_var.get()).expanduser()
        if not root.is_dir():
            messagebox.showerror("Library folder not found", f"This folder does not exist:\n{root}", parent=self)
            return
        self.worker_running = True
        self.scan_button.configure(state="disabled", text="Scanning…")
        self.status_var.set("Scanning video files and reading cached metadata…")
        self.progress.configure(mode="indeterminate")
        self.progress.start(10)
        threading.Thread(target=self._scan_worker, args=(root,), daemon=True).start()
        self.after(100, self._poll_worker)

    def _scan_worker(self, root: Path) -> None:
        try:
            index = VideoLibraryIndex(root)
            records = index.scan(progress=lambda done, total, name: self.worker_queue.put(("progress", done, total, name)))
            self.worker_queue.put(("scan_done", records, None))
        except Exception as exc:
            self.worker_queue.put(("scan_done", [], str(exc)))

    def _start_thumbnail_batch(self) -> None:
        if self.worker_running:
            return
        if not self.records:
            messagebox.showinfo("No scanned videos", "Scan the library first.", parent=self)
            return
        missing = [r for r in self.records if not r.thumbnail_path]
        if not missing:
            messagebox.showinfo("Thumbnails complete", "Every listed video already has a thumbnail.", parent=self)
            return
        self.worker_running = True
        self.status_var.set(f"Generating thumbnails for {len(missing)} videos…")
        self.progress.configure(mode="determinate", maximum=len(missing), value=0)
        threading.Thread(target=self._thumbnail_batch_worker, args=(missing, Path(self.library_var.get()).expanduser()), daemon=True).start()
        self.after(100, self._poll_worker)

    def _thumbnail_batch_worker(self, records: list[VideoAsset], root: Path) -> None:
        success = errors = 0
        for index, record in enumerate(records, start=1):
            try:
                make_thumbnail(root, record.relative_path, record.duration_seconds)
                success += 1
            except Exception:
                errors += 1
            self.worker_queue.put(("thumb_progress", index, len(records), record.relative_path))
        self.worker_queue.put(("thumb_done", success, errors))

    def _poll_worker(self) -> None:
        try:
            while True:
                message = self.worker_queue.get_nowait()
                kind = message[0]
                if kind == "progress":
                    _, done, total, name = message
                    self.status_var.set(f"Indexing {done:,} / {total:,}: {name}")
                elif kind == "scan_done":
                    _, records, error = message
                    self.worker_running = False
                    self.progress.stop()
                    self.progress.configure(mode="determinate", value=0)
                    self.scan_button.configure(state="normal", text="Scan Library")
                    if error:
                        self.status_var.set("Scan failed")
                        messagebox.showerror("Video library scan failed", error, parent=self)
                    else:
                        self.records = records
                        self._refresh_filter_values()
                        self._apply_filters()
                        total_size = sum(r.size_bytes for r in records)
                        self.status_var.set(f"Indexed {len(records):,} videos · {format_size(total_size)} total · Metadata in Metadata/video_library.sqlite3")
                elif kind == "thumb_progress":
                    _, done, total, relative = message
                    self.progress.configure(value=done)
                    self.status_var.set(f"Generating thumbnail {done:,} / {total:,}: {relative}")
                elif kind == "thumb_done":
                    _, success, errors = message
                    self.worker_running = False
                    self.progress.configure(value=0)
                    self.status_var.set(f"Thumbnail generation finished: {success} created, {errors} failed. Refreshing index…")
                    self._start_scan()
                elif kind == "single_thumb_done":
                    _, path, error, relative = message
                    self.worker_running = False
                    if error:
                        messagebox.showerror("Thumbnail failed", error, parent=self)
                    else:
                        self.records = [VideoAsset(**{**r.__dict__, "thumbnail_path": path}) if r.relative_path == relative else r for r in self.records]
                        self._show_details()
                        self.status_var.set("Thumbnail generated")
        except queue.Empty:
            pass
        if self.worker_running:
            self.after(100, self._poll_worker)

    def _refresh_filter_values(self) -> None:
        collections = sorted({r.collection for r in self.records}, key=str.casefold)
        types = sorted({r.asset_type for r in self.records}, key=str.casefold)
        self.collection_combo.configure(values=("All collections", *collections))
        self.type_combo.configure(values=("All asset types", *types))
        if self.collection_var.get() not in ("All collections", *collections):
            self.collection_var.set("All collections")
        if self.type_var.get() not in ("All asset types", *types):
            self.type_var.set("All asset types")

    def _sort_key(self, asset: VideoAsset, column: str):
        if column == "display_name": return _display_name(asset).casefold()
        if column == "filename": return asset.path.name.casefold()
        if column == "collection": return asset.collection.casefold()
        if column == "asset_type": return asset.asset_type.casefold()
        if column == "duration": return asset.duration_seconds if asset.duration_seconds is not None else -1
        if column == "resolution": return (asset.width or 0) * (asset.height or 0)
        if column == "size": return asset.size_bytes
        if column == "tags": return ", ".join(asset.tags).casefold()
        return _display_name(asset).casefold()

    def _sort_by(self, column: str) -> None:
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column, self.sort_reverse = column, False
        selected = self._selected_paths()
        self._apply_filters()
        self._restore_selection(selected)

    def _apply_filters(self) -> None:
        if not hasattr(self, "tree"):
            return
        selected = self._selected_paths()
        query = self.search_var.get().strip().casefold()
        selected_collection = self.collection_var.get()
        selected_type = self.type_var.get()
        filtered = []
        for record in self.records:
            if selected_collection != "All collections" and record.collection != selected_collection:
                continue
            if selected_type != "All asset types" and record.asset_type != selected_type:
                continue
            searchable = " ".join((_display_name(record), record.path.name, record.relative_path, record.collection, record.asset_type, record.codec, *record.tags)).casefold()
            if query and query not in searchable:
                continue
            filtered.append(record)
        filtered.sort(key=lambda item: self._sort_key(item, self.sort_column), reverse=self.sort_reverse)
        self.tree.delete(*self.tree.get_children())
        self.records_by_iid.clear()
        for index, record in enumerate(filtered):
            iid = str(index)
            self.tree.insert("", "end", iid=iid, values=(_display_name(record), record.path.name, record.collection, record.asset_type, format_duration(record.duration_seconds), record.resolution, format_size(record.size_bytes), ", ".join(record.tags)), tags=(("probe_error",) if record.probe_error else ()))
            self.records_by_iid[iid] = record
        self._restore_selection(selected)
        self._update_selection_summary()

    def _selected_paths(self) -> set[str]:
        return {self.records_by_iid[iid].relative_path for iid in self.tree.selection() if iid in self.records_by_iid}

    def _restore_selection(self, relative_paths: set[str]) -> None:
        matched = [iid for iid, item in self.records_by_iid.items() if item.relative_path in relative_paths]
        if matched:
            self.tree.selection_set(*matched)

    def _selected_assets(self) -> list[VideoAsset]:
        children = list(self.tree.get_children())
        selected = set(self.tree.selection())
        return [self.records_by_iid[iid] for iid in children if iid in selected and iid in self.records_by_iid]

    def _focused_asset(self) -> VideoAsset | None:
        focus = self.tree.focus()
        if focus in self.records_by_iid:
            return self.records_by_iid[focus]
        selected = self._selected_assets()
        return selected[0] if selected else None

    def _select_all(self) -> None:
        children = self.tree.get_children()
        if children:
            self.tree.selection_set(*children)
        self._update_selection_summary()

    def _select_none(self) -> None:
        selected = self.tree.selection()
        if selected:
            self.tree.selection_remove(*selected)
        self._update_selection_summary()

    def _update_selection_summary(self) -> None:
        self.summary_var.set(f"Showing {len(self.tree.get_children()):,} of {len(self.records):,} · {len(self.tree.selection()):,} selected")

    def _show_details(self, _event: tk.Event | None = None) -> None:
        selected = self._selected_assets()
        asset = self._focused_asset()
        if not selected or not asset:
            self.selected_asset = None
            self.tags_var.set("")
            self.display_name_var.set("")
            self.detail_text.set("No video selected.")
            self.preview_image = None
            self.preview_label.configure(image="", text="Select a video to inspect")
            self._update_selection_summary()
            return
        self.selected_asset = asset
        self.display_name_var.set(asset.display_name)
        self.tags_var.set(", ".join(asset.tags))
        details = [
            f"DISPLAY:    {_display_name(asset)}",
            f"SOURCE:     {asset.path.name}",
            f"COLLECTION: {asset.collection}",
            f"TYPE:       {asset.asset_type}",
            f"DURATION:   {format_duration(asset.duration_seconds)}",
            f"VIDEO:      {asset.resolution} · {asset.fps or '?'} FPS · {asset.codec or '?'}",
            f"SIZE:       {format_size(asset.size_bytes)}",
            f"PATH:       {asset.relative_path}",
            f"SELECTED:   {len(selected)} video(s)",
        ]
        if asset.probe_error:
            details.append(f"PROBE:      {asset.probe_error}")
        self.detail_text.set("\n".join(details))
        self._load_or_generate_thumbnail(asset)
        self._update_selection_summary()

    def _load_or_generate_thumbnail(self, asset: VideoAsset) -> None:
        if asset.thumbnail_path and asset.thumbnail_path.is_file():
            self._display_thumbnail(asset.thumbnail_path)
            return
        self.preview_image = None
        self.preview_label.configure(image="", text="No thumbnail yet\nUse Make Thumbnail or Generate Missing Thumbnails")

    def _display_thumbnail(self, path: Path) -> None:
        try:
            image = tk.PhotoImage(file=str(path))
            self.preview_image = image
            self.preview_label.configure(image=image, text="")
        except tk.TclError as exc:
            self.preview_label.configure(image="", text=f"Could not load thumbnail\n{exc}")

    def _replace_record(self, updated: VideoAsset) -> None:
        self.records = [updated if r.relative_path == updated.relative_path else r for r in self.records]
        self._apply_filters()
        for iid, record in self.records_by_iid.items():
            if record.relative_path == updated.relative_path:
                self.tree.selection_add(iid)
                self.tree.focus(iid)
                self._show_details()
                break

    def _save_display_name(self) -> None:
        selected = self._selected_assets()
        asset = self.selected_asset
        if len(selected) != 1 or not asset:
            messagebox.showinfo("Select one video", "Choose exactly one video to set its display name.", parent=self)
            return
        name = self.display_name_var.get().strip()
        try:
            VideoLibraryIndex(Path(self.library_var.get()).expanduser()).save_display_name(asset.relative_path, name)
        except Exception as exc:
            messagebox.showerror("Could not save display name", str(exc), parent=self)
            return
        updated = VideoAsset(**{**asset.__dict__, "display_name": name})
        self._replace_record(updated)
        self.status_var.set("Display name saved. The source filename was not changed.")

    def _save_tags(self) -> None:
        asset = self.selected_asset
        if not asset:
            return
        tags = _parse_tags(self.tags_var.get())
        try:
            VideoLibraryIndex(Path(self.library_var.get()).expanduser()).save_tags(asset.relative_path, tags)
        except Exception as exc:
            messagebox.showerror("Could not save tags", str(exc), parent=self)
            return
        updated = VideoAsset(**{**asset.__dict__, "tags": tuple(tags)})
        self._replace_record(updated)
        self.status_var.set(f"Saved tags for {_display_name(updated)}")

    def _bulk_update_tags(self, mode: str) -> None:
        selected = self._selected_assets()
        if not selected:
            messagebox.showinfo("No videos selected", "Select one or more videos first.", parent=self)
            return
        new_tags = _parse_tags(self.tags_var.get())
        updates: list[tuple[str, list[str]]] = []
        updated_records: dict[str, VideoAsset] = {}
        for asset in selected:
            if mode == "add":
                tags = list(dict.fromkeys([*asset.tags, *new_tags]))
            elif mode == "clear":
                tags = []
            else:
                tags = new_tags
            updates.append((asset.relative_path, tags))
            updated_records[asset.relative_path] = VideoAsset(**{**asset.__dict__, "tags": tuple(tags)})
        try:
            VideoLibraryIndex(Path(self.library_var.get()).expanduser()).save_tags_bulk(updates)
        except Exception as exc:
            messagebox.showerror("Could not update tags", str(exc), parent=self)
            return
        self.records = [updated_records.get(r.relative_path, r) for r in self.records]
        self._apply_filters()
        self._restore_selection(set(updated_records))
        self._show_details()
        self.status_var.set(f"Updated tags for {len(selected)} video(s).")

    def _bulk_add_tags(self) -> None:
        self._bulk_update_tags("add")

    def _bulk_replace_tags(self) -> None:
        self._bulk_update_tags("replace")

    def _bulk_clear_tags(self) -> None:
        if not messagebox.askyesno("Clear tags", "Remove all tags from every selected video?", parent=self):
            return
        self._bulk_update_tags("clear")

    def _make_selected_thumbnail(self) -> None:
        asset = self.selected_asset
        if not asset or self.worker_running:
            return
        root = Path(self.library_var.get()).expanduser()
        self.worker_running = True
        self.status_var.set(f"Generating thumbnail for {asset.path.name}…")
        threading.Thread(target=self._single_thumbnail_worker, args=(asset, root), daemon=True).start()
        self.after(100, self._poll_worker)

    def _single_thumbnail_worker(self, asset: VideoAsset, root: Path) -> None:
        try:
            path = make_thumbnail(root, asset.relative_path, asset.duration_seconds)
            self.worker_queue.put(("single_thumb_done", path, None, asset.relative_path))
        except Exception as exc:
            self.worker_queue.put(("single_thumb_done", None, str(exc), asset.relative_path))

    def _open_video(self) -> None:
        asset = self.selected_asset
        if not asset:
            return
        self._open_path(asset.path)

    def _open_folder(self) -> None:
        asset = self.selected_asset
        if not asset:
            return
        self._open_path(asset.path.parent)

    def _open_path(self, path: Path) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror("Could not open", str(exc), parent=self)


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    window = VideoLibraryWindow(root, standalone=True)
    window.protocol("WM_DELETE_WINDOW", root.destroy)
    window.after(100, window.lift)
    window.after(150, window.focus_force)
    root.mainloop()
