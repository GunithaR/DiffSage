from pydantic import BaseModel


class Settings(BaseModel):
    provider: str
    ai_model: str
    credential_profile: str
    max_output_tokens: int
    max_diff_characters: int
    timeout: int
    max_retries: int
    log_level: str
    # Only for providers with a configurable server (openai-compatible).
    base_url: str | None = None
