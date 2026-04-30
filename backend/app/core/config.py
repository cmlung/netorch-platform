"""
Application configuration
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings"""

    # Application
    app_name: str = "NetOrch"
    debug: bool = True
    app_timezone: str = "Asia/Taipei"

    # Database
    database_url: str = "postgresql+asyncpg://netorch:netorch@localhost:5432/netorch"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Security
    secret_key: str = "your-secret-key-change-this-in-production"
    encryption_key: str = "your-encryption-key-change-this-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours
    session_cookie_name: str = "netorch_session"
    session_cookie_secure: bool = False
    session_cookie_samesite: str = "lax"
    session_cookie_domain: str | None = None

    # CORS
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:3001"]

    # Frontend
    frontend_url: str = "http://localhost:3000"

    # RBAC
    rbac_enforcement_enabled: bool = True

    # Execution timeline observability
    execution_timeline_include_script_chunk: bool = False
    execution_timeline_error_message_max_length: int = 4000

    # Claude SDK (Anthropic)
    anthropic_auth_token: str | None = None
    anthropic_base_url: str | None = None
    anthropic_model: str = "us.anthropic.claude-opus-4-6-v1"
    # Opus 4.5 用於壓縮對話等輔助任務（目前環境不支援 Sonnet 4.6）
    anthropic_model_fast: str = "us.anthropic.claude-opus-4-5-20251101-v1:0"
    ai_tool_max_output_chars: int = 9999999999

    # AI Review 設定
    ai_review_context_window_tokens: int = 1000000  # Opus 4.6 context window (1M)
    ai_review_response_max_tokens: int = 128000  # Opus 4.6 max output tokens
    ai_review_token_guard_tokens: int = 4000  # 安全緩衝，避免貼齊上限
    ai_review_prompt_cache_enabled: bool = True  # 啟用 prompt caching
    ai_review_max_diff_chars: int = 2000  # 每台設備 diff 最大字元數
    ai_review_max_log_chars: int = 1500  # 每台設備 log 最大字元數

    # RAG Embedding 設定
    embedding_provider: str = "local"  # 目前僅支援 local
    embedding_model: str = "BAAI/bge-m3"  # 本地模型名稱
    embedding_dimensions: int = 1024  # BGE-M3 維度
    embedding_batch_size: int = 32  # 批次處理大小

    # Chunking 設定
    chunk_target_tokens: int = 500  # 目標 chunk 大小 (tokens)
    chunk_max_tokens: int = 1000  # 最大 chunk 大小 (tokens)
    chunk_overlap_tokens: int = 50  # chunk 重疊 tokens

    # Batch backup
    batch_timeout_seconds: int = 1800  # 30 min default, raise for 500+ device environments

    # Vector Search 設定
    vector_search_top_k: int = 50  # 預設回傳的相似 chunks 數量 (增加以覆蓋更多設備)
    vector_search_score_threshold: float = 0.45  # 相似度門檻 (BGE-M3 建議 0.45-0.5)

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)


settings = Settings()
