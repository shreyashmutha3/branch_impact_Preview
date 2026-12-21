"""Settings loader for the Branch Impact Preview web app.

Reads values from environment variables with an optional fallback to
webapp/.env (standard library only, no python-dotenv required).
Process environment variables always take precedence over .env.
"""
from dataclasses import dataclass
import os
from pathlib import Path

WEBAPP_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = WEBAPP_ROOT.parent
DEFAULT_ENV_FILE = WEBAPP_ROOT / ".env"


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


@dataclass(frozen=True)
class Settings:
    repo_path: str
    base_ref: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout_seconds: float

    @property
    def resolved_repo_path(self) -> Path | None:
        if not self.repo_path:
            return None
        path = Path(self.repo_path)
        if not path.is_absolute():
            path = (WEBAPP_ROOT / path).resolve()
        return path

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key and self.llm_model)


def load_settings(env_file: Path | None = None) -> Settings:
    file_values = _parse_env_file(env_file or DEFAULT_ENV_FILE)

    def get(name: str, default: str = "") -> str:
        if name in os.environ:
            return os.environ[name].strip()
        return file_values.get(name, default).strip()

    timeout_raw = get("LLM_TIMEOUT_SECONDS", "30")
    try:
        timeout = max(1.0, float(timeout_raw))
    except ValueError:
        timeout = 30.0

    return Settings(
        repo_path=get("REPO_PATH", ""),
        base_ref=get("BASE_REF", "HEAD") or "HEAD",
        llm_base_url=get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        llm_api_key=get("LLM_API_KEY", ""),
        llm_model=get("LLM_MODEL", "gpt-4o-mini"),
        llm_timeout_seconds=timeout,
    )
