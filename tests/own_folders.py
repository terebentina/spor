"""Nothing that a test does may reach the user's own Spor. Importing this first moves the settings folder, where the keys are as well, to a
temporary one. pytest does that by itself (conftest.py); a file that is run without pytest imports this before anything of spor.
Desktop tests are kept away by scripts/contained.sh instead. voice_session.py and voice_recorder.py use the user's own settings on purpose.
On 26 December 2026 a script that did not do it wrote a test key over a real one."""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="spor-test-", dir=os.environ.get("SPOR_TEST_DIR"))
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")


def data_too():
    """Logs, undo copies, models, the trash and the notes as well."""
    os.environ["SPOR_DATA"] = os.path.join(TMP, "data")
    os.environ["XDG_DATA_HOME"] = os.path.join(TMP, "share")
    os.environ["SPOR_MEMORY_VAULT"] = "off"


def trouble() -> str:
    """spor reads the place of its settings once, as it is loaded: whoever loads it too early still has the user's own."""
    from spor import cloud
    d = cloud.services_dir()
    return "" if Path(TMP) in d.parents else f"The tests would use the settings and keys in {d}. Import own_folders before anything of spor."


if "spor.cloud" in sys.modules and trouble():
    sys.exit(trouble())
