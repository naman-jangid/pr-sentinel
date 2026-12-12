import pytest

from app.scanners.versions import get_scanner_versions

pytestmark = pytest.mark.scanners


async def test_all_scanners_are_installed_and_report_versions() -> None:
    versions = await get_scanner_versions(refresh=True)
    assert {name: check.status for name, check in versions.items()} == {
        "semgrep": "ok",
        "gitleaks": "ok",
        "osv_scanner": "ok",
        "guarddog": "ok",
    }
    assert all(check.version for check in versions.values())
