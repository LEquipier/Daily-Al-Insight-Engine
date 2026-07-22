"""Configuration loading with environment-secret isolation."""

from pathlib import Path
from typing import Any, Dict, List

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field


REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-5.6-sol"
    openai_reasoning_effort: str = "medium"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-v4-flash"
    llm_provider_order: List[str] = Field(default_factory=lambda: ["openai", "deepseek"])
    report_timezone: str = "Asia/Shanghai"
    http_timeout_seconds: float = 20
    max_extraction_documents: int = 20
    min_chinese_share: float = 0.25
    max_domain_share: float = 0.30


def load_settings(env_file: Path = REPO_ROOT / ".env") -> Settings:
    import os

    load_dotenv(env_file, override=False)
    order = [x.strip() for x in os.getenv("LLM_PROVIDER_ORDER", "openai,deepseek").split(",") if x.strip()]
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-5.6-sol"),
        openai_reasoning_effort=os.getenv("OPENAI_REASONING_EFFORT", "medium"),
        deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"),
        llm_provider_order=order,
        report_timezone=os.getenv("REPORT_TIMEZONE", "Asia/Shanghai"),
        http_timeout_seconds=float(os.getenv("HTTP_TIMEOUT_SECONDS", "20")),
        max_extraction_documents=int(os.getenv("MAX_EXTRACTION_DOCUMENTS", "20")),
        min_chinese_share=float(os.getenv("MIN_CHINESE_SHARE", "0.25")),
        max_domain_share=float(os.getenv("MAX_DOMAIN_SHARE", "0.30")),
    )


def load_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"Expected an object in {path}")
    return payload


def load_sources(path: Path = REPO_ROOT / "config" / "sources.yaml") -> List[Dict[str, Any]]:
    sources = load_yaml(path).get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("config/sources.yaml: sources must be a list")
    return [source for source in sources if source.get("enabled", True)]


def load_taxonomy(path: Path = REPO_ROOT / "config" / "taxonomy.yaml") -> Dict[str, Any]:
    return load_yaml(path)
