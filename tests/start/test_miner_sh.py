"""site/public/miner.sh with a real git remote and stand-ins for uv, curl and uname."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.start.conftest import ROOT

SCRIPT = ROOT / "site" / "public" / "miner.sh"
GIT = shutil.which("git")


def find_bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    # `bash` on a Windows PATH can be WSL's: take the one that comes with git, and not its wrapper
    # in bin, which puts the real tools before the stand-ins.
    here = [p / "usr" / "bin" / "bash.exe" for p in Path(GIT).parents] if GIT else []
    return next((str(p) for p in here if p.is_file()), None)


BASH = find_bash()
pytestmark = pytest.mark.skipif(not (BASH and GIT), reason="needs bash and git")

# `uv sync` makes the command that the script hands over to; that command only notes its call.
UV = """#!/bin/sh
echo "uv $*" >> "$CALLS"
mkdir -p .venv/bin
printf '#!/bin/sh\\necho "ledgerline $*" >> "$CALLS"\\n' > .venv/bin/ledgerline
chmod +x .venv/bin/ledgerline
"""
CURL = """#!/bin/sh
echo "curl $*" >> "$CALLS"
[ -z "$CURL_FAILS" ] || exit 22
while [ "$1" != -o ]; do shift; done
printf 'mkdir -p "$UV_INSTALL_DIR"; cp "$STUB_UV" "$UV_INSTALL_DIR/uv"; chmod +x "$UV_INSTALL_DIR/uv"' > "$2"
"""
UNAME = """#!/bin/sh
echo "uname $*" >> "$CALLS"
case "$1" in -s) echo "${OS_NAME:-Linux}" ;; -m) echo "${CPU:-x86_64}" ;; esac
"""


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        [GIT, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
         *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class Box:
    def __init__(self, tmp: Path) -> None:
        self.tmp, self.home, self.bin = tmp, tmp / "home", tmp / "bin"
        self.calls_file, self.remote = tmp / "calls", tmp / "remote"
        for d in (self.home, self.bin, self.remote / "ledgerline" / "start"):
            d.mkdir(parents=True)
        self.put("curl", CURL)
        self.put("uname", UNAME)
        (tmp / "uv-stub").write_text(UV, newline="\n")
        git("init", "-q", "-b", "main", cwd=self.remote)
        git("config", "uploadpack.allowFilter", "true", cwd=self.remote)
        self.publish("one")

    def put(self, name: str, text: str) -> None:
        (self.bin / name).write_text(text, newline="\n")
        (self.bin / name).chmod(0o755)

    def with_uv(self):
        self.put("uv", UV)
        return self

    def publish(self, text: str) -> str:
        (self.remote / "ledgerline" / "start" / "flow.py").write_text(text)
        git("add", "-A", cwd=self.remote)
        git("commit", "-qm", text, cwd=self.remote)
        return git("rev-parse", "HEAD", cwd=self.remote)

    @property
    def clone(self) -> Path:
        return self.home / "ledgerline"

    def head(self) -> str:
        return git("rev-parse", "HEAD", cwd=self.clone)

    def run(self, *args: str, script: bytes | None = None, **env: str):
        """As a person runs it: the script on standard input of `bash -s -- args`."""
        self.calls_file.write_text("")
        # The system's own folders stay, the PATH of this user does not: a real uv is not found.
        path = [str(self.bin), str(Path(GIT).parent)]
        path += ["/usr/bin", "/bin"] if os.name != "nt" else [str(Path(BASH).parent)]
        e = {k: v for k, v in os.environ.items() if not k.startswith("LEDGERLINE_")}
        e |= {"PATH": os.pathsep.join(path), "HOME": str(self.home), "CALLS": self.calls_file.as_posix(),
              "STUB_UV": (self.tmp / "uv-stub").as_posix(), "GIT_CONFIG_GLOBAL": os.devnull,
              "LEDGERLINE_REPO_URL": self.remote.as_uri(), **env}
        r = subprocess.run([BASH, "-s", "--", *args], input=script or SCRIPT.read_bytes(), env=e,
                           cwd=self.tmp, capture_output=True, check=False, timeout=60,
                           start_new_session=True)
        r.text = (r.stdout + r.stderr).decode()
        r.calls = [c for c in self.calls_file.read_text().splitlines() if not c.startswith("uname")]
        return r


@pytest.fixture
def box(tmp_path):
    return Box(tmp_path)


def test_a_first_run(box):
    r = box.run("--check-only")
    assert r.returncode == 0, r.text
    assert r.calls[0].startswith("curl -fsSL https://astral.sh/uv/install.sh")
    assert r.calls[1] == "uv sync --quiet --locked --no-dev --extra chain --extra claude"
    assert r.calls[2] == "ledgerline start --check-only"
    assert "https://astral.sh/uv" in r.text and "Cloning" in r.text
    assert box.head() == git("rev-parse", "HEAD", cwd=box.remote)


def test_a_second_run_updates_or_changes_nothing(box):
    box.run()
    before = box.head()
    r = box.run()
    assert "up to date" in r.text and box.head() == before
    assert not [c for c in r.calls if c.startswith("curl")]  # uv is there now
    new = box.publish("two")
    r = box.run()
    assert "Updated the code" in r.text and box.head() == new and r.calls[-1] == "ledgerline start"


def test_changes_of_the_user_are_never_overwritten(box):
    box.with_uv().run()
    mine = box.clone / "ledgerline" / "start" / "flow.py"
    mine.write_text("mine")
    box.publish("two")
    before = box.head()
    r = box.run()
    assert "changes of yours" in r.text and mine.read_text() == "mine" and box.head() == before
    assert r.calls[-1] == "ledgerline start"
    git("commit", "-qam", "mine", cwd=box.clone)
    before = box.head()
    r = box.run()
    assert "commits of yours" in r.text and box.head() == before
    git("checkout", "-qb", "work", cwd=box.clone)
    r = box.run()
    assert "not on the branch main" in r.text and box.head() == before


def test_settings_in_the_clone_survive_an_update(box):
    box.with_uv().run()
    (box.clone / "miner.env").write_text("KEEP=1\n")
    new = box.publish("two")
    box.run()
    assert box.head() == new and (box.clone / "miner.env").read_text() == "KEEP=1\n"


@pytest.mark.parametrize("what", ["folder", "file", "other clone"])
def test_a_folder_that_is_not_ours_is_left_alone(box, what):
    if what == "file":
        box.clone.write_text("notes")
    else:
        box.clone.mkdir()
        (box.clone / "notes.txt").write_text("mine")
    if what == "other clone":
        git("init", "-q", cwd=box.clone)
        git("remote", "add", "origin", "https://github.com/someone/else", cwd=box.clone)
    r = box.with_uv().run()
    assert r.returncode == 1 and "Nothing was changed" in r.text and not r.calls
    assert box.clone.is_file() or [p.name for p in box.clone.iterdir() if p.name != ".git"] == [
        "notes.txt"]


def test_no_network_goes_on_with_the_code_that_is_there(box):
    box.with_uv().run()
    box.remote.rename(box.tmp / "gone")
    r = box.run()
    assert r.returncode == 0 and "could not be reached" in r.text
    assert r.calls[-1] == "ledgerline start"


@pytest.mark.parametrize(("env", "words"), [
    ({"OS_NAME": "MINGW64_NT-10.0"}, "WSL2"), ({"OS_NAME": "FreeBSD"}, "FreeBSD"),
    ({"CPU": "armv7l"}, "armv7l")])
def test_systems_that_cannot_run_a_miner(box, env, words):
    r = box.run(**env)
    assert r.returncode == 1 and words in r.text and not r.calls and not box.clone.exists()


def test_a_failed_download_stops_before_the_clone(box):
    r = box.run(CURL_FAILS="1")
    assert r.returncode == 1 and "could not be downloaded" in r.text and not box.clone.exists()


def test_dry_run_changes_nothing(box):
    r = box.run("--dry-run")
    assert r.returncode == 0 and not r.calls and not any(box.home.iterdir())
    assert "clone" in r.text and "ask for a yes" in r.text
    box.with_uv().run()
    new = box.publish("two")
    r = box.run("--dry-run")
    assert r.calls == ["ledgerline start --dry-run"] and box.head() != new


def test_status_only_looks(box):
    r = box.run("--status")
    assert r.returncode == 1 and "no miner" in r.text and not r.calls
    box.with_uv().run()
    assert box.run("--status").calls == ["ledgerline start --status"]


def test_a_cut_download_runs_nothing(box):
    whole = SCRIPT.read_bytes().rstrip()
    cuts = [len(whole) - n for n in (1, 2, 4, 8, 12, 14, 40)]
    cuts += [i + 1 for i, c in enumerate(whole) if c == 10][20::12]
    for n in cuts:
        r = box.run(script=whole[:n] + b"\n")
        assert not r.calls and not any(box.home.iterdir()), (n, r.text)
        assert not box.calls_file.read_text(), n  # not even uname


def test_the_script_never_uses_sudo_unasked_and_is_plain_text():
    text = SCRIPT.read_text(encoding="utf-8")
    code = [s for s in text.splitlines() if not s.lstrip().startswith("#")]
    sudo = [s for s in code if "sudo" in s]
    assert sudo == ['  if [ "$(id -u)" != 0 ]; then install="sudo $install"; fi']
    body = text[text.index("get_git()"):text.index("get_uv()")]
    assert body.index('confirm "git is missing') < body.index("$install </dev/tty")
    assert text.isascii() and "\r" not in text and "eval" not in text


def test_a_clone_from_another_host_is_not_ours(box):
    """Its code would be fetched and run."""
    box.clone.mkdir()
    git("init", "-q", "-b", "main", cwd=box.clone)
    git("remote", "add", "origin", "https://evil.example/duongnq2798/ledgerline", cwd=box.clone)
    r = box.with_uv().run()
    assert r.returncode == 1 and "is not a clone of Ledgerline" in r.text and not r.calls


def test_a_clone_that_was_cut_off_is_finished(box):
    """git clears up after Ctrl-C, but not after a power cut: a remote and no commit yet."""
    box.clone.mkdir()
    git("init", "-q", "-b", "main", cwd=box.clone)
    git("remote", "add", "origin", box.remote.as_uri(), cwd=box.clone)
    r = box.with_uv().run()
    assert r.returncode == 0, r.text
    assert box.head() == git("rev-parse", "HEAD", cwd=box.remote) and r.calls[-1] == "ledgerline start"


def test_only_the_last_step_gets_the_model_key(box):
    note = 'echo "%s sees ${LEDGERLINE_VLM_API_KEY:-no key}" >> "$CALLS"\n'
    box.put("curl", CURL.replace("\n", "\n" + note % "curl", 1).replace(
        "> \"$2\"", "> \"$2\"\nprintf '\\n%s\\n' '" + (note % "installer").strip() + "' >> \"$2\""))
    (box.tmp / "uv-stub").write_text(UV.replace("\n", "\n" + note % "uv", 1).replace(
        'echo "ledgerline $*"', 'echo "ledgerline sees $LEDGERLINE_VLM_API_KEY"'), newline="\n")
    r = box.run(LEDGERLINE_VLM_API_KEY="sk-or-secret")
    assert r.returncode == 0, r.text
    assert [c for c in r.calls if " sees " in c] == [
        "curl sees no key", "installer sees no key", "uv sees no key", "ledgerline sees sk-or-secret"]
    assert "sk-or-secret" not in r.text


def test_a_folder_with_a_space(box):
    r = box.with_uv().run(LEDGERLINE_DIR=(box.tmp / "my miner").as_posix().replace("C:", "/c"))
    assert r.returncode == 0 and r.calls[-1] == "ledgerline start", r.text
    assert (box.tmp / "my miner" / "ledgerline").is_dir()


def test_an_unknown_option_changes_nothing(box):
    for option in ("--help", "--chek"):
        r = box.run(option)
        assert r.returncode == 1 and f"unknown option {option}" in r.text and "--status" in r.text
        assert not r.calls and not any(box.home.iterdir())


def test_the_script_knows_every_option_of_the_command():
    from ledgerline.cli import build_parser

    sub = next(a for a in build_parser()._actions if getattr(a, "choices", None))
    options = {o for a in sub.choices["start"]._actions for o in a.option_strings} - {"-h", "--help"}
    text = SCRIPT.read_text(encoding="utf-8")
    listed = text[text.index("The options:"):].split('"')[0].split()[2:]
    assert set(listed) == options
    for o in options:
        assert re.search(rf"^      ({o}\)|.*{o} \||.*\| {o}\))", text, re.MULTILINE), o


@pytest.mark.parametrize("answers", ["yy", "yn", "n"])
def test_git_on_a_machine_without_package_lists(tmp_path, answers):
    """Every command that runs was shown in a question first and got a yes."""
    text = SCRIPT.read_text(encoding="utf-8")
    functions = text[:text.index("# Everything above only defines")].replace("</dev/tty", "")
    fake = """
has() { [ "$1" = apt-get ]; }
uname() { echo Linux; }
id() { echo 1000; }
confirm() { echo "asked: $1"; a=${answers%"${answers#?}"}; answers=${answers#?}; [ "$a" = y ]; }
sudo() { echo "ran: sudo $*"; case "$*" in *update) lists=1 ;; *) [ "$lists" = 1 ] ;; esac; }
lists=0; answers=ANSWERS
get_git && echo "git is there"
""".replace("ANSWERS", answers)
    r = subprocess.run([BASH, "-s"], input=(functions + fake).encode(), capture_output=True,
                       check=False, cwd=tmp_path)
    said = r.stdout.decode()
    ran = [s[5:] for s in said.splitlines() if s.startswith("ran: ")]
    asked = [s for s in said.splitlines() if s.startswith("asked: ")]
    assert ran == ["sudo apt-get install -y git", "sudo apt-get update",
                   "sudo apt-get install -y git"][:{"yy": 3, "yn": 1, "n": 0}[answers]]
    assert all(any(c in q for q in asked) for c in ran)
    assert (r.returncode == 0) == (answers == "yy") == ("git is there" in said)
