"""TJAScener — a small dark-mode utility for managing TJA SCENEPRESET headers."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from scene_presets import (
    CHOOSE_PRESET_LABEL,
    REMOVE_PRESET_LABEL,
    SCENE_PRESETS,
    scene_choice_labels,
    scene_code_from_label,
)
from tja_processor import (
    ApplyResult,
    TJAProcessingError,
    apply_tja_update,
    discover_tja_files,
    inspect_tja_file,
    plan_tja_update,
)
import random

from multi_tool import MultiToolDialog
from video_assignment_window import VideoAssignmentWindow

# Near-black surfaces with light grey text, as requested.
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
    "accent_hover": "#a9c0ff",
    "selected": "#293b59",
    "success": "#a8d5b5",
    "warning": "#e5c58d",
    "error": "#e6a0a0",
}


class DarkDialog(tk.Toplevel):
    """Small, consistently themed modal dialog."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        heading: str,
        message: str,
        *,
        confirm_label: str | None = None,
        cancel_label: str = "Close",
        details: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.result = False
        self.title(title)
        self.configure(bg=COLORS["background"])
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        outer = tk.Frame(self, bg=COLORS["background"], padx=22, pady=20)
        outer.pack(fill="both", expand=True)

        tk.Label(
            outer, text=heading, bg=COLORS["background"], fg=COLORS["text"],
            font=("Segoe UI", 15, "bold"), anchor="w", justify="left", wraplength=620,
        ).pack(fill="x", pady=(0, 9))
        tk.Label(
            outer, text=message, bg=COLORS["background"], fg=COLORS["muted"],
            font=("Segoe UI", 10), anchor="w", justify="left", wraplength=620,
        ).pack(fill="x", pady=(0, 12))

        if details:
            detail_box = tk.Frame(outer, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1)
            detail_box.pack(fill="both", expand=True, pady=(0, 14))
            detail_text = tk.Text(
                detail_box, height=12, wrap="word", bg=COLORS["panel"], fg=COLORS["muted"],
                insertbackground=COLORS["text"], relief="flat", padx=10, pady=9,
                font=("Consolas", 9),
            )
            detail_scroll = ttk.Scrollbar(detail_box, orient="vertical", command=detail_text.yview)
            detail_text.configure(yscrollcommand=detail_scroll.set)
            detail_text.pack(side="left", fill="both", expand=True)
            detail_scroll.pack(side="right", fill="y")
            detail_text.insert("1.0", details)
            detail_text.configure(state="disabled")

        button_row = tk.Frame(outer, bg=COLORS["background"])
        button_row.pack(fill="x")
        tk.Button(
            button_row, text=cancel_label, command=self._cancel,
            bg=COLORS["panel_alt"], fg=COLORS["text"], activebackground=COLORS["border"],
            activeforeground=COLORS["text"], relief="flat", bd=0, padx=18, pady=9,
            font=("Segoe UI", 9, "bold"), cursor="hand2",
        ).pack(side="right", padx=(8, 0))
        if confirm_label:
            tk.Button(
                button_row, text=confirm_label, command=self._confirm,
                bg=COLORS["accent"], fg="#101010", activebackground=COLORS["accent_hover"],
                activeforeground="#101010", relief="flat", bd=0, padx=18, pady=9,
                font=("Segoe UI", 9, "bold"), cursor="hand2",
            ).pack(side="right")

        self.bind("<Escape>", lambda _event: self._cancel())
        self.bind("<Return>", lambda _event: self._confirm() if confirm_label else self._cancel())
        self.update_idletasks()
        self._center(parent)
        self.wait_window(self)

    def _center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        width = max(430, self.winfo_reqwidth())
        height = max(210, self.winfo_reqheight())
        parent_x = parent.winfo_rootx()
        parent_y = parent.winfo_rooty()
        parent_w = max(parent.winfo_width(), 800)
        parent_h = max(parent.winfo_height(), 600)
        x = parent_x + (parent_w - width) // 2
        y = parent_y + (parent_h - height) // 2
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    def _confirm(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.result = False
        self.destroy()


class TJAScenerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("TJAScener")
        self.root.configure(bg=COLORS["background"])
        self.root.geometry("1120x760")
        self.root.minsize(900, 650)

        self.target_path: Path | None = None
        self.paths_by_iid: dict[str, Path] = {}
        self._next_iid = 0
        self._updating_checks = False
        self._selection_anchor: str | None = None

        self.path_var = tk.StringVar(value="No file or folder selected")
        self.count_var = tk.StringVar(value="No TJA files loaded")
        self.scene_var = tk.StringVar(value=CHOOSE_PRESET_LABEL)
        self.status_var = tk.StringVar(value="Choose a TJA file or a folder to begin.")

        self._configure_style()
        self._build_ui()
        self.root.bind_all("<Control-a>", self._select_all_shortcut)
        self.root.bind_all("<Control-A>", self._select_all_shortcut)

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("TFrame", background=COLORS["background"])
        style.configure("Panel.TFrame", background=COLORS["panel"])
        style.configure("TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=COLORS["background"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=COLORS["background"], foreground=COLORS["text"], font=("Segoe UI", 21, "bold"))
        style.configure("Section.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI", 10, "bold"))
        style.configure(
            "TButton", background=COLORS["panel_alt"], foreground=COLORS["text"],
            bordercolor=COLORS["border"], padding=(12, 8), font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TButton",
            background=[("active", COLORS["border"]), ("disabled", COLORS["panel"])],
            foreground=[("disabled", COLORS["subtle"])],
        )
        style.configure(
            "Accent.TButton", background=COLORS["accent"], foreground="#101010",
            bordercolor=COLORS["accent"], padding=(14, 9), font=("Segoe UI", 9, "bold"),
        )
        style.map("Accent.TButton", background=[("active", COLORS["accent_hover"])], foreground=[("active", "#101010")])
        style.configure(
            "Treeview", background=COLORS["panel"], fieldbackground=COLORS["panel"],
            foreground=COLORS["text"], rowheight=30, borderwidth=0,
            font=("Segoe UI", 9),
        )
        style.map(
            "Treeview",
            background=[("selected", COLORS["selected"])],
            foreground=[("selected", COLORS["text"])],
        )
        style.configure(
            "Treeview.Heading", background=COLORS["panel_alt"], foreground=COLORS["muted"],
            relief="flat", padding=(8, 8), font=("Segoe UI", 8, "bold"),
        )
        style.map("Treeview.Heading", background=[("active", COLORS["border"])])
        style.configure(
            "TCombobox", fieldbackground=COLORS["input"], background=COLORS["panel_alt"],
            foreground=COLORS["text"], arrowcolor=COLORS["text"], padding=8,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", COLORS["input"])],
            foreground=[("readonly", COLORS["text"])],
            selectbackground=[("readonly", COLORS["selected"])],
            selectforeground=[("readonly", COLORS["text"])],
        )
        style.configure("TProgressbar", troughcolor=COLORS["panel_alt"], background=COLORS["accent"], bordercolor=COLORS["panel_alt"])

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=(22, 18, 22, 14))
        outer.pack(fill="both", expand=True)

        heading = ttk.Frame(outer)
        heading.pack(fill="x", pady=(0, 17))
        ttk.Label(heading, text="TJAScener", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            heading,
            text="Manage OpenTaiko SCENEPRESET metadata across individual charts or entire song folders.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(3, 0))

        target_panel = self._panel(outer)
        target_panel.pack(fill="x", pady=(0, 12))
        ttk.Label(target_panel, text="1  ·  SELECT FILES", style="Section.TLabel").pack(anchor="w", padx=14, pady=(12, 9))

        button_row = ttk.Frame(target_panel)
        button_row.pack(fill="x", padx=14)
        ttk.Button(button_row, text="Browse for TJA file…", command=self._browse_file).pack(side="left")
        ttk.Button(button_row, text="Browse for folder…", command=self._browse_folder).pack(side="left", padx=(8, 0))
        ttk.Button(button_row, text="Refresh scan", command=self._refresh_scan).pack(side="left", padx=(8, 0))

        path_row = ttk.Frame(target_panel)
        path_row.pack(fill="x", padx=14, pady=(10, 12))
        tk.Entry(
            path_row, textvariable=self.path_var, state="readonly",
            readonlybackground=COLORS["input"], fg=COLORS["muted"],
            insertbackground=COLORS["text"], relief="flat", bd=0,
            font=("Segoe UI", 9),
        ).pack(fill="x", ipady=8)

        files_panel = self._panel(outer)
        files_panel.pack(fill="x", expand=False, pady=(0, 12))
        list_header = ttk.Frame(files_panel)
        list_header.pack(fill="x", padx=14, pady=(12, 8))
        ttk.Label(list_header, text="2  ·  REVIEW DISCOVERED TJA FILES", style="Section.TLabel").pack(side="left")
        ttk.Label(list_header, textvariable=self.count_var, style="Muted.TLabel").pack(side="right")

        actions = ttk.Frame(files_panel)
        actions.pack(fill="x", padx=14, pady=(0, 8))
        ttk.Button(actions, text="Select All", command=self._select_all).pack(side="left")
        ttk.Button(actions, text="Select None", command=self._select_none).pack(side="left", padx=(7, 0))
        ttk.Label(
            actions,
            text="Click = one · Ctrl+click = add/remove · Shift+click = range · Ctrl+A = all",
            style="Muted.TLabel",
        ).pack(side="right")

        tree_frame = tk.Frame(files_panel, bg=COLORS["panel"])
        tree_frame.pack(fill="both", expand=True, padx=14, pady=(0, 13))
        columns = ("check", "file", "scene", "definition", "status")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="extended", height=7)
        self.tree.heading("check", text="")
        self.tree.heading("file", text="TJA FILE / RELATIVE PATH", anchor="w")
        self.tree.heading("scene", text="CURRENT SCENE", anchor="w")
        self.tree.heading("status", text="FILE STATUS", anchor="w")
        self.tree.heading("definition", text="SCENE DEFINITION", anchor="w")
        self.tree.column("check", width=48, minwidth=48, stretch=False, anchor="center")
        self.tree.column("file", width=560, minwidth=260, anchor="w")
        self.tree.column("scene", width=185, minwidth=130, anchor="w")
        self.tree.column("status", width=190, minwidth=150, anchor="w")
        self.tree.column("check", width=42, minwidth=42,
                         stretch=False, anchor="center")


        self.tree.column("file", width=420, minwidth=260, anchor="w")
        self.tree.column("scene", width=135, minwidth=110, anchor="w")
        self.tree.column("definition", width=260, minwidth=180, anchor="w")
        self.tree.column("status", width=155, minwidth=130, anchor="w")
        
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._sync_checkmarks)
        self.tree.bind("<Button-1>", self._handle_checkbox_click)
        self.tree.bind("<ButtonRelease-1>", self._record_selection_anchor, add="+")

        scene_panel = self._panel(outer)
        scene_panel.pack(fill="x", pady=(0, 12))
        ttk.Label(scene_panel, text="3  ·  CHOOSE THE SCENE PRESET", style="Section.TLabel").pack(anchor="w", padx=14, pady=(12, 5))
        scene_row = ttk.Frame(scene_panel)
        scene_row.pack(fill="x", padx=14, pady=(2, 12))
        self.scene_combo = ttk.Combobox(
            scene_row, textvariable=self.scene_var, state="readonly",
            values=scene_choice_labels(), font=("Segoe UI", 10),
        )
        self.scene_combo.pack(side="left", fill="x", expand=True)
        ttk.Label(
            scene_row,
            text="NONE removes the SCENEPRESET line; it does not delete chart data.",
            style="Muted.TLabel",
        ).pack(side="left", padx=(12, 0))

        footer = ttk.Frame(outer)
        footer.pack(fill="x")
        self.status_label = ttk.Label(footer, textvariable=self.status_var, style="Muted.TLabel")
        self.status_label.pack(side="left", fill="x", expand=True)
        ttk.Button(
            footer,
            text="Video Workshop",
            command=lambda: VideoAssignmentWindow(self.root),
        ).pack(side="right", padx=(8, 0))
        ttk.Button(
            footer,
            text="Multi-Tool",
            command=self._open_multi_tool,
        ).pack(side="right", padx=(8, 0))

        self.apply_button = ttk.Button(
            footer,
            text="Review & apply changes…",
            style="Accent.TButton",
            command=self._review_and_apply
        )
        self.apply_button.pack(side="right")

    @staticmethod
    def _panel(parent: tk.Misc) -> ttk.Frame:
        return ttk.Frame(parent, style="Panel.TFrame", padding=0)

    def _browse_file(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="Select a TJA file",
            filetypes=[("Taiko chart files", "*.tja *.TJA"), ("All files", "*.*")],
        )
        if not selected:
            return
        path = Path(selected)
        if path.suffix.casefold() != ".tja":
            self._show_message("Not a TJA file", "Please select a file with a .tja extension.")
            return
        self.target_path = path
        self.path_var.set(str(path))
        self._load_paths([path], select_all=True)

    def _browse_folder(self) -> None:
        selected = filedialog.askdirectory(parent=self.root, title="Select a song folder to scan recursively")
        if not selected:
            return
        self.target_path = Path(selected)
        self.path_var.set(str(self.target_path))
        self._refresh_scan()

    def _refresh_scan(self) -> None:
        if self.target_path is None:
            self._show_message("Nothing to scan", "Choose a TJA file or folder first.")
            return
        if self.target_path.is_file():
            paths = [self.target_path]
        else:
            try:
                paths = discover_tja_files(self.target_path)
            except TJAProcessingError as exc:
                self._show_message("Folder scan failed", str(exc))
                return
        self._load_paths(paths, select_all=True)

    def _relative_display_path(self, path: Path) -> str:
        if self.target_path is not None and self.target_path.is_dir():
            try:
                return str(path.relative_to(self.target_path))
            except ValueError:
                pass
        return path.name

    def _load_paths(self, paths: list[Path], *, select_all: bool) -> None:
        self.tree.delete(*self.tree.get_children())
        self.paths_by_iid.clear()
        self._next_iid = 0

        for path in paths:
            inspection = inspect_tja_file(path)

            current_scene = inspection.current_scene_label

            # Get unique scene codes from the TJA header.
            scene_codes = list(dict.fromkeys(
                str(value).strip()
                for value in inspection.scene_values
                if str(value).strip()
            ))

            # Look up the human-readable scene definition.
            if not scene_codes:
                scene_definition = "—"

            elif len(scene_codes) > 1:
                scene_definition = "Multiple scene codes"

            else:
                scene_definition = SCENE_PRESETS.get(
                    scene_codes[0],
                    "Inactive / unknown scene code"
                )

            # Determine file status.
            if inspection.error:
                status = "Unreadable — skipped"

            elif not inspection.has_course:
                status = "No COURSE — skipped"

            elif len(inspection.scene_values) > 1:
                status = "Duplicate preset — normalize"

            else:
                status = "Ready"

            # Register file.
            iid = str(self._next_iid)
            self._next_iid += 1
            self.paths_by_iid[iid] = path

            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    "☑" if select_all else "☐",
                    self._relative_display_path(path),
                    current_scene,
                    scene_definition,
                    status,
                ),
            )

        # Apply initial selection.
        if select_all and paths:
            children = self.tree.get_children()
            self.tree.selection_set(*children)
            self._selection_anchor = children[0] if children else None

        else:
            self._selection_anchor = None

        self._update_selection_display()

        self.count_var.set(
            f"{len(paths)} TJA file(s) found"
        )

        if not paths:
            self.status_var.set(
                "No .tja files were found in that location."
            )
        else:
            self.status_var.set(
                "Files loaded. Review the selection, then choose a scene preset."
            )

    
    def _handle_checkbox_click(self, event: tk.Event) -> str | None:
        """Make the checkbox column independently toggle rows; retain native row selection."""
        if self.tree.identify_column(event.x) != "#1":
            return None
        iid = self.tree.identify_row(event.y)
        if not iid:
            return "break"

        children = list(self.tree.get_children())
        selected = set(self.tree.selection())
        is_shift = bool(event.state & 0x0001)
        is_ctrl = bool(event.state & 0x0004)

        if is_shift and self._selection_anchor in children:
            anchor_index = children.index(self._selection_anchor)
            target_index = children.index(iid)
            low, high = sorted((anchor_index, target_index))
            range_items = children[low : high + 1]
            if is_ctrl:
                self.tree.selection_add(*range_items)
            else:
                self.tree.selection_set(*range_items)
        else:
            # Clicking the checkbox itself toggles only that row. Ctrl-click
            # uses the same additive/toggle behavior; Shift selects a range.
            if iid in selected:
                self.tree.selection_remove(iid)
            else:
                self.tree.selection_add(iid)
            self._selection_anchor = iid

        self._update_selection_display()
        return "break"

    def _record_selection_anchor(self, event: tk.Event) -> None:
        # For clicks on the filename/status cells, let ttk.Treeview implement
        # its usual Windows extended-selection behavior, then remember the row.
        if self.tree.identify_column(event.x) == "#1":
            return
        iid = self.tree.identify_row(event.y)
        if iid:
            self._selection_anchor = iid

    def _sync_checkmarks(self, _event: tk.Event | None = None) -> None:
        if self._updating_checks:
            return
        self._update_selection_display()

    def _update_selection_display(self) -> None:
        selected = set(self.tree.selection())
        self._updating_checks = True
        try:
            for iid in self.tree.get_children():
                values = list(self.tree.item(iid, "values"))
                if values:
                    values[0] = "☑" if iid in selected else "☐"
                    self.tree.item(iid, values=values)
        finally:
            self._updating_checks = False
        self.count_var.set(f"{len(self.tree.get_children())} found · {len(selected)} selected")

    def _select_all(self) -> None:
        children = self.tree.get_children()
        if children:
            self.tree.selection_set(*children)
            self._selection_anchor = children[0]
        self._update_selection_display()

    def _select_none(self) -> None:
        selected = self.tree.selection()
        if selected:
            self.tree.selection_remove(*selected)
        self._selection_anchor = None
        self._update_selection_display()

    def _select_all_shortcut(self, _event: tk.Event) -> str:
        if self.root.focus_get() == self.scene_combo:
            return "break"
        self._select_all()
        return "break"
    
    
    def _open_multi_tool(self) -> None:
        selected_iids = self.tree.selection()

        if not selected_iids:
            self._show_message(
                "No files selected",
                "Select the TJA files you want to randomize first."
            )
            return

        selected_paths = [
            self.paths_by_iid[iid]
            for iid in selected_iids
        ]

        # Open the scene selection extension window.
        dialog = MultiToolDialog(
            self.root,
            SCENE_PRESETS,
            REMOVE_PRESET_LABEL,
            len(selected_paths),
            COLORS,
        )

        chosen_scenes = dialog.result

        if not chosen_scenes:
            return

        # Shuffle both the files and scene assignments.
        shuffled_paths = selected_paths.copy()
        scene_pool = chosen_scenes.copy()

        random.shuffle(shuffled_paths)
        random.shuffle(scene_pool)

        # Balanced distribution: scene counts differ by at most one.
        assignments = [
            scene_pool[index % len(scene_pool)]
            for index in range(len(shuffled_paths))
        ]

        random.shuffle(assignments)

        plans = []
        skipped = []

        distribution = {scene: 0 for scene in chosen_scenes}
        changed_counts = {scene: 0 for scene in chosen_scenes}

        # Inspect and prepare each assigned file.
        for path, target_scene in zip(shuffled_paths, assignments):
            try:
                plan = plan_tja_update(path, target_scene)
                plans.append(plan)

                distribution[target_scene] += 1

                if plan.changed:
                    changed_counts[target_scene] += 1

            except TJAProcessingError as exc:
                skipped.append((path, str(exc)))

        changed_plans = [
            plan for plan in plans if plan.changed
        ]

        # Build distribution summary.
        lines = [
            f"Files selected: {len(selected_paths)}",
            f"Files eligible: {len(plans)}",
            f"Files to modify: {len(changed_plans)}",
            f"Already correct / unchanged: {len(plans) - len(changed_plans)}",
            f"Files skipped: {len(skipped)}",
            "",
            "RANDOMIZED SCENE DISTRIBUTION",
            "------------------------------",
        ]

        for scene in chosen_scenes:
            if scene is None:
                label = REMOVE_PRESET_LABEL
            else:
                label = f"{scene} — {SCENE_PRESETS[scene]}"

            lines.append(
                f"{label}: {distribution[scene]} file(s)"
            )

        if skipped:
            lines.extend([
                "",
                "SKIPPED FILES",
                "------------------------------",
            ])

            lines.extend(
                f"{path}: {reason}"
                for path, reason in skipped[:30]
            )

            if len(skipped) > 30:
                lines.append(
                    f"...and {len(skipped) - 30} more."
                )

        if not changed_plans:
            self._show_message(
                "No changes needed",
                "The randomized assignments produced no files requiring changes.",
                details="\n".join(lines),
            )
            return

        # Final confirmation before writing anything.
        confirmed = DarkDialog(
            self.root,
            "Confirm Multi-Tool",
            "Review randomized scene distribution",
            "The following assignments will be applied. "
            "Every modified file receives a protected backup.",
            confirm_label=f"Apply to {len(changed_plans)} file(s)",
            cancel_label="Cancel",
            details="\n".join(lines),
        ).result

        if not confirmed:
            return

        # Use the existing backup and processing system.
        self._apply_plans(plans, skipped)


    def _review_and_apply(self) -> None:
        selected_iids = self.tree.selection()

        if not selected_iids:
            self._show_message(
                "No files selected",
                "Select at least one TJA file before continuing."
            )
            return

        selected_label = self.scene_var.get()

        if selected_label == CHOOSE_PRESET_LABEL:
            self._show_message(
                "No scene selected",
                "Choose a scene preset, or choose NONE to remove SCENEPRESET."
            )
            return

        try:
            target_scene = scene_code_from_label(selected_label)
        except ValueError as exc:
            self._show_message("Invalid scene selection", str(exc))
            return

        # --------------------------------------------------
        # INSPECT FILES AND BUILD CHANGE PLANS
        # --------------------------------------------------

        plans = []
        skipped: list[tuple[Path, str]] = []

        missing_scene = 0
        different_scene = 0
        target_needs_normalization = 0
        already_correct = 0

        scenes_to_remove = 0
        already_no_scene = 0

        for iid in selected_iids:
            path = self.paths_by_iid[iid]

            try:
                plan = plan_tja_update(path, target_scene)
                plans.append(plan)

                current_scenes = plan.current_scenes

                if target_scene is None:
                    # NONE selected: remove existing scene entries.
                    if current_scenes:
                        scenes_to_remove += 1
                    else:
                        already_no_scene += 1

                elif not current_scenes:
                    # No SCENEPRESET currently exists.
                    missing_scene += 1

                elif all(
                    scene.strip().casefold() == target_scene.casefold()
                    for scene in current_scenes
                ):
                    if plan.changed:
                        # Correct scene value, but duplicate or misplaced.
                        target_needs_normalization += 1
                    else:
                        already_correct += 1

                else:
                    # A different scene exists and must be replaced.
                    different_scene += 1

            except TJAProcessingError as exc:
                skipped.append((path, str(exc)))

        # --------------------------------------------------
        # DETERMINE TOTALS
        # --------------------------------------------------

        changed_plans = [plan for plan in plans if plan.changed]

        if target_scene is None:
            scene_description = "NONE — Remove SCENEPRESET"

            breakdown = [
                f"Scene lines to remove: {scenes_to_remove}",
                f"Already have no scene: {already_no_scene}",
            ]

            unchanged = already_no_scene

        else:
            scene_description = (
                f"{target_scene} — {SCENE_PRESETS[target_scene]}"
            )

            breakdown = [
                f"Missing scene (will insert): {missing_scene}",
                f"Different scene (will replace): {different_scene}",
                (
                    "Target scene present but header needs normalization: "
                    f"{target_needs_normalization}"
                ),
                f"Already correct / no change needed: {already_correct}",
            ]

            unchanged = already_correct

        # --------------------------------------------------
        # BUILD REVIEW SUMMARY
        # --------------------------------------------------

        preview_lines = [
            f"Target scene: {scene_description}",
            "",
            f"Selected files: {len(selected_iids)}",
            f"Files to modify: {len(changed_plans)}",
            "",
            "FILE BREAKDOWN",
            "------------------------------",
            *breakdown,
            "",
            f"Files that will be skipped: {len(skipped)}",
            f"Backups to create: {len(changed_plans)}",
            "",
            "BACKUP PROTECTION",
            "------------------------------",
            "Backup naming:",
            "file.tja.bak",
            "file.tja.bak.001",
            "file.tja.bak.002",
            "Existing backups are never overwritten.",
            "",
            "Files without a COURSE: header or with unreadable "
            "text will be skipped.",
        ]

        if skipped:
            preview_lines.extend([
                "",
                "SKIPPED FILES",
                "------------------------------",
            ])

            preview_lines.extend(
                f"• {path}: {reason}"
                for path, reason in skipped[:30]
            )

            if len(skipped) > 30:
                preview_lines.append(
                    f"...and {len(skipped) - 30} more."
                )

        # --------------------------------------------------
        # NOTHING TO MODIFY
        # --------------------------------------------------

        if not changed_plans:
            self._show_message(
                "No files need changes",
                "No selected TJA files need modification. "
                "No backups were created.",
                details="\n".join(preview_lines),
            )
            return

        # --------------------------------------------------
        # FINAL CONFIRMATION
        # --------------------------------------------------

        confirmed = DarkDialog(
            self.root,
            "Confirm TJA changes",
            "Review before modifying your charts",
            "Nothing has been changed yet. "
            "Confirm the operation below.",
            confirm_label=f"Apply to {len(changed_plans)} file(s)",
            cancel_label="Cancel",
            details="\n".join(preview_lines),
        ).result

        if not confirmed:
            return

        # --------------------------------------------------
        # APPLY CHANGES
        # --------------------------------------------------

        self._apply_plans(plans, skipped)

        @staticmethod
        def _format_skipped(skipped: list[tuple[Path, str]]) -> str:
            if not skipped:
                return ""
            return "\n".join(f"{path}: {reason}" for path, reason in skipped)

        def _apply_plans(self, plans: list, pre_skipped: list[tuple[Path, str]]) -> None:
            results: list[ApplyResult] = []
            errors = list(pre_skipped)
            changed = [plan for plan in plans if plan.changed]
            progress_window, progress = self._open_progress(len(changed))

            for index, plan in enumerate(changed, start=1):
                try:
                    results.append(apply_tja_update(plan))
                except TJAProcessingError as exc:
                    errors.append((plan.path, str(exc)))
                progress["value"] = index
                progress.update_idletasks()
                self.root.update_idletasks()
            try:
                progress_window.grab_release()
            except tk.TclError:
                pass
            progress_window.destroy()

            updated = [result for result in results if result.status == "updated"]
            lines = [
                f"Successfully modified: {len(updated)}",
                f"Files that failed or were skipped: {len(errors)}",
                f"Files already correct: {sum(1 for plan in plans if not plan.changed)}",
                "",
            ]
            if updated:
                lines.append("Updated files and their backups:")
                for result in updated:
                    relative = self._relative_display_path(result.path)
                    backup = result.backup_path.name if result.backup_path else "(backup path unavailable)"
                    lines.append(f"✓ {relative}\n    Backup: {backup}")
            if errors:
                lines.extend(["", "Files not modified:"])
                for path, error in errors:
                    lines.append(f"! {self._relative_display_path(path)}\n    {error}")

            self.status_var.set(f"Finished. {len(updated)} file(s) modified; {len(errors)} skipped or failed.")
            self._show_message(
                "Processing complete",
                f"TJAScener finished. {len(updated)} file(s) modified and backed up.",
                details="\n".join(lines),
            )
            self._refresh_scan_after_apply()

    def _open_progress(self, maximum: int) -> tuple[tk.Toplevel, ttk.Progressbar]:
        popup = tk.Toplevel(self.root)
        popup.title("Applying scene preset")
        popup.configure(bg=COLORS["background"])
        popup.resizable(False, False)
        popup.transient(self.root)
        popup.grab_set()
        frame = tk.Frame(popup, bg=COLORS["background"], padx=20, pady=18)
        frame.pack(fill="both", expand=True)
        tk.Label(
            frame, text="Applying scene preset…", bg=COLORS["background"], fg=COLORS["text"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 10))
        bar = ttk.Progressbar(frame, mode="determinate", maximum=max(1, maximum), length=380)
        bar.pack(fill="x")
        popup.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - popup.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - popup.winfo_height()) // 2
        popup.geometry(f"+{max(0, x)}+{max(0, y)}")
        return popup, bar
        
    
    def _apply_plans(self, plans: list, pre_skipped: list[tuple[Path, str]]) -> None:
        results: list[ApplyResult] = []
        errors = list(pre_skipped)
        changed = [plan for plan in plans if plan.changed]

        progress_window, progress = self._open_progress(len(changed))

        for index, plan in enumerate(changed, start=1):
            try:
                results.append(apply_tja_update(plan))
            except TJAProcessingError as exc:
                errors.append((plan.path, str(exc)))

            progress["value"] = index
            progress.update_idletasks()
            self.root.update_idletasks()

        try:
            progress_window.grab_release()
        except tk.TclError:
            pass

        progress_window.destroy()

        updated = [
            result for result in results
            if result.status == "updated"
        ]

        lines = [
            f"Successfully modified: {len(updated)}",
            f"Files that failed or were skipped: {len(errors)}",
            f"Files already correct: {sum(1 for plan in plans if not plan.changed)}",
            "",
        ]

        if updated:
            lines.append("Updated files and their backups:")

            for result in updated:
                relative = self._relative_display_path(result.path)
                backup = (
                    result.backup_path.name
                    if result.backup_path
                    else "(backup path unavailable)"
                )

                lines.append(
                    f"✓ {relative}\n    Backup: {backup}"
                )

        if errors:
            lines.extend(["", "Files not modified:"])

            for path, error in errors:
                lines.append(
                    f"! {self._relative_display_path(path)}\n    {error}"
                )

        self.status_var.set(
            f"Finished. {len(updated)} file(s) modified; "
            f"{len(errors)} skipped or failed."
        )

        self._show_message(
            "Processing complete",
            f"TJAScener finished. {len(updated)} file(s) modified and backed up.",
            details="\n".join(lines),
        )

        self._refresh_scan_after_apply()


    def _refresh_scan_after_apply(self) -> None:
        if self.target_path is None:
            return
        selected_paths = {self.paths_by_iid[iid] for iid in self.tree.selection() if iid in self.paths_by_iid}
        if self.target_path.is_file():
            paths = [self.target_path]
        else:
            try:
                paths = discover_tja_files(self.target_path)
            except TJAProcessingError:
                return
        self._load_paths(paths, select_all=False)
        new_selection = [iid for iid, path in self.paths_by_iid.items() if path in selected_paths]
        if new_selection:
            self.tree.selection_set(*new_selection)
            self._update_selection_display()

    def _show_message(self, title: str, message: str, *, details: str | None = None) -> None:
        DarkDialog(self.root, title, title, message, details=details)


def main() -> None:
    root = tk.Tk()
    TJAScenerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
