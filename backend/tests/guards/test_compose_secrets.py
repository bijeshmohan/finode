"""Each container in compose.yaml gets only the settings it uses, so a break-in through one does not hand over the
others' secrets."""

import yaml

from finode.config import Settings
from tests.paths import REPO

SERVICES = yaml.safe_load((REPO / "compose.yaml").read_text())["services"]
BACKUP_KEYS = {"RESTIC_REPOSITORY", "RESTIC_PASSWORD", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"}


def given(service: str) -> set[str]:
    return set(SERVICES[service].get("environment") or {})


def test_no_container_gets_the_whole_env_file():
    assert [name for name, service in SERVICES.items() if "env_file" in service] == []


def test_the_api_gets_every_setting_it_has():
    """A setting that is missing here would be ignored on the server, however it is set in .env."""
    settings = {str(f.validation_alias or f"FINODE_{name.upper()}") for name, f in Settings.model_fields.items()}
    assert settings - given("app") == set()


def test_secrets_stay_where_they_are_used():
    assert not given("app") & BACKUP_KEYS
    assert given("backup") >= BACKUP_KEYS and not any("SUPABASE" in name for name in given("backup"))
    assert given("migrate") == {"FINODE_DATABASE_URL", "FINODE_TIMEZONE"}
    assert given("web") == set()


def test_every_container_is_locked_down():
    for name, service in SERVICES.items():
        assert service["cap_drop"] == ["ALL"], name
        assert service["security_opt"] == ["no-new-privileges:true"], name
        assert service.get("read_only") or name == "backup", f"{name} (the backup writes its dumps and restic's cache)"
