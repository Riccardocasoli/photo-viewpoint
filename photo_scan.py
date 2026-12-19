"""Deterministic folder import without following symbolic links."""
import os
from pathlib import Path

IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.tif', '.tiff', '.png', '.webp', '.bmp'}


def scan_photos(directory, recursive=False):
    root = Path(directory).expanduser()
    if not root.is_dir():
        raise ValueError('Choose an existing photo folder.')
    paths = []
    if recursive:
        def failed(error):
            raise error
        for current, dirs, names in os.walk(root, followlinks=False, onerror=failed):
            dirs[:] = sorted(d for d in dirs if not (Path(current)/d).is_symlink())
            for name in sorted(names):
                path = Path(current)/name
                if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file() and not path.is_symlink():
                    paths.append(str(path.absolute()))
    else:
        paths = [str(path.absolute()) for path in root.iterdir()
                 if path.is_file() and not path.is_symlink() and path.suffix.lower() in IMAGE_SUFFIXES]
    return sorted(set(paths), key=lambda path: (path.casefold(), path))
