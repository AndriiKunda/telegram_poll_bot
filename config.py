from typing import Annotated, Any
from zoneinfo import ZoneInfo

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    bot_token: str
    owner_ids: Annotated[frozenset[int], NoDecode] = Field(
        validation_alias=AliasChoices("owner_ids", "admin_ids")
    )
    group_id: int | None = None
    timezone: str = "Europe/Kyiv"
    db_path: str = "data/bot.db"
    misfire_grace_seconds: int = Field(default=300, ge=0)
    max_poll_options: int = Field(default=12, ge=2)
    log_level: str = "INFO"

    @field_validator("owner_ids", mode="before")
    @classmethod
    def _split_owner_ids(cls, value: Any) -> Any:
        if isinstance(value, str):
            return frozenset(int(part) for part in value.split(",") if part.strip())
        if isinstance(value, int):
            return frozenset({value})
        return value

    @field_validator("group_id", mode="before")
    @classmethod
    def _empty_group_id(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("timezone")
    @classmethod
    def _check_timezone(cls, value: str) -> str:
        ZoneInfo(value)  # raises ZoneInfoNotFoundError for unknown names
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)
