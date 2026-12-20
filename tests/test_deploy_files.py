"""Guards for the CI-built-image deploy: compose tag variable, gated push, deploy script fallback."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_compose_uses_ghcr_image_with_tag_variable():
    text = (ROOT / "docker-compose.yml").read_text()
    images = re.findall(r"^\s+image: (ghcr\.io/devhamza246/askbase-app:\$\{ASKBASE_IMAGE_TAG:-local\})$", text, re.M)
    assert len(images) == 3  # bootstrap, api, ui share one image
    assert "askbase-app:latest" not in text


def test_ci_pushes_only_on_main_after_critical_gate():
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    gate = ci.index("Gate image (CRITICAL)")
    push = ci.index("Push image (commit SHA tag)")
    assert gate < push
    assert 'exit-code: "1"' in ci[gate:push]
    assert "github.ref == 'refs/heads/main'" in ci[push - 200 : push + 200]


def test_deploy_script_falls_back_to_local_build():
    sh = (ROOT / "scripts/deploy-server.sh").read_text()
    assert "ASKBASE_IMAGE_MODE" in sh and "--no-build" in sh and "--build" in sh
