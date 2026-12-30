import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import own_folders  # noqa: E402

own_folders.data_too()


def pytest_collection_finish():
    if wrong := own_folders.trouble():
        pytest.exit(wrong, returncode=3)
