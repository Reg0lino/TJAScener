"""Virtualized Qt tree model for the filtered TJA song catalogue."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Iterable, Mapping


@dataclass
class FolderTreeNode:
    label: str
    node_type: str
    parent: "FolderTreeNode | None" = None
    song_id: str = ""
    artist: str = ""
    genre: str = ""
    folder_path: str = ""
    audio_path: str = ""
    audio_status: str = ""
    background_status: str = ""
    relative_path: str = ""
    children: list["FolderTreeNode"] = field(default_factory=list)
    _folder_lookup: dict[str, "FolderTreeNode"] = field(default_factory=dict, repr=False)


def build_folder_tree(rows: Iterable[Mapping[str, object]]) -> FolderTreeNode:
    """Build real folder ancestry, with a selectable song leaf inside each song folder."""
    root = FolderTreeNode(label="Songs", node_type="root")
    for raw in rows:
        row = dict(raw)
        song_id = str(row.get("songId", "")).strip()
        if not song_id:
            continue
        relative_path = str(row.get("relativePath", "") or "").replace("\\", "/").strip(" /")
        parts = [part for part in PurePosixPath(relative_path).parts if part not in {"", ".", ".."}]
        # The final path component is the song's directory. Represent it as a
        # song leaf rather than showing the same song once as a folder and again
        # as a child item. Ancestors remain real, expandable library folders.
        parent = root
        for part in parts[:-1]:
            key = part.casefold()
            child = parent._folder_lookup.get(key)
            if child is None:
                child = FolderTreeNode(label=part, node_type="folder", parent=parent)
                parent._folder_lookup[key] = child
                parent.children.append(child)
            parent = child

        title = str(row.get("title", "") or PathLikeName(relative_path) or "Untitled song")
        artist = str(row.get("artist", "") or "")
        label = title if not artist else f"{title}  ·  {artist}"
        parent.children.append(FolderTreeNode(
            label=label,
            node_type="song",
            parent=parent,
            song_id=song_id,
            artist=artist,
            genre=str(row.get("genre", "") or ""),
            folder_path=str(row.get("folderPath", "") or ""),
            audio_path=str(row.get("audioPath", "") or ""),
            audio_status=str(row.get("audioStatus", "") or ""),
            background_status=str(row.get("backgroundStatus", "") or ""),
            relative_path=relative_path,
        ))

    def sort_children(node: FolderTreeNode) -> None:
        node.children.sort(key=lambda child: (
            0 if child.node_type == "folder" else 1,
            child.label.casefold(),
        ))
        for child in node.children:
            sort_children(child)

    sort_children(root)
    return root


def PathLikeName(relative_path: str) -> str:
    """Return a last-folder fallback without importing platform-specific Path rules."""
    return PurePosixPath(relative_path).name if relative_path else ""


try:
    from PySide6.QtCore import QAbstractItemModel, QModelIndex, Qt
except ImportError:  # Keeps the pure tree builder testable without the desktop UI extras.
    QAbstractItemModel = object  # type: ignore[assignment,misc]

    class QModelIndex:  # type: ignore[no-redef]
        def isValid(self):
            return False

        def column(self):
            return 0

        def internalPointer(self):
            return None

    Qt = None  # type: ignore[assignment]


class SongFolderTreeModel(QAbstractItemModel):
    """QAbstractItemModel wrapper; TreeView virtualizes visible folder/song rows."""

    NODE_TYPE_ROLE = 257
    SONG_ID_ROLE = 258
    ARTIST_ROLE = 259
    GENRE_ROLE = 260
    FOLDER_PATH_ROLE = 261
    AUDIO_PATH_ROLE = 262
    AUDIO_STATUS_ROLE = 263
    BACKGROUND_STATUS_ROLE = 264
    RELATIVE_PATH_ROLE = 266

    def __init__(self, parent=None) -> None:
        if Qt is None:
            raise RuntimeError("PySide6 is required to create the song folder tree model.")
        super().__init__(parent)
        self._root = FolderTreeNode(label="Songs", node_type="root")

    def set_rows(self, rows: Iterable[Mapping[str, object]]) -> None:
        tree = build_folder_tree(rows)
        self.beginResetModel()
        self._root = tree
        self.endResetModel()

    def roleNames(self):
        roles = dict(super().roleNames())
        # Avoid TreeViewDelegate.display, an inherited enum property.
        # Expose DisplayRole through a distinct QML role instead.
        roles[int(Qt.ItemDataRole.DisplayRole)] = b"nodeLabel"
        roles[self.NODE_TYPE_ROLE] = b"nodeType"
        roles[self.SONG_ID_ROLE] = b"songId"
        roles[self.ARTIST_ROLE] = b"artist"
        roles[self.GENRE_ROLE] = b"genre"
        roles[self.FOLDER_PATH_ROLE] = b"folderPath"
        roles[self.AUDIO_PATH_ROLE] = b"audioPath"
        roles[self.AUDIO_STATUS_ROLE] = b"audioStatus"
        roles[self.BACKGROUND_STATUS_ROLE] = b"backgroundStatus"
        roles[self.RELATIVE_PATH_ROLE] = b"relativePath"
        return roles

    def columnCount(self, parent=QModelIndex()) -> int:
        return 1

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() and parent.column() != 0:
            return 0
        node = parent.internalPointer() if parent.isValid() else self._root
        return len(node.children)

    def index(self, row: int, column: int, parent=QModelIndex()):
        if row < 0 or column != 0:
            return QModelIndex()
        node = parent.internalPointer() if parent.isValid() else self._root
        if row >= len(node.children):
            return QModelIndex()
        return self.createIndex(row, column, node.children[row])

    def parent(self, index):
        if not index.isValid():
            return QModelIndex()
        node = index.internalPointer()
        parent_node = node.parent
        if parent_node is None or parent_node is self._root:
            return QModelIndex()
        grandparent = parent_node.parent or self._root
        try:
            row = grandparent.children.index(parent_node)
        except ValueError:
            return QModelIndex()
        return self.createIndex(row, 0, parent_node)

    def data(self, index, role=None):
        if not index.isValid():
            return None
        node = index.internalPointer()
        if role == int(Qt.ItemDataRole.DisplayRole):
            return node.label
        if role == self.NODE_TYPE_ROLE:
            return node.node_type
        if role == self.SONG_ID_ROLE:
            return node.song_id
        if role == self.ARTIST_ROLE:
            return node.artist
        if role == self.GENRE_ROLE:
            return node.genre
        if role == self.FOLDER_PATH_ROLE:
            return node.folder_path
        if role == self.AUDIO_PATH_ROLE:
            return node.audio_path
        if role == self.AUDIO_STATUS_ROLE:
            return node.audio_status
        if role == self.BACKGROUND_STATUS_ROLE:
            return node.background_status
        if role == self.RELATIVE_PATH_ROLE:
            return node.relative_path
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
