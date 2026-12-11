"""Tkinter Song Catalog window for TJAScener.

Import SongCatalogWindow from this module and instantiate it with the existing
Tk root to open a read-only catalog of TJA metadata.
"""
from __future__ import annotations

import csv
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from tja_catalog import SongRecord, scan_song_library

DEFAULT_SONGS_PATH = Path(r"I:\YataiDON-Windows\Songs")

COLORS = {
    "background": "#090909",
    "panel": "#141414",
    "panel_alt": "#1b1b1b",
    "input": "#202020",
    "border": "#303030",
    "text": "#eeeeee",
    "muted": "#b8b8b8",
    "subtle": "#858585",
    "accent": "#8daeff",
    "selected": "#293b59",
    "success": "#a8d5b5",
    "warning": "#e5c58d",
    "error": "#e6a0a0",
}


class SongCatalogWindow(tk.Toplevel):
    """Read-only browser for song-level TJA metadata, including GENRE."""

    def __init__(self, parent: tk.Misc, default_songs_path: Path | str = DEFAULT_SONGS_PATH):
        super().__init__(parent)
        self.parent = parent
        self.title("TJAScener — Song Catalog")
        self.configure(bg=COLORS["background"])
        self.geometry("1240x760")
        self.minsize(980, 600)
        self.transient(parent)

        self.records: list[SongRecord] = []
        self.records_by_iid: dict[str, SongRecord] = {}
        self.songs_path_var = tk.StringVar(value=str(default_songs_path))
        self.search_var = tk.StringVar()
        self.genre_var = tk.StringVar(value="All genre guesses")
        self.summary_var = tk.StringVar(value="Choose the YataiDON Songs folder and scan its TJA files.")
        self.details_var = tk.StringVar(value="Select a song to inspect its TJA metadata.")
        self.scan_button: ttk.Button | None = None
        self.genre_combo: ttk.Combobox | None = None

        self._configure_style()
        self._build_ui()
        self.search_var.trace_add("write", lambda *_: self._apply_filters())
        self.genre_var.trace_add("write", lambda *_: self._apply_filters())

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Catalog.TFrame", background=COLORS["background"])
        style.configure("Catalog.Panel.TFrame", background=COLORS["panel"])
        style.configure("Catalog.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Catalog.Muted.TLabel", background=COLORS["background"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Catalog.Title.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 19, "bold"))
        style.configure("Catalog.Treeview", background=COLORS["panel"], fieldbackground=COLORS["panel"], foreground=COLORS["text"], rowheight=28, borderwidth=0, font=("Segoe UI", 9))
        style.map("Catalog.Treeview", background=[("selected", COLORS["selected"])], foreground=[("selected", COLORS["text"])])
        style.configure("Catalog.Treeview.Heading", background=COLORS["panel_alt"], foreground=COLORS["muted"], relief="flat", padding=(7, 7), font=("Segoe UI", 8, "bold"))
        style.map("Catalog.Treeview.Heading", background=[("active", COLORS["border"])])
        style.configure("Catalog.TButton", background=COLORS["panel_alt"], foreground=COLORS["text"], bordercolor=COLORS["border"], padding=(10, 7), font=("Segoe UI", 9, "bold"))
        style.map("Catalog.TButton", background=[("active", COLORS["border"])])
        style.configure("Catalog.Accent.TButton", background=COLORS["accent"], foreground="#101010", padding=(12, 8), font=("Segoe UI", 9, "bold"))
        style.configure("Catalog.TEntry", fieldbackground=COLORS["input"], foreground=COLORS["text"], insertcolor=COLORS["text"], padding=7)
        style.configure("Catalog.TCombobox", fieldbackground=COLORS["input"], background=COLORS["panel_alt"], foreground=COLORS["text"], arrowcolor=COLORS["text"], padding=6)
        style.map("Catalog.TCombobox", fieldbackground=[("readonly", COLORS["input"])], foreground=[("readonly", COLORS["text"])])

    def _build_ui(self) -> None:
        outer = ttk.Frame(self, style="Catalog.TFrame", padding=18)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Song Catalog", style="Catalog.Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="Recursively reads TJA metadata. TJA GENRE takes priority; editable folder-name rules fill in missing genres. Source charts are never modified.",
            style="Catalog.Muted.TLabel",
        ).pack(anchor="w", pady=(3, 13))

        path_panel = tk.Frame(outer, bg=COLORS["panel"], padx=12, pady=11, highlightbackground=COLORS["border"], highlightthickness=1)
        path_panel.pack(fill="x", pady=(0, 10))
        tk.Label(path_panel, text="YATAIDON SONGS FOLDER", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 7))
        path_row = tk.Frame(path_panel, bg=COLORS["panel"])
        path_row.pack(fill="x")
        ttk.Entry(path_row, textvariable=self.songs_path_var, style="Catalog.TEntry").pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="Browse…", style="Catalog.TButton", command=self._browse).pack(side="left", padx=(7, 0))
        self.scan_button = ttk.Button(path_row, text="Scan TJA Library", style="Catalog.Accent.TButton", command=self._start_scan)
        self.scan_button.pack(side="left", padx=(7, 0))
        ttk.Button(path_row, text="Export CSV…", style="Catalog.TButton", command=self._export_csv).pack(side="left", padx=(7, 0))

        filters = ttk.Frame(outer, style="Catalog.TFrame")
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text="Search", style="Catalog.Muted.TLabel").pack(side="left", padx=(0, 6))
        ttk.Entry(filters, textvariable=self.search_var, style="Catalog.TEntry", width=36).pack(side="left")
        ttk.Label(filters, text="Genre guess", style="Catalog.Muted.TLabel").pack(side="left", padx=(14, 6))
        self.genre_combo = ttk.Combobox(filters, textvariable=self.genre_var, state="readonly", values=("All genre guesses",), width=34, style="Catalog.TCombobox")
        self.genre_combo.pack(side="left")
        ttk.Label(filters, textvariable=self.summary_var, style="Catalog.Muted.TLabel").pack(side="right")

        table_frame = tk.Frame(outer, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
        table_frame.pack(fill="both", expand=True)
        columns = ("title", "artist", "collection", "category", "genre_guess", "basis", "tja_genre", "bpm", "video", "file")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse", style="Catalog.Treeview")
        headings = {
            "title": "TITLE",
            "artist": "ARTIST",
            "collection": "COLLECTION",
            "category": "TAIKO CATEGORY",
            "genre_guess": "GENRE GUESS",
            "basis": "BASIS",
            "tja_genre": "TJA GENRE",
            "bpm": "BPM",
            "video": "VIDEO",
            "file": "TJA FILE",
        }
        widths = {"title": 190, "artist": 125, "collection": 145, "category": 130, "genre_guess": 195, "basis": 105, "tja_genre": 115, "bpm": 55, "video": 85, "file": 260}
        for column in columns:
            self.tree.heading(column, text=headings[column], anchor="w")
            self.tree.column(column, width=widths[column], minwidth=65, anchor="w", stretch=column in ("title", "genre_guess", "file"))
        self.tree.tag_configure("assigned", foreground=COLORS["success"])
        self.tree.tag_configure("missing", foreground=COLORS["error"])
        self.tree.tag_configure("unassigned", foreground=COLORS["warning"])
        self.tree.tag_configure("read_error", foreground=COLORS["error"])
        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self._show_details)
        self.tree.bind("<Double-1>", self._open_song_folder)

        details_panel = tk.Frame(outer, bg=COLORS["panel"], padx=12, pady=9, highlightbackground=COLORS["border"], highlightthickness=1)
        details_panel.pack(fill="x", pady=(10, 0))
        tk.Label(details_panel, text="SELECTED SONG DETAILS", bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.details_label = tk.Label(details_panel, textvariable=self.details_var, bg=COLORS["panel"], fg=COLORS["text"], justify="left", anchor="w", font=("Consolas", 8), wraplength=1160)
        self.details_label.pack(fill="x", pady=(5, 0))

    def _browse(self) -> None:
        selected = filedialog.askdirectory(parent=self, title="Select the YataiDON Songs folder")
        if selected:
            self.songs_path_var.set(selected)

    def _start_scan(self) -> None:
        folder = Path(self.songs_path_var.get()).expanduser()
        if not folder.is_dir():
            messagebox.showerror("Songs folder not found", f"This folder does not exist:\n{folder}", parent=self)
            return
        if self.scan_button:
            self.scan_button.configure(state="disabled", text="Scanning…")
        self.summary_var.set("Scanning TJA headers…")
        worker = threading.Thread(target=self._scan_worker, args=(folder,), daemon=True)
        worker.start()

    def _scan_worker(self, folder: Path) -> None:
        try:
            records = scan_song_library(folder)
            error = None
        except Exception as exc:  # surfaced to UI; no writes are performed
            records = []
            error = str(exc)
        try:
            self.after(0, self._finish_scan, records, error)
        except tk.TclError:
            pass

    def _finish_scan(self, records: list[SongRecord], error: str | None) -> None:
        if self.scan_button:
            self.scan_button.configure(state="normal", text="Scan TJA Library")
        if error:
            self.summary_var.set("Scan failed")
            messagebox.showerror("TJA scan failed", error, parent=self)
            return
        self.records = records
        genres = sorted({record.music_genre_guess for record in records if record.music_genre_guess}, key=str.casefold)
        if self.genre_combo:
            self.genre_combo.configure(values=("All genre guesses", "[Unknown]", *genres))
        self.genre_var.set("All genre guesses")
        self._apply_filters()
        from_tja = sum(record.genre_source == "TJA" for record in records)
        from_folder = sum(record.genre_source == "Folder" for record in records)
        unresolved = sum(record.genre_source == "Missing" for record in records)
        assigned = sum(record.video_status == "assigned" for record in records)
        missing_video = sum(record.video_status == "missing" for record in records)
        self.summary_var.set(
            f"{len(records)} TJA files  ·  {len(genres)} genre suggestions  ·  {from_tja} declared GENRE / {from_folder} explicit folder rules / {unresolved} without declared genre  ·  {assigned} videos assigned  ·  {missing_video} missing"
        )

    def _apply_filters(self) -> None:
        query = self.search_var.get().strip().casefold()
        selected_genre = self.genre_var.get()
        self.tree.delete(*self.tree.get_children())
        self.records_by_iid.clear()
        shown = 0
        for index, record in enumerate(self.records):
            if selected_genre == "[Unknown]" and record.music_genre_guess != "Unknown / Unclassified":
                continue
            if selected_genre not in ("All genre guesses", "[Unknown]") and record.music_genre_guess != selected_genre:
                continue
            searchable = " ".join((record.title, record.artist, record.genre, record.music_genre_guess, record.taiko_category, record.collection, record.genre_guess_source, record.genre_source, record.genre_folder, record.relative_path, str(record.song_folder))).casefold()
            if query and query not in searchable:
                continue
            iid = str(index)
            tag = "read_error" if record.error else record.video_status
            values = (
                record.title,
                record.artist,
                record.collection,
                record.taiko_category,
                record.music_genre_guess,
                record.genre_guess_source,
                record.declared_genre or "—",
                record.bpm,
                record.video_status.upper(),
                record.relative_path,
            )
            self.tree.insert("", "end", iid=iid, values=values, tags=(tag,))
            self.records_by_iid[iid] = record
            shown += 1
        if self.records:
            self.summary_var.set(f"Showing {shown} of {len(self.records)} TJA files")

    def _show_details(self, _event: tk.Event | None = None) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        record = self.records_by_iid.get(selected[0])
        if not record:
            return
        detail_lines = [
            f"TJA:       {record.tja_path}",
            f"COLLECTION: {record.collection or '[Unknown]'}",
            f"TAIKO CAT:  {record.taiko_category or '[Unknown]'}",
            f"GENRE GUESS: {record.music_genre_guess} ({record.genre_guess_source}; confidence {record.genre_guess_confidence})",
            f"TJA GENRE:  {record.declared_genre or '[No GENRE header]'}",
            f"FOLDER RULE: {record.genre_folder or '[No explicit genre rule]'}",
            f"ARTIST:    {record.artist or '[Not specified]'}",
            f"BPM/OFF:   {record.bpm or '?'} / {record.offset or '?'}",
            f"COURSES:   {', '.join(record.course_names) or '[Not detected]'}",
            f"BGMOVIE:   {record.video_status} | {record.bgmovie_reference or '[No header]'}",
            f"RESOLVED:  {record.bgmovie_path or '[None]'}",
            f"WAVE:      {record.wave_status} | {record.wave_reference or '[No header]'}",
            f"SCENE:     {record.scene_preset or '[Not set]'} | ENCODING: {record.encoding or '[Unknown]'}",
        ]
        if record.error:
            detail_lines.append(f"ERROR:     {record.error}")
        self.details_var.set("\n".join(detail_lines))

    def _open_song_folder(self, _event: tk.Event | None = None) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        record = self.records_by_iid.get(selected[0])
        if record and record.song_folder.is_dir() and hasattr(os, "startfile"):
            os.startfile(str(record.song_folder))  # type: ignore[attr-defined]

    def _export_csv(self) -> None:
        if not self.records:
            messagebox.showinfo("Nothing to export", "Scan the TJA library first.", parent=self)
            return
        destination = filedialog.asksaveasfilename(
            parent=self,
            title="Export TJA song catalog",
            defaultextension=".csv",
            initialfile="YataiDON-Song-Catalog.csv",
            filetypes=(("CSV files", "*.csv"),),
        )
        if not destination:
            return
        columns = (
            "title", "artist", "collection", "taiko_category", "music_genre_guess", "genre_guess_source",
            "genre_guess_confidence", "genre", "genre_source", "tja_genre", "folder_genre", "genre_folder",
            "bpm", "offset", "course_count", "courses", "video_status", "bgmovie_reference", "bgmovie_resolved_path", "wave_status",
            "wave_reference", "scene_preset", "tja_relative_path", "song_folder", "encoding", "error",
        )
        try:
            with Path(destination).open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns)
                writer.writeheader()
                for record in self.records:
                    writer.writerow({
                        "title": record.title,
                        "artist": record.artist,
                        "collection": record.collection,
                        "taiko_category": record.taiko_category,
                        "music_genre_guess": record.music_genre_guess,
                        "genre_guess_source": record.genre_guess_source,
                        "genre_guess_confidence": record.genre_guess_confidence,
                        "genre": record.genre,
                        "genre_source": record.genre_source,
                        "tja_genre": record.declared_genre,
                        "folder_genre": record.folder_genre,
                        "genre_folder": record.genre_folder,
                        "bpm": record.bpm,
                        "offset": record.offset,
                        "course_count": record.course_count,
                        "courses": "; ".join(record.course_names),
                        "video_status": record.video_status,
                        "bgmovie_reference": record.bgmovie_reference,
                        "bgmovie_resolved_path": str(record.bgmovie_path or ""),
                        "wave_status": record.wave_status,
                        "wave_reference": record.wave_reference,
                        "scene_preset": record.scene_preset,
                        "tja_relative_path": record.relative_path,
                        "song_folder": str(record.song_folder),
                        "encoding": record.encoding,
                        "error": record.error,
                    })
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc), parent=self)
            return
        messagebox.showinfo("Catalog exported", f"Saved catalog to:\n{destination}", parent=self)
