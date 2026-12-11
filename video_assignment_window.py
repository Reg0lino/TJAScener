"""Video-to-song assignment UI for TJAScener.

Songs and videos are selected independently. The user can apply one video to many
songs or distribute several videos across the selected songs. Every TJA mutation
is previewed and individually backed up before the BGMOVIE header is changed.
"""
from __future__ import annotations

import os
import queue
import random
import re
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from tja_catalog import SongRecord, scan_song_library, _decode_tja
from video_assignment import (
    BGMoviePlan, BGMovieApplyResult, VideoAssignmentError,
    apply_bgmovie_update, distribute_videos_to_songs, plan_bgmovie_update, relative_video_reference,
)
from video_library import (
    VideoAsset, VideoLibraryIndex, format_duration, format_size, is_assignable_asset, make_thumbnail,
)
from video_library_window import COLORS, DEFAULT_LIBRARY, VideoLibraryWindow

DEFAULT_SONGS = Path(r"I:\YataiDON-Windows\Songs")

def _asset_title(asset: VideoAsset) -> str:
    return asset.display_name.strip() or asset.path.stem


def _ordered_selected(tree: ttk.Treeview, lookup: dict[str, object]) -> list:
    selected = set(tree.selection())
    return [lookup[iid] for iid in tree.get_children() if iid in selected and iid in lookup]


