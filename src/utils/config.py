from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Anthropic
    anthropic_api_key: str = Field(..., alias="ANTHROPIC_API_KEY")

    # Microsoft Teams
    azure_tenant_id: Optional[str] = Field(default=None, alias="AZURE_TENANT_ID")
    azure_client_id: Optional[str] = Field(default=None, alias="AZURE_CLIENT_ID")
    azure_client_secret: Optional[str] = Field(default=None, alias="AZURE_CLIENT_SECRET")

    # Zoom
    zoom_account_id: Optional[str] = Field(default=None, alias="ZOOM_ACCOUNT_ID")
    zoom_client_id: Optional[str] = Field(default=None, alias="ZOOM_CLIENT_ID")
    zoom_client_secret: Optional[str] = Field(default=None, alias="ZOOM_CLIENT_SECRET")

    # Output
    output_dir: Path = Field(default=Path("./output"), alias="OUTPUT_DIR")

    model_config = {"env_file": ".env", "populate_by_name": True}

    @property
    def teams_configured(self) -> bool:
        return all([self.azure_tenant_id, self.azure_client_id, self.azure_client_secret])

    @property
    def zoom_configured(self) -> bool:
        return all([self.zoom_account_id, self.zoom_client_id, self.zoom_client_secret])


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
