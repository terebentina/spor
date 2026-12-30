"""scripts/install.sh, run for real in a copy of its own, with stand-ins for everything that would change this computer or use the network."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import own_folders  # noqa: E402, F401

from spor import speech  # noqa: E402

PYTHON = "/usr/bin/python3"
TOOLS = "bash basename cat cksum cut df dirname du env findmnt head ln lsblk mkdir readlink rm sed tail timeout tr uname".split()
FAKE = '#!/bin/bash\necho "$(basename "$0") $*" >> "$CALLS"\n'
NO_GI = f'#!/bin/bash\nexec {PYTHON} -S "$@"\n'                   # as a Python from Homebrew: new enough, but without the system's packages


def same_python() -> bool:
    """Is the system's Python the kind the tests run with, and does it see GObject? Then the packages of the tests work in it."""
    r = subprocess.run([PYTHON, "-c", "import gi, sys; print(*sys.version_info[:2])"], capture_output=True, text=True) if Path(PYTHON).exists() else None
    return r is not None and r.returncode == 0 and r.stdout.split() == [str(n) for n in sys.version_info[:2]]


@unittest.skipUnless(same_python(), "needs the system's Python with GObject, of the same version as the tests' own")
class InstallerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        cls.root, cls.bin, cls.models = cls.dir / "spor", cls.dir / "bin", cls.dir / "models"
        for part in ("scripts", "spor"):
            shutil.copytree(ROOT / part, cls.root / part, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "pyproject.toml", cls.root)
        (cls.root / "node").mkdir()
        cls.bin.mkdir()
        for t in TOOLS:                                                # nothing else is found: ffmpeg and pw-record are missing here, and GStreamer's plugins (below)
            (cls.bin / t).symlink_to(shutil.which(t))
        site = Path(sys.modules["numpy"].__file__).parent.parent
        cls.fake("uv", f'case "$*" in *"$NO_WHEEL"*) [ -n "$NO_WHEEL" ] && exit 1;; esac\nfor d in .venv/lib/python*/site-packages; do echo "{site}" > "$d/tests.pth"; done')
        for name in ("sudo", "dnf", "node", "setsid"):
            cls.fake(name)
        cls.fake("npm", "mkdir -p node_modules/kokoro-js")
        for name in speech.KINDS["quick"].files:                       # they are "there already", so nothing is downloaded
            (cls.models / "speech-quick").mkdir(parents=True, exist_ok=True)
            (cls.models / "speech-quick" / name).touch()
        subprocess.run([PYTHON, "-m", "venv", "--system-site-packages", "--without-pip", str(cls.root / ".venv")], check=True)

    @classmethod
    def fake(cls, name, more=""):
        (cls.bin / name).write_text(FAKE + more + "\n")
        (cls.bin / name).chmod(0o755)

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir=self.dir))
        self.calls, self.image = self.home / "calls", self.home / "image-mark"
        self.calls.touch()
        self.services = self.home / "config/spor/services"
        shutil.rmtree(self.root / "node/node_modules", ignore_errors=True)

    def install(self, *args, answers="", **env):
        r = subprocess.run(["bash", str(self.root / "scripts/install.sh"), *args], input=answers, capture_output=True, text=True, timeout=100, env={
            "PATH": str(self.bin), "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / "config"), "XDG_DATA_HOME": str(self.home / "data"),
            "XDG_RUNTIME_DIR": str(self.home), "CALLS": str(self.calls), "SPOR_IMAGE_MARK": str(self.image), "SPOR_MODELS": str(self.models),
            "SPOR_OLLAMA": "http://127.0.0.1:9", "NO_WHEEL": "",
            "GST_PLUGIN_SYSTEM_PATH_1_0": str(self.home), **env})         # or GStreamer looks at every plugin of the system each time, for 8 s
        self.out = r.stdout + r.stderr
        return r.returncode

    def called(self):
        return {line.split()[0] for line in self.calls.read_text().splitlines()}

    def test_an_image_based_system_never_hears_of_a_package_manager(self):
        self.image.touch()
        self.assertEqual(self.install(answers="y\ny\ny\n"), 0, self.out)
        self.assertIn("Missing: GStreamer PipeWire, microphone tools (pw-record), ffmpeg.", self.out)
        self.assertNotRegex(self.out, r"sudo|dnf|apt|pacman")
        self.assertFalse(self.called() & {"sudo", "dnf"})

    def test_elsewhere_the_command_is_shown_and_run_only_after_a_yes(self):
        self.install("--yes")
        self.assertIn("sudo dnf install -y pipewire-gstreamer pipewire-utils ffmpeg-free", self.out)
        self.assertNotIn("sudo", self.called())
        self.install(answers="y\n2\n")
        self.assertIn("sudo dnf install -y pipewire-gstreamer pipewire-utils ffmpeg-free", self.calls.read_text())

    def test_on_this_computer_brings_both_models(self):
        self.assertEqual(self.install("--yes"), 0, self.out)
        self.assertIn("listening (NVIDIA Parakeet)", self.out)
        self.assertTrue({"npm", "node"} <= self.called())
        self.assertFalse(self.services.exists())

    def test_on_a_model_server_brings_nothing(self):
        for how in ({"answers": "n\n2\nn\n"}, {"args": ("--yes", "--no-models")}):
            with self.subTest(how):
                shutil.rmtree(self.home / "config", ignore_errors=True)
                self.assertEqual(self.install(*how.get("args", ()), answers=how.get("answers", "")), 0, self.out)
                self.assertFalse(self.called() & {"npm", "node"})
                self.assertNotRegex(self.out, "NVIDIA|Node")
                self.assertEqual(sorted(p.name for p in self.services.iterdir()), ["speech", "voice"])
                self.assertIn('"listen_for_name": false', (self.home / "config/spor/settings.json").read_text())

    def test_a_choice_made_before_is_neither_asked_about_nor_changed(self):
        self.services.mkdir(parents=True)
        (self.services / "omlx.json").write_text('{"url": "http://localhost:9/v1", "model": "x"}')
        (self.services / "omlx.key").write_text("k")
        (self.services / "speech").write_text('{"service": "omlx", "model": "whisper"}')
        (self.home / "config/spor/settings.json").write_text('{"listen_for_name": false}')
        self.assertEqual(self.install(answers="n\n1\nn\n"), 0, self.out)
        self.assertIn("Where should speaking run?", self.out)
        self.assertNotIn("NVIDIA", self.out)
        self.assertIn("npm", self.called())
        self.assertIn("whisper", (self.services / "speech").read_text())

    def test_after_elsewhere_nothing_comes_even_if_the_name_is_listened_for(self):
        for args, answers in ((("--yes", "--no-models"), ""), ((), "n\n2\nn\n")):
            with self.subTest(args):
                shutil.rmtree(self.home / "config", ignore_errors=True)
                self.services.mkdir(parents=True)
                (self.services / "omlx.json").write_text('{"url": "http://localhost:9/v1", "model": "x"}')
                (self.services / "omlx.key").write_text("k")
                (self.services / "speech").write_text('{"service": "omlx", "model": "whisper"}')
                self.assertEqual(self.install(*args, answers=answers, SPOR_MODELS=str(self.home / "empty"), https_proxy="http://127.0.0.1:9"), 0, self.out)
                self.assertFalse(list(self.home.glob("empty/speech*")))
                self.assertFalse(self.called() & {"npm", "node"})
                self.assertRegex(self.out, "comes with the next start of Spor(.|\n)*Settings, Voice")
                self.assertNotIn('"listen_for_name": false', "".join(p.read_text() for p in self.home.glob("config/spor/settings.json")))

    def test_only_1_2_and_enter_are_answers(self):
        self.assertEqual(self.install(answers="n\nn\n22\n2\nn\n"), 0, self.out)
        self.assertEqual(self.out.count("Please type 1 or 2."), 2)
        self.assertFalse(self.called() & {"npm", "node"})
        shutil.rmtree(self.home / "config")
        self.install(answers="n\n")                              # the input ends at the question
        self.assertIn("npm", self.called())

    def test_one_part_that_cannot_be_had_does_not_take_the_others_along(self):
        blocked = self.home / "blocked"
        blocked.mkdir()
        (blocked / "onnxruntime.py").write_text("raise ImportError")
        self.assertEqual(self.install("--yes", NO_WHEEL="voice", PYTHONPATH=str(blocked)), 0, self.out)
        self.assertRegex(self.out, "✗ onnxruntime cannot be installed here. Without it: no listening on this computer")
        self.assertIn("✓ the phone link", self.out)
        self.assertNotIn("✓ listening", self.out)

    def test_the_systems_own_python_is_used_when_another_comes_first(self):
        other = self.bin / "python3"
        other.write_text(NO_GI)
        other.chmod(0o755)
        self.addCleanup(other.unlink)
        self.install("--yes")
        self.assertIn("✓ Python GObject", self.out)

    def test_an_environment_of_the_wrong_python_is_named_and_kept(self):
        venv, aside = self.root / ".venv", self.root / ".venv-aside"
        venv.rename(aside)
        self.addCleanup(aside.rename, venv)
        self.addCleanup(shutil.rmtree, venv)
        (venv / "bin").mkdir(parents=True)
        (venv / "bin/python").write_text(NO_GI)
        (venv / "bin/python").chmod(0o755)
        self.assertEqual(self.install("--yes"), 1)
        self.assertIn(f"rm -rf '{venv}'", self.out)
        self.assertTrue((venv / "bin/python").exists())
        self.assertNotIn("uv", self.called())


if __name__ == "__main__":
    unittest.main()
