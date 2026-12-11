"""Standalone launcher for the TJAScener Video Assignment Workshop."""
import tkinter as tk

from video_assignment_window import VideoAssignmentWindow


def main() -> None:
    root = tk.Tk()
    root.withdraw()
    window = VideoAssignmentWindow(root, standalone=True)
    window.protocol("WM_DELETE_WINDOW", root.destroy)
    window.after(100, window.lift)
    window.after(150, window.focus_force)
    root.mainloop()


if __name__ == "__main__":
    main()
