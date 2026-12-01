"""docker-compose.yml mounts the figures directory at /workspace/figures."""

import os
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(shutil.which("docker") is None, reason="docker is not installed")


def compose_config(**extra: str) -> dict[str, object]:
    env = {
        **{k: v for k, v in os.environ.items() if k != "FIGURES_DIR"},
        "HOST_UID": "1000",
        "HOST_GID": "1000",
        "PAPERS_DIR": "/tmp/papers",
        "BIB_DIR": "/tmp/bib",
        "FONTS_DIR": "/tmp/fonts",
        **extra,
    }
    result = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        pytest.skip(f"docker compose config unavailable: {result.stderr.strip()}")
    return yaml.safe_load(result.stdout)  # type: ignore[no-any-return]


def figures_mount(config: dict[str, object]) -> dict[str, object]:
    services = config["services"]
    assert isinstance(services, dict)
    volumes = services["drafter"]["volumes"]
    mounts = [v for v in volumes if v["target"] == "/workspace/figures"]
    assert len(mounts) == 1
    return mounts[0]  # type: ignore[no-any-return]


def test_figures_dir_is_mounted_writable() -> None:
    mount = figures_mount(compose_config(FIGURES_DIR="/tmp/図 置き場"))
    assert mount["source"] == "/tmp/図 置き場"
    assert not mount.get("read_only")


def test_figures_default_is_repo_figures() -> None:
    mount = figures_mount(compose_config())
    source = unicodedata.normalize("NFC", str(mount["source"]))
    assert source == unicodedata.normalize("NFC", str(ROOT / "figures"))
