"""
AI Review schemas

定義 AI Review 的請求和回應模型。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# ==================== Input Schemas ====================


class DeviceReviewInput(BaseModel):
    """單台設備的審查資料（餵給 LLM）"""

    execution_id: str | None = Field(default=None, description="Execution UUID")
    hostname: str
    ip_address: str | None
    vendor: str | None
    hardware_type: str | None
    status: str  # completed, failed
    execution_duration: int | None
    retry_count: int = 0
    config_diff: str | None = None  # pre vs post diff (truncated)
    execution_output: str | None = None  # ansible/python stdout (truncated)
    error_message: str | None = None
    error_logs: str | None = None  # truncated


class AIReviewInput(BaseModel):
    """LLM 輸入資料"""

    task_name: str
    task_description: str | None
    script_content: str
    script_type: str
    total_devices: int
    executions: list[DeviceReviewInput]


# ==================== Output Schemas ====================


class AIReviewSummary(BaseModel):
    """審查總覽"""

    verdict: Literal["PASS", "PARTIAL", "FAIL"]
    confidence: int = Field(ge=0, le=100, description="AI 信心度 0-100")
    total_devices: int
    successful: int
    failed: int
    warnings: int = 0
    avg_execution_time: float | None = None


class ChangesOverview(BaseModel):
    """變更摘要"""

    script_purpose: str = Field(description="AI 推斷的腳本目的")
    expected_changes: list[str] = Field(default_factory=list)
    common_patterns: list[str] = Field(default_factory=list, description="常見的變更模式")
    unexpected_changes: list[str] = Field(default_factory=list)
    ignored_patterns: list[str] = Field(default_factory=list, description="被忽略的不重要變更")


class DeviceResult(BaseModel):
    """單台設備結果"""

    execution_id: str | None = Field(default=None, description="Execution UUID")
    hostname: str
    ip_address: str | None = None
    vendor: str | None = None
    status: Literal["success", "failed", "warning"]
    diff_summary: str = ""
    changes_validated: bool = True
    issues: list[str] = Field(default_factory=list)
    failure_reason: str | None = None
    warning_reason: str | None = None


class Recommendation(BaseModel):
    """建議"""

    severity: Literal["critical", "warning", "info"]
    category: str
    message: str
    affected_devices: list[str] = Field(default_factory=list)


class AIReviewMetadata(BaseModel):
    """Metadata"""

    generated_at: datetime
    model_used: str
    tokens_used: int
    review_duration_ms: int
    token_count_calls: int = 0
    token_count_total_ms: int = 0
    token_count_p95_ms: int | None = None
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    prompt_cache_fallback_used: bool = False


class AIReviewReport(BaseModel):
    """AI Review 完整報告"""

    summary: AIReviewSummary
    changes_overview: ChangesOverview
    device_results: dict[str, list[DeviceResult]] = Field(
        default_factory=lambda: {"successful": [], "failed": [], "warnings": []},
        description="按狀態分組的設備結果",
    )
    recommendations: list[Recommendation] = Field(default_factory=list)
    metadata: AIReviewMetadata


# ==================== API Schemas ====================


class AIReviewRequest(BaseModel):
    """AI Review 請求（目前不需要額外參數，保留擴充性）"""

    pass


class AIReviewResponse(BaseModel):
    """AI Review API 回應"""

    success: bool
    report: AIReviewReport | None = None
    message: str | None = None
