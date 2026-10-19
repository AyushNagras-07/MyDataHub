import shutil
import os


def move_file(file_path, destination_folder):

    os.makedirs(destination_folder, exist_ok=True)

    file_name = os.path.basename(file_path)

    destination_path = os.path.join(
        destination_folder,
        file_name
    )

    if os.path.exists(destination_path):
        raise FileExistsError(
            f"Destination file already exists: {destination_path}"
        )

    shutil.move(
        file_path,
        destination_path
    )

    return destination_path