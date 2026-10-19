from pathlib import Path

import pytest

from etl.utils.file_handler import move_file


def test_move_file_success(tmp_path):
    source_folder = tmp_path / "raw"
    destination_folder = tmp_path / "processed"

    source_folder.mkdir()

    source_file = source_folder / "test.json"
    source_file.write_text('{"test": true}')

    destination_path = move_file(
        source_file,
        destination_folder
    )

    assert destination_path == str(
        destination_folder / "test.json"
    )

    assert not source_file.exists()
    assert (destination_folder / "test.json").exists()


def test_move_file_creates_destination_folder(tmp_path):
    source_folder = tmp_path / "raw"
    destination_folder = tmp_path / "processed"

    source_folder.mkdir()

    source_file = source_folder / "test.json"
    source_file.write_text('{"test": true}')

    move_file(
        source_file,
        destination_folder
    )

    assert destination_folder.exists()
    assert (destination_folder / "test.json").exists()


def test_move_file_raises_if_destination_exists(tmp_path):
    source_folder = tmp_path / "raw"
    destination_folder = tmp_path / "processed"

    source_folder.mkdir()
    destination_folder.mkdir()

    source_file = source_folder / "test.json"
    destination_file = destination_folder / "test.json"

    source_file.write_text('{"new": true}')
    destination_file.write_text('{"old": true}')

    with pytest.raises(FileExistsError):
        move_file(
            source_file,
            destination_folder
        )

    # Original files must remain untouched
    assert source_file.exists()
    assert destination_file.exists()

    assert destination_file.read_text() == '{"old": true}'
