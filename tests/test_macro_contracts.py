import pytest
from pydantic import ValidationError

from app.api.schemas.macro_request import MacroManualUpdate
from app.core.config import Settings


def test_manual_macro_currency_is_normalized_and_restricted():
    payload = MacroManualUpdate(currency="cad", cpi=2.4, cad_cpi_common=2.8)
    assert payload.currency == "CAD"
    with pytest.raises(ValidationError):
        MacroManualUpdate(currency="XYZ")


def test_production_configuration_fails_closed_without_identity_and_event_settings():
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql://user:pass@localhost/db",
            auth_enabled=True,
            oidc_issuer="https://identity.example/realms/tbd",
            oidc_jwks_url="https://identity.example/realms/tbd/protocol/openid-connect/certs",
            oidc_audience="",
            events_backend="log",
            fred_api_key="",
        )


def test_production_configuration_accepts_explicit_required_integrations():
    settings = Settings(
        app_env="production",
        database_url="postgresql://user:pass@localhost/db",
        auth_enabled=True,
        oidc_issuer="https://identity.example/realms/tbd",
        oidc_jwks_url="https://identity.example/realms/tbd/protocol/openid-connect/certs",
        oidc_audience="tradedbydesign-api",
        events_backend="dapr",
        fred_api_key="configured",
    )
    assert settings.events_backend == "dapr"


def test_manual_update_rejects_empty_and_currency_mismatched_indicators():
    with pytest.raises(ValidationError):
        MacroManualUpdate(currency="USD")
    with pytest.raises(ValidationError):
        MacroManualUpdate(currency="CAD", core_cpi=2.4)
    with pytest.raises(ValidationError):
        MacroManualUpdate(currency="EUR", cad_cpi_trim=2.4)