def _artist_credit_from_tja(record: SongRecord) -> tuple[str, str]:
    """Return a declared ARTIST credit, or the TJA SUBTITLE as a transparent fallback.

    Many charts encode the visible artist/credit in SUBTITLE (often prefixed by --, ++,
    or '/ '). The fallback is labelled in the UI rather than silently presented as a
    verified ARTIST header.
    """
    if record.artist.strip():
        return record.artist.strip(), "ARTIST header"

    try:
        raw = record.tja_path.read_bytes()
        text, _encoding = _decode_tja(raw)
    except (OSError, ValueError):
        return "", "Not listed"

    headers: dict[str, list[str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if not line:
            continue
        if re.match(r"^COURSE\s*:", line, re.IGNORECASE):
            break
        match = re.match(r"^([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.*?)\s*$", line)
        if match:
            headers.setdefault(match.group(1).upper(), []).append(match.group(2).strip())

    for key in ("ARTIST", "ARTISTEN", "ARTISTJA", "SONGARTIST"):
        for value in headers.get(key, []):
            if value:
                return value, "ARTIST header"

    subtitle_values: list[str] = []
    for key in ("SUBTITLEEN", "SUBTITLE"):
        subtitle_values.extend(headers.get(key, []))
    if not subtitle_values:
        for key in sorted(headers):
            if key.startswith("SUBTITLE"):
                subtitle_values.extend(headers[key])

    for value in subtitle_values:
        value = value.strip()
        for prefix in ("--", "++", "/ "):
            if value.startswith(prefix):
                value = value[len(prefix):].strip()
                break
        if value:
            return value, "SUBTITLE fallback"
    return "", "Not listed"


class VideoAssignmentWindow(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        songs_path: Path | str = DEFAULT_SONGS,
        video_root: Path | str = DEFAULT_LIBRARY,
        *,
        standalone: bool = False,
    ) -> None:
        super().__init__(parent)
        self.parent = parent
        self.title("TJAScener — Video Assignment Workshop")
        self.configure(bg=COLORS["background"])
        self.resizable(True, True)
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        window_width = max(900, min(1500, screen_width - 70))
        window_height = max(640, min(900, screen_height - 90))
        x = max(10, (screen_width - window_width) // 2)
        y = max(10, (screen_height - window_height) // 2)
        self.geometry(f"{window_width}x{window_height}+{x}+{y}")
        self.minsize(min(1000, window_width), min(660, window_height))
        # Do not mark this as a transient dialog: Windows can suppress normal
        # maximize controls for transient windows. It is a full workspace.

        self.songs_path_var = tk.StringVar(value=str(songs_path))
        self.video_root_var = tk.StringVar(value=str(video_root))
        self.song_search_var = tk.StringVar()
        self.song_genre_var = tk.StringVar(value="All genre guesses")
        self.song_status_filter_var = tk.StringVar(value="All songs")
        self.video_search_var = tk.StringVar()
        self.video_collection_var = tk.StringVar(value="All collections")
        self.assignment_mode_var = tk.StringVar(value="Same video for all selected songs")
        self.replace_existing_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Scan both folders to load songs and eligible background videos.")
        self.song_count_var = tk.StringVar(value="No songs loaded")
        self.video_count_var = tk.StringVar(value="No videos loaded")
        self.song_detail_var = tk.StringVar(value="Select one or more songs to inspect their metadata.")
        self.video_detail_var = tk.StringVar(value="Select a video to inspect it.")

        self.songs: list[SongRecord] = []
        self.song_records_by_iid: dict[str, SongRecord] = {}
        self.all_video_records: list[VideoAsset] = []
        self.videos: list[VideoAsset] = []
        self.video_records_by_iid: dict[str, VideoAsset] = {}
        self.thumbnail_images: dict[str, tk.PhotoImage] = {}
        self.preview_image: tk.PhotoImage | None = None
        self.worker_queue: queue.Queue = queue.Queue()
        self.worker_running = False
        self.sort_song_column = "title"
        self.sort_song_reverse = False
        self.sort_video_column = "display_name"
        self.sort_video_reverse = False
        self.selection_anchors: dict[str, str] = {}
        self.artist_info: dict[Path, tuple[str, str]] = {}

        self._configure_style()
        self._build_ui()
        self.song_search_var.trace_add("write", lambda *_: self._apply_song_filters())
        self.video_search_var.trace_add("write", lambda *_: self._apply_video_filters())
        self.song_genre_var.trace_add("write", lambda *_: self._apply_song_filters())
        self.song_status_filter_var.trace_add("write", lambda *_: self._apply_song_filters())
        self.video_collection_var.trace_add("write", lambda *_: self._apply_video_filters())

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Workshop.TFrame", background=COLORS["background"])
        style.configure("Workshop.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Workshop.Muted.TLabel", background=COLORS["background"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Workshop.Title.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 20, "bold"))
        style.configure("Workshop.TButton", background=COLORS["panel_alt"], foreground=COLORS["text"], bordercolor=COLORS["border"], padding=(9, 6), font=("Segoe UI", 9, "bold"))
        style.map("Workshop.TButton", background=[("active", COLORS["border"]), ("disabled", COLORS["panel"])])
        style.configure("Workshop.Accent.TButton", background=COLORS["accent"], foreground="#101010", bordercolor=COLORS["accent"], padding=(11, 7), font=("Segoe UI", 9, "bold"))
        style.configure("Workshop.TEntry", fieldbackground=COLORS["input"], foreground=COLORS["text"], insertcolor=COLORS["text"], padding=6)
        style.configure("Workshop.TCombobox", fieldbackground=COLORS["input"], background=COLORS["panel_alt"], foreground=COLORS["text"], padding=5)
        style.configure("Workshop.Treeview", background=COLORS["panel"], fieldbackground=COLORS["panel"], foreground=COLORS["text"], rowheight=28, borderwidth=0, font=("Segoe UI", 9))
        style.map("Workshop.Treeview", background=[("selected", COLORS["selected"])], foreground=[("selected", COLORS["text"])])
        style.configure("Workshop.VideoTreeview", background=COLORS["panel"], fieldbackground=COLORS["panel"], foreground=COLORS["text"], rowheight=62, borderwidth=0, font=("Segoe UI", 9))
        style.map("Workshop.VideoTreeview", background=[("selected", COLORS["selected"])], foreground=[("selected", COLORS["text"])])
        # A custom ttk style needs its own layout. configure()/map() only set
        # appearance; without this, Treeview raises TclError at construction.
        style.layout("Workshop.VideoTreeview", style.layout("Treeview"))
        style.configure("Workshop.Treeview.Heading", background=COLORS["panel_alt"], foreground=COLORS["muted"], relief="flat", padding=(6, 6), font=("Segoe UI", 8, "bold"))
        style.configure("Workshop.Horizontal.TProgressbar", troughcolor=COLORS["panel_alt"], background=COLORS["accent"])

    def _build_ui(self) -> None:
        outer = ttk.Frame(self, style="Workshop.TFrame", padding=12)
        outer.pack(fill="both", expand=True)

        # The bottom controls are reserved before the expanding tables are packed,
        # so the Review & Apply button remains visible on shorter displays.
        self.progress = ttk.Progressbar(outer, mode="determinate", style="Workshop.Horizontal.TProgressbar")
        self.progress.pack(side="bottom", fill="x", pady=(7, 0))

        assignment_panel = tk.Frame(outer, bg=COLORS["panel"], padx=10, pady=8,
                                    highlightbackground=COLORS["border"], highlightthickness=1)
        assignment_panel.pack(side="bottom", fill="x", pady=(8, 0))
        top = ttk.Frame(assignment_panel, style="Workshop.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="ASSIGNMENT MODE", style="Workshop.Muted.TLabel").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            top, textvariable=self.assignment_mode_var, state="readonly", style="Workshop.TCombobox", width=34,
            values=("Same video for all selected songs", "Cycle selected videos in order", "Random balanced distribution"),
        ).pack(side="left")
        ttk.Checkbutton(top, text="Replace existing BGMOVIE assignments", variable=self.replace_existing_var).pack(side="left", padx=(12, 0))
        bottom = ttk.Frame(assignment_panel, style="Workshop.TFrame")
        bottom.pack(fill="x", pady=(7, 0))
        ttk.Label(
            bottom, textvariable=self.song_detail_var, style="Workshop.Muted.TLabel",
        ).pack(side="left", fill="x", expand=True)
        ttk.Button(
            bottom, text="Review & Apply…", style="Workshop.Accent.TButton",
            command=self._preview_assignments,
        ).pack(side="right", padx=(10, 0))
        ttk.Label(
            assignment_panel,
            text="Long-form source originals are hidden. Two-minute segments are selectable, but may end before a song finishes (YataiDON does not loop them).",
            style="Workshop.Muted.TLabel",
        ).pack(anchor="w", pady=(5, 0))

        heading = ttk.Frame(outer, style="Workshop.TFrame")
        heading.pack(fill="x", pady=(0, 8))
        ttk.Label(heading, text="Video Assignment Workshop", style="Workshop.Title.TLabel").pack(side="left", anchor="w")
        ttk.Button(heading, text="Maximize", style="Workshop.TButton", command=self._maximize_window).pack(side="right")

        paths = tk.Frame(outer, bg=COLORS["panel"], padx=10, pady=8, highlightbackground=COLORS["border"], highlightthickness=1)
        paths.pack(fill="x", pady=(0, 8))
        for label, variable, browse_command in (
            ("YATAIDON SONGS", self.songs_path_var, self._browse_songs),
            ("VIDEO LIBRARY", self.video_root_var, self._browse_videos),
        ):
            row = ttk.Frame(paths, style="Workshop.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, style="Workshop.Muted.TLabel", width=16).pack(side="left")
            ttk.Entry(row, textvariable=variable, style="Workshop.TEntry").pack(side="left", fill="x", expand=True)
            ttk.Button(row, text="Browse…", style="Workshop.TButton", command=browse_command).pack(side="left", padx=(6, 0))
        action_row = ttk.Frame(paths, style="Workshop.TFrame")
        action_row.pack(fill="x", pady=(5, 0))
        self.scan_button = ttk.Button(action_row, text="Scan Songs + Videos", style="Workshop.Accent.TButton", command=self._start_scan)
        self.scan_button.pack(side="left")
        ttk.Button(action_row, text="Open Video Library", style="Workshop.TButton", command=self._open_library).pack(side="left", padx=(6, 0))
        ttk.Label(action_row, textvariable=self.status_var, style="Workshop.Muted.TLabel").pack(side="left", padx=(12, 0), fill="x", expand=True)

        song_filters = ttk.Frame(outer, style="Workshop.TFrame")
        song_filters.pack(fill="x", pady=(0, 3))
        ttk.Label(song_filters, text="Song search", style="Workshop.Muted.TLabel").pack(side="left", padx=(0, 4))
        ttk.Entry(song_filters, textvariable=self.song_search_var, style="Workshop.TEntry", width=27).pack(side="left")
        ttk.Label(song_filters, text="Genre", style="Workshop.Muted.TLabel").pack(side="left", padx=(8, 4))
        self.genre_combo = ttk.Combobox(song_filters, textvariable=self.song_genre_var, state="readonly", style="Workshop.TCombobox", width=27, values=("All genre guesses",))
        self.genre_combo.pack(side="left")
        ttk.Label(song_filters, text="Song status", style="Workshop.Muted.TLabel").pack(side="left", padx=(8, 4))
        ttk.Combobox(song_filters, textvariable=self.song_status_filter_var, state="readonly", style="Workshop.TCombobox", width=15, values=("All songs", "Unassigned", "Assigned", "Missing video")).pack(side="left")

        video_filters = ttk.Frame(outer, style="Workshop.TFrame")
        video_filters.pack(fill="x", pady=(0, 8))
        ttk.Label(video_filters, text="Video search", style="Workshop.Muted.TLabel").pack(side="left", padx=(0, 4))
        ttk.Entry(video_filters, textvariable=self.video_search_var, style="Workshop.TEntry", width=30).pack(side="left")
        ttk.Label(video_filters, text="Collection", style="Workshop.Muted.TLabel").pack(side="left", padx=(8, 4))
        self.video_collection_combo = ttk.Combobox(video_filters, textvariable=self.video_collection_var, state="readonly", style="Workshop.TCombobox", width=24, values=("All collections",))
        self.video_collection_combo.pack(side="left")
        ttk.Label(video_filters, text="Click the checkbox column to add/remove items; Ctrl/Shift also work.", style="Workshop.Muted.TLabel").pack(side="left", padx=(14, 0))

        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        song_panel = tk.Frame(panes, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
        video_panel = tk.Frame(panes, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
        panes.add(song_panel, weight=6)
        panes.add(video_panel, weight=5)

        self._build_song_table(song_panel)
        self._build_video_table(video_panel)

    def _maximize_window(self) -> None:
        """Use the native Windows maximized state while retaining normal restore controls."""
        try:
            self.state("zoomed")
        except tk.TclError:
            # The title-bar maximize control remains available on platforms that
            # don't expose Windows' 'zoomed' state name.
            pass

    def _build_song_table(self, parent: tk.Misc) -> None:
        header = ttk.Frame(parent, style="Workshop.TFrame")
        header.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(header, text="SONGS · SELECT ONE OR MANY", style="Workshop.Muted.TLabel").pack(side="left")
        ttk.Label(header, textvariable=self.song_count_var, style="Workshop.Muted.TLabel").pack(side="right")
        buttons = ttk.Frame(parent, style="Workshop.TFrame")
        buttons.pack(fill="x", padx=8, pady=(0, 5))
        ttk.Button(buttons, text="Select All", style="Workshop.TButton", command=lambda: self._select_all(self.song_tree)).pack(side="left")
        ttk.Button(buttons, text="Select None", style="Workshop.TButton", command=lambda: self._select_none(self.song_tree)).pack(side="left", padx=(5, 0))
        ttk.Label(buttons, text="ARTIST uses TJA ARTIST; SUBTITLE is a labelled fallback", style="Workshop.Muted.TLabel").pack(side="right")

        columns = ("select", "title", "artist", "collection", "genre", "category", "video", "file")
        self.song_tree = ttk.Treeview(parent, columns=columns, show="headings", selectmode="extended", style="Workshop.Treeview")
        headings = {"select": "✓", "title": "TITLE", "artist": "ARTIST / CREDIT", "collection": "COLLECTION", "genre": "GENRE GUESS", "category": "TAIKO CATEGORY", "video": "BGMOVIE", "file": "TJA FILE"}
        widths = {"select": 38, "title": 175, "artist": 125, "collection": 115, "genre": 165, "category": 120, "video": 82, "file": 185}
        for column in columns:
            if column == "select":
                self.song_tree.heading(column, text=headings[column], anchor="center")
            else:
                self.song_tree.heading(column, text=headings[column], anchor="w", command=lambda c=column: self._sort_songs(c))
            self.song_tree.column(column, width=widths[column], minwidth=(38 if column == "select" else 55), anchor=("center" if column == "select" else "w"), stretch=(column in ("title", "genre", "file")))
        self.song_tree.tag_configure("assigned", foreground=COLORS["success"])
        self.song_tree.tag_configure("unassigned", foreground=COLORS["warning"])
        self.song_tree.tag_configure("missing", foreground=COLORS["error"])
        self.song_tree.tag_configure("read_error", foreground=COLORS["error"])
        yscroll = ttk.Scrollbar(parent, orient="vertical", command=self.song_tree.yview)
        xscroll = ttk.Scrollbar(parent, orient="horizontal", command=self.song_tree.xview)
        self.song_tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.song_tree.pack(side="top", fill="both", expand=True, padx=(8, 0))
        yscroll.place(relx=1.0, rely=0.14, relheight=0.75, anchor="ne")
        xscroll.pack(fill="x", padx=8, pady=(0, 5))
        self.song_tree.bind("<<TreeviewSelect>>", self._show_song_details)
        self.song_tree.bind("<Button-1>", lambda event: self._handle_check_click(event, self.song_tree))
        self.song_tree.bind("<ButtonRelease-1>", lambda event: self._record_selection_anchor(event, self.song_tree), add="+")

    def _build_video_table(self, parent: tk.Misc) -> None:
        header = ttk.Frame(parent, style="Workshop.TFrame")
        header.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(header, text="BACKGROUND VIDEOS · SELECT ONE OR MANY", style="Workshop.Muted.TLabel").pack(side="left")
        ttk.Label(header, textvariable=self.video_count_var, style="Workshop.Muted.TLabel").pack(side="right")
        buttons = ttk.Frame(parent, style="Workshop.TFrame")
        buttons.pack(fill="x", padx=8, pady=(0, 5))
        ttk.Button(buttons, text="Select All", style="Workshop.TButton", command=lambda: self._select_all(self.video_tree)).pack(side="left")
        ttk.Button(buttons, text="Select None", style="Workshop.TButton", command=lambda: self._select_none(self.video_tree)).pack(side="left", padx=(5, 0))
        ttk.Label(buttons, text="Thumbnails · sort by clicking headers", style="Workshop.Muted.TLabel").pack(side="right")

        columns = ("select", "display_name", "collection", "type", "duration", "size", "tags")
        self.video_tree = ttk.Treeview(parent, columns=columns, show="tree headings", selectmode="extended", style="Workshop.VideoTreeview")
        self.video_tree.heading("#0", text="PREVIEW", anchor="w")
        self.video_tree.column("#0", width=104, minwidth=104, stretch=False, anchor="center")
        headings = {"select": "✓", "display_name": "DISPLAY NAME", "collection": "COLLECTION", "type": "TYPE", "duration": "DURATION", "size": "SIZE", "tags": "TAGS"}
        widths = {"select": 38, "display_name": 145, "collection": 115, "type": 90, "duration": 72, "size": 78, "tags": 130}
        for column in columns:
            if column == "select":
                self.video_tree.heading(column, text=headings[column], anchor="center")
            else:
                self.video_tree.heading(column, text=headings[column], anchor="w", command=lambda c=column: self._sort_videos(c))
            self.video_tree.column(column, width=widths[column], minwidth=(38 if column == "select" else 55), anchor=("center" if column == "select" else "w"), stretch=(column in ("display_name", "tags")))
        yscroll = ttk.Scrollbar(parent, orient="vertical", command=self.video_tree.yview)
        xscroll = ttk.Scrollbar(parent, orient="horizontal", command=self.video_tree.xview)
        self.video_tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.video_tree.pack(side="top", fill="both", expand=True, padx=(8, 0))
        yscroll.place(relx=1.0, rely=0.14, relheight=0.62, anchor="ne")
        xscroll.pack(fill="x", padx=8, pady=(0, 4))
        self.video_tree.bind("<<TreeviewSelect>>", self._show_video_details)
        self.video_tree.bind("<Button-1>", lambda event: self._handle_check_click(event, self.video_tree))
        self.video_tree.bind("<ButtonRelease-1>", lambda event: self._record_selection_anchor(event, self.video_tree), add="+")

        preview_area = tk.Frame(parent, bg=COLORS["panel_alt"], padx=8, pady=5)
        preview_area.pack(fill="x", padx=8, pady=(0, 5))
        self.video_preview_label = tk.Label(preview_area, text="Select a video to preview", bg=COLORS["panel_alt"], fg=COLORS["muted"], font=("Segoe UI", 9))
        self.video_preview_label.pack(anchor="center")
        tk.Label(parent, textvariable=self.video_detail_var, bg=COLORS["panel"], fg=COLORS["text"], justify="left", anchor="w", wraplength=570, font=("Consolas", 8)).pack(fill="x", padx=10, pady=(0, 5))
        action_row = ttk.Frame(parent, style="Workshop.TFrame")
        action_row.pack(fill="x", padx=8, pady=(0, 7))
        ttk.Button(action_row, text="Open Selected Video", style="Workshop.TButton", command=self._open_selected_video).pack(side="left")
        ttk.Button(action_row, text="Make Missing Thumbnail", style="Workshop.TButton", command=self._make_selected_thumbnail).pack(side="left", padx=(5, 0))

    def _browse_songs(self) -> None:
        selected = filedialog.askdirectory(parent=self, title="Select YataiDON Songs folder")
        if selected:
            self.songs_path_var.set(selected)

    def _browse_videos(self) -> None:
        selected = filedialog.askdirectory(parent=self, title="Select VideoLibrary folder")
        if selected:
            self.video_root_var.set(selected)

    def _open_library(self) -> None:
        VideoLibraryWindow(self, self.video_root_var.get())

    def _start_scan(self) -> None:
        if self.worker_running:
            return
        songs_root = Path(self.songs_path_var.get()).expanduser()
        videos_root = Path(self.video_root_var.get()).expanduser()
        if not songs_root.is_dir():
            messagebox.showerror("Songs folder not found", str(songs_root), parent=self)
            return
        if not videos_root.is_dir():
            messagebox.showerror("Video library not found", str(videos_root), parent=self)
            return
        self.worker_running = True
        self.scan_button.configure(state="disabled", text="Scanning…")
        self.progress.configure(mode="indeterminate")
        self.progress.start(10)
        self.status_var.set("Scanning TJA headers…")
        threading.Thread(target=self._scan_worker, args=(songs_root, videos_root), daemon=True).start()
        self.after(100, self._poll_worker)

    def _scan_worker(self, songs_root: Path, videos_root: Path) -> None:
        try:
            songs = scan_song_library(songs_root)
            self.worker_queue.put(("scan_stage", "Reading artist credits from TJA headers…"))
            artist_info = {record.tja_path: _artist_credit_from_tja(record) for record in songs}
            self.worker_queue.put(("scan_stage", "Scanning video library metadata…"))
            videos = VideoLibraryIndex(videos_root).scan(
                progress=lambda done, total, name: self.worker_queue.put(("video_progress", done, total, name))
            )
            self.worker_queue.put(("scan_done", songs, videos, None, artist_info))
        except Exception as exc:
            self.worker_queue.put(("scan_done", [], [], str(exc), {}))

    def _poll_worker(self) -> None:
        try:
            while True:
                message = self.worker_queue.get_nowait()
                kind = message[0]
                if kind == "scan_stage":
                    self.status_var.set(message[1])
                elif kind == "video_progress":
                    _, done, total, name = message
                    self.status_var.set(f"Indexing videos {done:,}/{total:,}: {name}")
                elif kind == "scan_done":
                    _, songs, videos, error, artist_info = message
                    self.worker_running = False
                    self.progress.stop()
                    self.progress.configure(mode="determinate", value=0)
                    self.scan_button.configure(state="normal", text="Scan Songs + Videos")
                    if error:
                        messagebox.showerror("Workshop scan failed", error, parent=self)
                        self.status_var.set("Scan failed")
                    else:
                        self.songs = songs
                        self.artist_info = artist_info
                        self.all_video_records = videos
                        self.videos = [v for v in videos if is_assignable_asset(v)]
                        genres = sorted({r.music_genre_guess for r in songs if r.music_genre_guess}, key=str.casefold)
                        self.genre_combo.configure(values=("All genre guesses", "[Unknown]", *genres))
                        collections = sorted({v.collection for v in self.videos}, key=str.casefold)
                        self.video_collection_combo.configure(values=("All collections", *collections))
                        self.song_genre_var.set("All genre guesses")
                        self.video_collection_var.set("All collections")
                        self._apply_song_filters()
                        self._apply_video_filters()
                        assigned = sum(r.video_status == "assigned" for r in songs)
                        missing = sum(r.video_status == "missing" for r in songs)
                        source_count = sum(1 for video in videos if video.asset_type == "Long-form source")
                        segment_count = sum(1 for video in self.videos if video.asset_type == "Segment")
                        self.status_var.set(
                            f"Loaded {len(songs):,} songs · {len(self.videos):,} selectable videos "
                            f"({segment_count:,} two-minute segments) · {source_count:,} long-form source(s) hidden · "
                            f"{assigned:,} already assigned · {missing:,} broken paths."
                        )
                elif kind == "thumb_done":
                    _, path, error, relative = message
                    self.worker_running = False
                    if error:
                        messagebox.showerror("Thumbnail failed", error, parent=self)
                    else:
                        self.all_video_records = [VideoAsset(**{**v.__dict__, "thumbnail_path": path}) if v.relative_path == relative else v for v in self.all_video_records]
                        self.videos = [v for v in self.all_video_records if is_assignable_asset(v)]
                        self._apply_video_filters()
                        self.status_var.set("Thumbnail generated.")
                    self.progress.configure(value=0)
                elif kind == "apply_progress":
                    _, index, total, name = message
                    self.progress.configure(mode="determinate", maximum=max(1, total), value=index)
                    self.status_var.set(f"Writing BGMOVIE headers {index:,}/{total:,}: {name}")
                elif kind == "apply_done":
                    _, results, errors, preserved, unchanged = message
                    self.worker_running = False
                    self.progress.configure(value=0)
                    updated = [r for r in results if r.status == "updated"]
                    lines = [
                        f"Updated and backed up: {len(updated)}",
                        f"Preserved existing assignments: {len(preserved)}",
                        f"Already correct / unchanged: {len(unchanged)}",
                        f"Failed or skipped: {len(errors)}",
                        "",
                    ]
                    if updated:
                        lines.append("BACKUPS CREATED")
                        lines.extend(f"{r.path}\n    {r.backup_path}" for r in updated)
                    if preserved:
                        lines.extend(["", "EXISTING ASSIGNMENTS PRESERVED"])
                        lines.extend(f"{path}: {reason}" for path, reason in preserved[:50])
                    if errors:
                        lines.extend(["", "FAILED / SKIPPED"])
                        lines.extend(f"{path}: {reason}" for path, reason in errors[:100])
                    messagebox.showinfo(
                        "Video assignment complete",
                        f"Updated {len(updated)} TJA file(s). Each one has a byte-exact .bak backup.\n\n"
                        f"Preserved: {len(preserved)} · Already correct: {len(unchanged)} · Failed: {len(errors)}\n\n"
                        "The song catalog will now refresh.",
                        parent=self,
                    )
                    self.status_var.set(f"Assignment finished: {len(updated)} updated · {len(preserved)} preserved · {len(errors)} failed.")
                    self._start_scan()
        except queue.Empty:
            pass
        if self.worker_running:
            self.after(100, self._poll_worker)

    def _song_sort_key(self, record: SongRecord, column: str):
        if column == "title": return record.title.casefold()
        if column == "artist": return self.artist_info.get(record.tja_path, (record.artist, ""))[0].casefold()
        if column == "collection": return record.collection.casefold()
        if column == "genre": return record.music_genre_guess.casefold()
        if column == "category": return record.taiko_category.casefold()
        if column == "video": return record.video_status
        if column == "file": return record.relative_path.casefold()
        return record.title.casefold()

    def _sort_songs(self, column: str) -> None:
        if self.sort_song_column == column:
            self.sort_song_reverse = not self.sort_song_reverse
        else:
            self.sort_song_column, self.sort_song_reverse = column, False
        selected = {self.song_records_by_iid[iid].tja_path for iid in self.song_tree.selection() if iid in self.song_records_by_iid}
        self._apply_song_filters()
        ids = [iid for iid, r in self.song_records_by_iid.items() if r.tja_path in selected]
        if ids: self.song_tree.selection_set(*ids)

    def _apply_song_filters(self) -> None:
        if not hasattr(self, "song_tree"):
            return
        selected_paths = {self.song_records_by_iid[iid].tja_path for iid in self.song_tree.selection() if iid in self.song_records_by_iid}
        query = self.song_search_var.get().strip().casefold()
        genre = self.song_genre_var.get()
        status = self.song_status_filter_var.get()
        records = []
        for record in self.songs:
            if genre == "[Unknown]" and record.music_genre_guess != "Unknown / Unclassified":
                continue
            if genre not in ("All genre guesses", "[Unknown]") and record.music_genre_guess != genre:
                continue
            if status == "Unassigned" and record.video_status != "unassigned": continue
            if status == "Assigned" and record.video_status != "assigned": continue
            if status == "Missing video" and record.video_status != "missing": continue
            artist = self.artist_info.get(record.tja_path, (record.artist, ""))[0]
            searchable = " ".join((record.title, artist, record.collection, record.taiko_category, record.music_genre_guess, record.declared_genre, record.relative_path, record.bgmovie_reference)).casefold()
            if query and query not in searchable: continue
            records.append(record)
        records.sort(key=lambda r: self._song_sort_key(r, self.sort_song_column), reverse=self.sort_song_reverse)
        self.song_tree.delete(*self.song_tree.get_children())
        self.song_records_by_iid.clear()
        for i, record in enumerate(records):
            iid = str(i)
            tag = "read_error" if record.error else record.video_status
            artist, _artist_source = self.artist_info.get(record.tja_path, (record.artist, ""))
            self.song_tree.insert("", "end", iid=iid, values=("☐", record.title, artist, record.collection, record.music_genre_guess, record.taiko_category, record.video_status.upper(), record.relative_path), tags=(tag,))
            self.song_records_by_iid[iid] = record
        matches = [iid for iid, r in self.song_records_by_iid.items() if r.tja_path in selected_paths]
        if matches: self.song_tree.selection_set(*matches)
        self._update_selection_counts()

    def _video_sort_key(self, asset: VideoAsset, column: str):
        if column == "display_name": return _asset_title(asset).casefold()
        if column == "collection": return asset.collection.casefold()
        if column == "type": return asset.asset_type.casefold()
        if column == "duration": return asset.duration_seconds if asset.duration_seconds is not None else -1
        if column == "size": return asset.size_bytes
        if column == "tags": return ", ".join(asset.tags).casefold()
        return _asset_title(asset).casefold()

    def _sort_videos(self, column: str) -> None:
        if self.sort_video_column == column:
            self.sort_video_reverse = not self.sort_video_reverse
        else:
            self.sort_video_column, self.sort_video_reverse = column, False
        selected_paths = {self.video_records_by_iid[iid].relative_path for iid in self.video_tree.selection() if iid in self.video_records_by_iid}
        self._apply_video_filters()
        ids = [iid for iid, r in self.video_records_by_iid.items() if r.relative_path in selected_paths]
        if ids: self.video_tree.selection_set(*ids)

    def _apply_video_filters(self) -> None:
        if not hasattr(self, "video_tree"):
            return
        selected_paths = {self.video_records_by_iid[iid].relative_path for iid in self.video_tree.selection() if iid in self.video_records_by_iid}
        query = self.video_search_var.get().strip().casefold()
        collection = self.video_collection_var.get()
        records = []
        for asset in self.videos:
            if collection != "All collections" and asset.collection != collection:
                continue
            searchable = " ".join((_asset_title(asset), asset.path.name, asset.collection, asset.relative_path, asset.codec, *asset.tags)).casefold()
            if query and query not in searchable:
                continue
            records.append(asset)
        records.sort(key=lambda a: self._video_sort_key(a, self.sort_video_column), reverse=self.sort_video_reverse)
        self.video_tree.delete(*self.video_tree.get_children())
        self.video_records_by_iid.clear()
        for i, asset in enumerate(records):
            iid = str(i)
            image = self._thumbnail_for_row(asset)
            values = ("☐", _asset_title(asset), asset.collection, asset.asset_type, format_duration(asset.duration_seconds), format_size(asset.size_bytes), ", ".join(asset.tags))
            if image is None:
                self.video_tree.insert("", "end", iid=iid, text="", values=values)
            else:
                self.video_tree.insert("", "end", iid=iid, text="", image=image, values=values)
            self.video_records_by_iid[iid] = asset
        matches = [iid for iid, a in self.video_records_by_iid.items() if a.relative_path in selected_paths]
        if matches: self.video_tree.selection_set(*matches)
        self._update_selection_counts()

    def _thumbnail_for_row(self, asset: VideoAsset) -> tk.PhotoImage | None:
        key = asset.relative_path
        if key in self.thumbnail_images:
            return self.thumbnail_images[key]
        if not asset.thumbnail_path or not asset.thumbnail_path.is_file():
            return None
        try:
            source = tk.PhotoImage(file=str(asset.thumbnail_path))
            scale_x = max(1, round(source.width() / 96))
            scale_y = max(1, round(source.height() / 54))
            image = source.subsample(scale_x, scale_y)
            self.thumbnail_images[key] = image
            return image
        except tk.TclError:
            return None

    def _selected_songs(self) -> list[SongRecord]:
        return _ordered_selected(self.song_tree, self.song_records_by_iid)

    def _selected_videos(self) -> list[VideoAsset]:
        return _ordered_selected(self.video_tree, self.video_records_by_iid)

    def _sync_checkmarks(self, tree: ttk.Treeview) -> None:
        """Keep a visible checkbox glyph beside every selected/unselected row."""
        selected = set(tree.selection())
        for iid in tree.get_children():
            values = list(tree.item(iid, "values"))
            if values:
                marker = "☑" if iid in selected else "☐"
                if values[0] != marker:
                    values[0] = marker
                    tree.item(iid, values=values)

    def _update_selection_counts(self) -> None:
        self._sync_checkmarks(self.song_tree)
        self._sync_checkmarks(self.video_tree)
        self.song_count_var.set(f"{len(self.song_tree.get_children()):,} shown · {len(self.song_tree.selection()):,} selected")
        self.video_count_var.set(f"{len(self.video_tree.get_children()):,} shown · {len(self.video_tree.selection()):,} selected")

    def _handle_check_click(self, event: tk.Event, tree: ttk.Treeview) -> str | None:
        """Checkbox click toggles one row; Shift-checkbox selects a contiguous range."""
        if tree.identify_column(event.x) != "#1":
            return None
        iid = tree.identify_row(event.y)
        if not iid:
            return "break"
        children = list(tree.get_children())
        selected = set(tree.selection())
        anchor = self.selection_anchors.get(str(tree))
        is_shift = bool(event.state & 0x0001)
        is_ctrl = bool(event.state & 0x0004)
        if is_shift and anchor in children:
            low, high = sorted((children.index(anchor), children.index(iid)))
            range_items = children[low:high + 1]
            if is_ctrl:
                tree.selection_add(*range_items)
            else:
                tree.selection_set(*range_items)
        else:
            if iid in selected:
                tree.selection_remove(iid)
            else:
                tree.selection_add(iid)
            self.selection_anchors[str(tree)] = iid
        self._update_selection_counts()
        return "break"

    def _record_selection_anchor(self, event: tk.Event, tree: ttk.Treeview) -> None:
        if tree.identify_column(event.x) == "#1":
            return
        iid = tree.identify_row(event.y)
        if iid:
            self.selection_anchors[str(tree)] = iid

    def _select_all(self, tree: ttk.Treeview) -> None:
        children = tree.get_children()
        if children:
            tree.selection_set(*children)
            self.selection_anchors[str(tree)] = children[0]
        self._update_selection_counts()

    def _select_none(self, tree: ttk.Treeview) -> None:
        selected = tree.selection()
        if selected:
            tree.selection_remove(*selected)
        self.selection_anchors.pop(str(tree), None)
        self._update_selection_counts()

    def _show_song_details(self, _event: tk.Event | None = None) -> None:
        selected = self._selected_songs()
        if not selected:
            self.song_detail_var.set("Select songs to assign backgrounds.")
        elif len(selected) == 1:
            record = selected[0]
            artist, artist_source = self.artist_info.get(record.tja_path, (record.artist, "Not listed"))
            artist_text = artist or "Not listed"
            self.song_detail_var.set(
                f"{record.title} · {artist_text} [{artist_source}] · {record.music_genre_guess} · "
                f"BGMOVIE: {record.video_status} ({record.bgmovie_reference or 'not set'})"
            )
        else:
            self.song_detail_var.set(f"{len(selected):,} songs selected · {sum(bool(r.bgmovie_reference) for r in selected):,} already have BGMOVIE headers")
        self._update_selection_counts()

    def _show_video_details(self, _event: tk.Event | None = None) -> None:
        selected = self._selected_videos()
        if not selected:
            self.preview_image = None
            self.video_preview_label.configure(image="", text="Select a video to preview")
            self.video_detail_var.set("Select a video to inspect it.")
            self._update_selection_counts()
            return
        asset = selected[0]
        details = [
            f"DISPLAY: {_asset_title(asset)}",
            f"SOURCE:  {asset.path.name}",
            f"LENGTH:  {format_duration(asset.duration_seconds)} · {asset.resolution} · {asset.fps or '?'} FPS · {asset.codec or '?'}",
            f"TYPE:    {asset.asset_type}",
            f"TAGS:    {', '.join(asset.tags) or '—'}",
            f"SELECTED: {len(selected)} video(s)",
            f"PATH:    {asset.relative_path}",
        ]
        self.video_detail_var.set("\n".join(details))
        if asset.thumbnail_path and asset.thumbnail_path.is_file():
            try:
                self.preview_image = tk.PhotoImage(file=str(asset.thumbnail_path))
                self.video_preview_label.configure(image=self.preview_image, text="")
            except tk.TclError:
                self.preview_image = None
                self.video_preview_label.configure(image="", text="Thumbnail could not be loaded")
        else:
            self.preview_image = None
            self.video_preview_label.configure(image="", text="No thumbnail yet — use Make Missing Thumbnail")
        self._update_selection_counts()

    def _open_selected_video(self) -> None:
        selected = self._selected_videos()
        if not selected:
            return
        path = selected[0].path
        try:
            if sys.platform == "win32": os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin": subprocess.Popen(["open", str(path)])
            else: subprocess.Popen(["xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror("Could not open video", str(exc), parent=self)

    def _make_selected_thumbnail(self) -> None:
        selected = self._selected_videos()
        if not selected or self.worker_running:
            return
        asset = selected[0]
        self.worker_running = True
        root = Path(self.video_root_var.get()).expanduser()
        threading.Thread(target=self._thumbnail_worker, args=(asset, root), daemon=True).start()
        self.after(100, self._poll_worker)
        self.status_var.set(f"Generating thumbnail for {_asset_title(asset)}…")

    def _thumbnail_worker(self, asset: VideoAsset, root: Path) -> None:
        try:
            path = make_thumbnail(root, asset.relative_path, asset.duration_seconds)
            self.worker_queue.put(("thumb_done", path, None, asset.relative_path))
        except Exception as exc:
            self.worker_queue.put(("thumb_done", None, str(exc), asset.relative_path))

    def _preview_assignments(self) -> None:
        songs = self._selected_songs()
        videos = self._selected_videos()
        if not songs:
            messagebox.showinfo("No songs selected", "Select at least one song on the left.", parent=self)
            return
        if not videos:
            messagebox.showinfo("No videos selected", "Select at least one eligible background video on the right.", parent=self)
            return
        mode = self.assignment_mode_var.get()
        if mode == "Same video for all selected songs" and len(videos) != 1:
            messagebox.showinfo("Choose one video", "For this mode, select exactly one video. Use Cycle or Random to distribute several videos.", parent=self)
            return

        try:
            assignments = distribute_videos_to_songs(len(songs), videos, mode)
        except VideoAssignmentError as exc:
            messagebox.showinfo("Invalid assignment selection", str(exc), parent=self)
            return

        plans: list[BGMoviePlan] = []
        preserved: list[tuple[Path, str]] = []
        unchanged: list[tuple[Path, str]] = []
        errors: list[tuple[Path, str]] = []
        for song, asset in zip(songs, assignments):
            try:
                reference = relative_video_reference(song.tja_path, asset.path)
                plan = plan_bgmovie_update(song.tja_path, reference, replace_existing=self.replace_existing_var.get())
                if plan.changed:
                    plans.append(plan)
                elif "preserved" in plan.reason.casefold():
                    preserved.append((song.tja_path, plan.reason))
                else:
                    unchanged.append((song.tja_path, plan.reason or "No change needed."))
            except (VideoAssignmentError, OSError) as exc:
                errors.append((song.tja_path, str(exc)))

        details = [
            f"Songs selected: {len(songs):,}",
            f"Videos selected: {len(videos):,}",
            f"Assignment mode: {mode}",
            f"Replace existing BGMOVIE: {'YES' if self.replace_existing_var.get() else 'NO'}",
            "",
            f"TJA files to modify: {len(plans):,}",
            f"Existing assignments preserved: {len(preserved):,}",
            f"Already correct / unchanged: {len(unchanged):,}",
            f"Failed / unsafe: {len(errors):,}",
            f"Backups to create: {len(plans):,}",
            "",
            "Nothing has been written yet. Each modified TJA will first receive a byte-exact .bak backup.",
            "Existing .bak files are never overwritten; numbered backups are created instead.",
            "",
            "ASSIGNMENT PREVIEW",
            "------------------",
        ]
        for plan in plans[:100]:
            previous = ", ".join(plan.current_values) if plan.current_values else "[none]"
            details.append(f"{plan.path}\n  BGMOVIE: {previous}\n  -> {plan.target_value}")
        if len(plans) > 100:
            details.append(f"...and {len(plans) - 100:,} more planned updates.")
        if preserved:
            details.extend(["", "PRESERVED EXISTING ASSIGNMENTS"])
            details.extend(f"{p}: {reason}" for p, reason in preserved[:50])
            if len(preserved) > 50: details.append(f"...and {len(preserved)-50:,} more.")
        if unchanged:
            details.extend(["", "ALREADY CORRECT / UNCHANGED"])
            details.extend(f"{p}: {reason}" for p, reason in unchanged[:30])
            if len(unchanged) > 30: details.append(f"...and {len(unchanged)-30:,} more.")
        if errors:
            details.extend(["", "FAILED / UNSAFE FILES — NOT MODIFIED"])
            details.extend(f"{p}: {reason}" for p, reason in errors[:50])
            if len(errors) > 50: details.append(f"...and {len(errors)-50:,} more.")

        confirmed = self._show_review_dialog(details, len(plans))
        if not confirmed or not plans:
            return
        if self.worker_running:
            messagebox.showinfo("Busy", "Another workshop task is still running.", parent=self)
            return
        self.worker_running = True
        self.progress.configure(mode="determinate", maximum=max(1, len(plans)), value=0)
        threading.Thread(target=self._apply_worker, args=(plans, preserved, unchanged, errors), daemon=True).start()
        self.after(100, self._poll_worker)

    def _show_review_dialog(self, details: list[str], planned_count: int) -> bool:
        dialog = tk.Toplevel(self)
        dialog.title("Review BGMOVIE changes")
        dialog.configure(bg=COLORS["background"])
        dialog.geometry("900x680")
        dialog.minsize(700, 450)
        dialog.transient(self)
        dialog.grab_set()
        result = {"confirmed": False}
        body = tk.Frame(dialog, bg=COLORS["background"], padx=16, pady=14)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="Review before changing TJA files", bg=COLORS["background"], fg=COLORS["text"], font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(body, text=f"{planned_count:,} file(s) will be modified. Nothing has been changed yet.", bg=COLORS["background"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 10))
        frame = tk.Frame(body, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, wrap="none", bg=COLORS["panel"], fg=COLORS["text"], insertbackground=COLORS["text"], relief="flat", font=("Consolas", 9), padx=10, pady=9)
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        text.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        text.insert("1.0", "\n".join(details))
        text.configure(state="disabled")
        buttons = tk.Frame(body, bg=COLORS["background"])
        buttons.pack(fill="x", pady=(10, 0))
        def close() -> None:
            dialog.destroy()
        def apply() -> None:
            result["confirmed"] = True
            dialog.destroy()
        tk.Button(buttons, text="Cancel", command=close, bg=COLORS["panel_alt"], fg=COLORS["text"], relief="flat", padx=16, pady=8).pack(side="right")
        apply_button = tk.Button(buttons, text=f"Apply {planned_count:,} changes", command=apply, state=("normal" if planned_count else "disabled"), bg=COLORS["accent"], fg="#101010", relief="flat", padx=16, pady=8)
        apply_button.pack(side="right", padx=(0, 7))
        dialog.protocol("WM_DELETE_WINDOW", close)
        self.wait_window(dialog)
        return result["confirmed"]

    def _apply_worker(self, plans: list[BGMoviePlan], preserved: list, unchanged: list, errors: list) -> None:
        results: list[BGMovieApplyResult] = []
        failures = list(errors)
        for index, plan in enumerate(plans, start=1):
            try:
                results.append(apply_bgmovie_update(plan))
            except VideoAssignmentError as exc:
                failures.append((plan.path, str(exc)))
            self.worker_queue.put(("apply_progress", index, len(plans), plan.path.name))
        self.worker_queue.put(("apply_done", results, failures, preserved, unchanged))

    def _select_song_from_current(self) -> SongRecord | None:
        selected = self._selected_songs()
        return selected[0] if selected else None


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    window = VideoAssignmentWindow(root, standalone=True)
    window.protocol("WM_DELETE_WINDOW", root.destroy)
    window.after(100, window.lift)
    root.mainloop()
