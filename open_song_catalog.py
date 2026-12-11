"""Run the TJAScener Song Catalog as a standalone preview window."""
import tkinter as tk
from song_catalog_window import SongCatalogWindow

if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    SongCatalogWindow(root)
    root.mainloop()
