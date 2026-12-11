
from __future__ import annotations

import tkinter as tk


class MultiToolDialog(tk.Toplevel):
    """Scene selection window for randomized TJA assignments."""

    def __init__(
        self,
        parent,
        scene_presets: dict[str, str],
        remove_label: str,
        file_count: int,
        colors: dict[str, str],
    ):
        super().__init__(parent)

        self.result: list[str | None] | None = None
        self.colors = colors
        self.variables: dict[str | None, tk.BooleanVar] = {}

        self.title("TJAScener - Multi-Tool")
        self.configure(bg=colors["background"])
        self.geometry("760x650")
        self.minsize(600, 500)
        self.transient(parent)

        outer = tk.Frame(
            self,
            bg=colors["background"],
            padx=20,
            pady=18,
        )
        outer.pack(fill="both", expand=True)

        tk.Label(
            outer,
            text="Multi-Tool",
            bg=colors["background"],
            fg=colors["text"],
            font=("Segoe UI", 19, "bold"),
        ).pack(anchor="w")

        tk.Label(
            outer,
            text=(
                f"Randomize scene presets across {file_count} selected TJA files.\n"
                "Choose which scenes you want included. Distribution will be "
                "as even as possible."
            ),
            bg=colors["background"],
            fg=colors["muted"],
            font=("Segoe UI", 9),
            justify="left",
        ).pack(anchor="w", pady=(5, 14))

        # Selection controls
        controls = tk.Frame(outer, bg=colors["background"])
        controls.pack(fill="x", pady=(0, 10))

        tk.Button(
            controls,
            text="Select All",
            command=self._select_all,
            bg=colors["panel_alt"],
            fg=colors["text"],
            activebackground=colors["border"],
            activeforeground=colors["text"],
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2",
        ).pack(side="left")

        tk.Button(
            controls,
            text="Clear Selection",
            command=self._clear_selection,
            bg=colors["panel_alt"],
            fg=colors["text"],
            activebackground=colors["border"],
            activeforeground=colors["text"],
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        # Scrollable scene list
        list_frame = tk.Frame(
            outer,
            bg=colors["panel"],
            highlightbackground=colors["border"],
            highlightthickness=1,
        )
        list_frame.pack(fill="both", expand=True)

        canvas = tk.Canvas(
            list_frame,
            bg=colors["panel"],
            highlightthickness=0,
        )

        scrollbar = tk.Scrollbar(
            list_frame,
            orient="vertical",
            command=canvas.yview,
        )

        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        scene_frame = tk.Frame(canvas, bg=colors["panel"])

        canvas_window = canvas.create_window(
            (0, 0),
            window=scene_frame,
            anchor="nw",
        )

        scene_frame.bind(
            "<Configure>",
            lambda _e: canvas.configure(
                scrollregion=canvas.bbox("all")
            ),
        )

        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(
                canvas_window,
                width=event.width,
            ),
        )

        # All available scene presets, plus NONE.
        options = list(scene_presets.items())
        options.append((None, remove_label))

        for index, (code, description) in enumerate(options):
            variable = tk.BooleanVar(value=False)
            self.variables[code] = variable

            if code is None:
                label = description
            else:
                label = f"{code} — {description}"

            checkbox = tk.Checkbutton(
                scene_frame,
                text=label,
                variable=variable,
                bg=colors["panel"],
                fg=colors["text"],
                selectcolor=colors["input"],
                activebackground=colors["panel"],
                activeforeground=colors["text"],
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                relief="flat",
                highlightthickness=0,
                padx=12,
                pady=5,
            )

            checkbox.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=8,
                pady=2,
            )

        scene_frame.columnconfigure(0, weight=1)
        scene_frame.columnconfigure(1, weight=1)

        self.error_var = tk.StringVar(value="")

        tk.Label(
            outer,
            textvariable=self.error_var,
            bg=colors["background"],
            fg=colors["error"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(8, 0))

        # Bottom buttons
        buttons = tk.Frame(outer, bg=colors["background"])
        buttons.pack(fill="x", pady=(12, 0))

        tk.Button(
            buttons,
            text="Cancel",
            command=self.destroy,
            bg=colors["panel_alt"],
            fg=colors["text"],
            activebackground=colors["border"],
            activeforeground=colors["text"],
            relief="flat",
            padx=18,
            pady=9,
            cursor="hand2",
        ).pack(side="right", padx=(8, 0))

        tk.Button(
            buttons,
            text="Randomize & Continue",
            command=self._accept,
            bg=colors["accent"],
            fg="#101010",
            activebackground=colors["accent_hover"],
            activeforeground="#101010",
            relief="flat",
            padx=18,
            pady=9,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.grab_set()

        self.update_idletasks()

        x = parent.winfo_rootx() + (
            parent.winfo_width() - self.winfo_width()
        ) // 2

        y = parent.winfo_rooty() + (
            parent.winfo_height() - self.winfo_height()
        ) // 2

        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.wait_window(self)

    def _select_all(self):
        for variable in self.variables.values():
            variable.set(True)

    def _clear_selection(self):
        for variable in self.variables.values():
            variable.set(False)

    def _accept(self):
        selected = [
            code
            for code, variable in self.variables.items()
            if variable.get()
        ]

        if not selected:
            self.error_var.set(
                "Choose at least one scene before continuing."
            )
            return

        self.result = selected
        self.destroy()
