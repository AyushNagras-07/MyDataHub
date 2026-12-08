from datetime import datetime, timezone
import os
from pathlib import Path
import shutil


def move_file(file_path, destination_folder):
    """Move file_path into destination_folder; raise FileExistsError on collision."""
    os.makedirs(destination_folder, exist_ok=True)

    file_name = os.path.basename(file_path)
    destination_path = os.path.join(destination_folder, file_name)

    if os.path.exists(destination_path):
        raise FileExistsError(
            f"Destination file already exists: {destination_path}"
        )

    shutil.move(file_path, destination_path)
    return destination_path


def move_file_unique(file_path, destination_folder):
    """Move file_path into destination_folder, appending a UTC suffix if name exists."""
    os.makedirs(destination_folder, exist_ok=True)

    src = Path(file_path)
    dst_dir = Path(destination_folder)
    candidate = dst_dir / src.name

    if not candidate.exists():
        shutil.move(str(src), str(candidate))
        return str(candidate)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    counter = 1
    while True:
        suffix = f"_{timestamp}" if counter == 1 else f"_{timestamp}_{counter}"
        candidate = dst_dir / f"{src.stem}{suffix}{src.suffix}"
        if not candidate.exists():
            shutil.move(str(src), str(candidate))
            return str(candidate)
        counter += 1
