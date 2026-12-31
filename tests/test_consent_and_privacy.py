"""Pruebas del gestor de permisos, consentimiento inicial y política de privacidad."""

from pathlib import Path

from reparar_usb.config import PRIVACY_POLICY_HTML, ConsentManager, UserConsent, resolve_asset_path


def test_hca3_logo_assets_exist() -> None:
    assert resolve_asset_path("logo_hca3_watermark.png").exists()
    assert resolve_asset_path("logo_hca3_icon.png").exists()
    assert resolve_asset_path("logo_hca3.ico").exists()


def test_consent_lifecycle_and_persistence(tmp_path: Path) -> None:
    mgr = ConsentManager(tmp_path)
    assert mgr.needs_acceptance() is True

    consent = UserConsent(
        accepted=True,
        allow_disk_diagnostics=True,
        allow_repair_with_confirmation=True,
        allow_online_agent_training=False,
    )
    mgr.save(consent)

    assert mgr.needs_acceptance() is False
    loaded = mgr.load()
    assert loaded.accepted is True
    assert loaded.allow_online_agent_training is False
    assert loaded.accepted_at != ""
    assert loaded.tutorial_completed is False

    mgr.mark_tutorial_completed()
    assert mgr.load().tutorial_completed is True


def test_privacy_policy_explicitly_states_zero_extraction_and_download_only() -> None:
    lowered = PRIVACY_POLICY_HTML.lower()
    assert "no se extrae" in lowered
    assert "descargar" in lowered
    assert "entrenar" in lowered
    assert "diagnóstico" in lowered
    assert "en ningún caso se envían archivos" in lowered
