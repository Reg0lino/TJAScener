"""Launch the standalone TJAScener Video Library window."""
from __future__ import annotations

import tkinter as tk
from video_library_window import VideoLibraryWindow


def main() -> None:
    root = tk.Tk()
    root.withdraw()  # The actual UI lives in the VideoLibraryWindow Toplevel.
    window = VideoLibraryWindow(root, standalone=True)
    window.protocol("WM_DELETE_WINDOW", root.destroy)
    window.after(100, window.lift)
    window.after(150, window.focus_force)
    root.mainloop()


if __name__ == "__main__":
    main()
