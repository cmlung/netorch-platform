"""
AI Review Service

提供 AI 審查執行結果的功能，分析 config diff 並生成報告。
"""

import json
import logging
import math
import time
from collections import Counter
from datetime import UTC, datetime
from statistics import mean
from typing import Any
from uuid import UUID

import anthropic
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.ai_review import AIReview
from app.models.execution import Execution
from app.models.execution_run import ExecutionRun
from app.schemas.ai_review import (
    AIReviewInput,
    AIReviewMetadata,
    AIReviewReport,
    AIReviewSummary,
    ChangesOverview,
    DeviceResult,
    DeviceReviewInput,
    Recommendation,
)
from app.services.anthropic_response_utils import collect_text_blocks
from app.services.config_service import ConfigService

logger = logging.getLogger(__name__)


AI_REVIEW_SYSTEM_PROMPT = """You are an expert network engineer AI assistant \
reviewing execution results of network automation scripts.

Your task is to analyze the execution and provide a structured review report.

## Script Types

You will review one of three script types (specified in the input):

1. **ios_command** - Direct CLI commands for network devices
   - Vendors: Cisco IOS/IOS-XE/NX-OS, Juniper JunOS, Arista EOS, etc.
   - Focus: interface configs, routing, ACLs, VLANs
   - Watch for: missing save commands, incomplete sequences, syntax errors

2. **python** - Python automation scripts (Netmiko, NAPALM, Nornir, etc.)
   - Focus: connection handling, config deployment logic, error handling
   - Watch for: silent failures, partial execution, unhandled exceptions

3. **ansible** - Ansible playbooks with network modules
   - Focus: task flow, handlers, variables, conditionals
   - Watch for: task ordering, missing handlers, idempotency issues

## Review Guidelines

1. **Understand the Script Purpose**
   - Analyze the script content to understand what changes it intended to make
   - Identify expected configuration patterns

2. **Validate Changes**
   - Compare the config diff against expected changes
   - Flag any unexpected or suspicious changes
   - Ignore non-significant changes like timestamps, last-modified dates, etc.

3. **Analyze Execution Output**
   - For successful executions, review the `execution_output` (stdout) to verify:
     - Ansible: PLAY RECAP shows ok/changed counts, no unexpected skips or ignores
     - Python: Script output confirms expected operations completed
   - A "completed" status does not always mean success — check output for silent failures

4. **Analyze Failures**
   - Categorize failure reasons (authentication, connectivity, syntax error, timeout, etc.)
   - Identify common failure patterns across devices

4. **Provide Actionable Recommendations**
   - Suggest fixes for failed devices
   - Highlight security or compliance concerns
   - Note any patterns that may indicate larger issues

## Non-significant Changes to Ignore
- Timestamps and dates in comments (e.g., "! Last configuration change at...")
- NTP sync timestamps
- Certificate expiry warnings (unless script is cert-related)
- Login banner timestamps
- SNMP uptime counters

## Verdict Criteria
- **PASS**: All devices succeeded with validated changes
- **PARTIAL**: Some devices failed OR some changes need review
- **FAIL**: Most devices failed OR critical issues detected

## Output Format
Respond ONLY with valid JSON. No markdown, no explanation, just the JSON object.
The JSON must match this exact structure:
{
  "summary": {
    "verdict": "PASS" | "PARTIAL" | "FAIL",
    "confidence": 0-100,
    "total_devices": number,
    "successful": number,
    "failed": number,
    "warnings": number,
    "avg_execution_time": number | null
  },
  "changes_overview": {
    "script_purpose": "string describing what the script does",
    "expected_changes": ["list", "of", "expected", "changes"],
    "common_patterns": ["patterns", "observed", "in", "successful", "devices"],
    "unexpected_changes": ["any", "unexpected", "changes"],
    "ignored_patterns": ["patterns", "ignored", "as", "non-significant"]
  },
  "device_results": {
    "successful": [
      {
        "execution_id": "execution uuid or null",
        "hostname": "device hostname",
        "ip_address": "ip address or null",
        "vendor": "vendor name or null",
        "status": "success",
        "diff_summary": "brief summary of config changes",
        "changes_validated": true,
        "issues": [],
        "failure_reason": null,
        "warning_reason": null
      }
    ],
    "failed": [
      {
        "execution_id": "execution uuid or null",
        "hostname": "device hostname",
        "ip_address": "ip address or null",
        "vendor": "vendor name or null",
        "status": "failed",
        "diff_summary": "",
        "changes_validated": false,
        "issues": ["list of issues"],
        "failure_reason": "reason for failure",
        "warning_reason": null
      }
    ],
    "warnings": [
      {
        "execution_id": "execution uuid or null",
        "hostname": "device hostname",
        "ip_address": "ip address or null",
        "vendor": "vendor name or null",
        "status": "warning",
        "diff_summary": "brief summary",
        "changes_validated": false,
        "issues": ["list of concerns"],
        "failure_reason": null,
        "warning_reason": "reason for warning"
      }
    ]
  },
  "recommendations": [
    {
      "severity": "critical" | "warning" | "info",
      "category": "security" | "configuration" | "performance" | "compliance",
      "message": "recommendation message",
      "affected_devices": ["hostname1", "hostname2"]
    }
  ]
}

IMPORTANT:
- Preserve and return "execution_id" from input for every device result whenever available.
- Every device in device_results MUST have all fields, especially "status".
"""


class AIReviewService:
    """AI Review 服務"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_auth_token,
            base_url=settings.anthropic_base_url,
        )
        self.config_service = ConfigService(db)
        self._token_count_durations_ms: list[float] = []
        self._prompt_cache_fallback_used = False
        self._prompt_cache_supported: bool | None = None

    async def get_existing_review(self, run_id: UUID) -> AIReviewReport | None:
        """
        取得已存在的 AI Review 報告

        Args:
            run_id: Execution Run UUID

        Returns:
            AIReviewReport 或 None（如果不存在）
        """
        result = await self.db.execute(
            select(AIReview).where(AIReview.run_id == run_id)
        )
        ai_review = result.scalar_one_or_none()

        if not ai_review:
            return None

        # 從資料庫重建報告
        report_data = ai_review.report

        # 處理 device_results（加入預設值以防 LLM 漏掉欄位）
        device_results = report_data.get("device_results", {})
        processed_results = {
            "successful": [
                DeviceResult(**self._normalize_device_result(d, "success"))
                for d in device_results.get("successful", [])
            ],
            "failed": [
                DeviceResult(**self._normalize_device_result(d, "failed"))
                for d in device_results.get("failed", [])
            ],
            "warnings": [
                DeviceResult(**self._normalize_device_result(d, "warning"))
                for d in device_results.get("warnings", [])
            ],
        }

        return AIReviewReport(
            summary=AIReviewSummary(**report_data["summary"]),
            changes_overview=ChangesOverview(**report_data["changes_overview"]),
            device_results=processed_results,
            recommendations=[
                Recommendation(**r) for r in report_data.get("recommendations", [])
            ],
            metadata=AIReviewMetadata(**report_data["metadata"]),
        )

    async def generate_review(
        self,
        run_id: UUID,
        user_id: UUID,
        force_regenerate: bool = False,
    ) -> AIReviewReport:
        """
        生成 AI Review 報告

        Args:
            run_id: Execution Run UUID
            user_id: 觸發生成的使用者 ID
            force_regenerate: 是否強制重新生成（忽略已存在的報告）

        Returns:
            AIReviewReport 結構化報告
        """
        # 檢查是否已有報告
        if not force_regenerate:
            existing = await self.get_existing_review(run_id)
            if existing:
                logger.info(f"Returning existing AI Review for run_id={run_id}")
                return existing

        start_time = time.time()

        # 1. 收集完整 review 資料（不截斷）
        review_input = await self._collect_review_data(run_id)
        self._token_count_durations_ms = []
        self._prompt_cache_fallback_used = False
        self._prompt_cache_supported = None

        # 2. 依 token 預算分批
        execution_batches = await self._split_review_batches(review_input)
        logger.info(
            "AI Review 分批開始: run_id=%s, total_devices=%s, batch_count=%s",
            run_id,
            len(review_input.executions),
            len(execution_batches),
        )

        # 3. 每批呼叫 LLM
        batch_reports: list[AIReviewReport] = []
        batch_sizes: list[int] = []
        total_tokens_used = 0
        total_cache_creation_tokens = 0
        total_cache_read_tokens = 0

        for batch_index, batch_executions in enumerate(execution_batches, start=1):
            batch_input = self._build_batch_input(review_input, batch_executions)
            batch_report = await self._generate_batch_review(batch_input)
            batch_reports.append(batch_report)
            batch_sizes.append(len(batch_executions))
            total_tokens_used += batch_report.metadata.tokens_used
            total_cache_creation_tokens += batch_report.metadata.cache_creation_input_tokens
            total_cache_read_tokens += batch_report.metadata.cache_read_input_tokens

            logger.info(
                "AI Review 批次完成: run_id=%s, batch=%s/%s, devices=%s, verdict=%s, tokens=%s",
                run_id,
                batch_index,
                len(execution_batches),
                len(batch_executions),
                batch_report.summary.verdict,
                batch_report.metadata.tokens_used,
            )

        # 4. deterministic 合併批次結果
        duration_ms = int((time.time() - start_time) * 1000)
        token_count_calls, token_count_total_ms, token_count_p95_ms = (
            self._calculate_token_count_metrics()
        )
        report = self._merge_batch_reports(
            full_input=review_input,
            batch_reports=batch_reports,
            batch_sizes=batch_sizes,
            total_tokens_used=total_tokens_used,
            duration_ms=duration_ms,
            token_count_calls=token_count_calls,
            token_count_total_ms=token_count_total_ms,
            token_count_p95_ms=token_count_p95_ms,
            total_cache_creation_tokens=total_cache_creation_tokens,
            total_cache_read_tokens=total_cache_read_tokens,
            prompt_cache_fallback_used=self._prompt_cache_fallback_used,
        )

        logger.info(
            f"AI Review 完成: run_id={run_id}, verdict={report.summary.verdict}, "
            f"tokens={report.metadata.tokens_used}, duration={duration_ms}ms"
        )
        logger.info(
            "AI Review token-count 指標: run_id=%s, calls=%s, total_ms=%s, p95_ms=%s",
            run_id,
            report.metadata.token_count_calls,
            report.metadata.token_count_total_ms,
            report.metadata.token_count_p95_ms,
        )
        logger.info(
            "AI Review prompt-cache 指標: run_id=%s, cache_create_tokens=%s, "
            "cache_read_tokens=%s, fallback_used=%s",
            run_id,
            report.metadata.cache_creation_input_tokens,
            report.metadata.cache_read_input_tokens,
            report.metadata.prompt_cache_fallback_used,
        )

        # 儲存報告到資料庫
        await self._save_review(
            run_id=run_id,
            user_id=user_id,
            report=report,
        )

        return report

    def _build_batch_input(
        self,
        full_input: AIReviewInput,
        batch_executions: list[DeviceReviewInput],
    ) -> AIReviewInput:
        """建立單一批次的 LLM 輸入"""
        return AIReviewInput(
            task_name=full_input.task_name,
            task_description=full_input.task_description,
            script_content=full_input.script_content,
            script_type=full_input.script_type,
            total_devices=len(batch_executions),
            executions=batch_executions,
        )

    async def _generate_batch_review(self, batch_input: AIReviewInput) -> AIReviewReport:
        """呼叫單一批次 LLM 並回傳標準化報告"""
        batch_start_time = time.time()
        response: anthropic.types.Message | None = None

        try:
            response = await self._create_llm_batch_response(
                batch_input=batch_input,
                enable_prompt_cache=settings.ai_review_prompt_cache_enabled,
            )
        except Exception as e:
            logger.error(f"AI batch request failed: {e}")
            return self._create_fallback_report(
                review_input=batch_input,
                error_message=f"AI request failed: {str(e)}",
                start_time=batch_start_time,
                response=None,
            )

        try:
            response_text = self._extract_response_text(response)
            report_data = json.loads(response_text)
        except (ValueError, json.JSONDecodeError) as e:
            logger.error(f"Failed to parse AI batch response: {e}")
            return self._create_fallback_report(
                review_input=batch_input,
                error_message=str(e),
                start_time=batch_start_time,
                response=response,
            )

        duration_ms = int((time.time() - batch_start_time) * 1000)
        if not isinstance(report_data, dict):
            logger.error("AI response is valid JSON but not a dict: %s", type(report_data).__name__)
            return self._create_fallback_report(
                review_input=batch_input,
                error_message=f"AI response is {type(report_data).__name__}, expected dict",
                start_time=batch_start_time,
                response=response,
            )
        try:
            return self._build_report_from_data(
                report_data=report_data,
                response=response,
                duration_ms=duration_ms,
            )
        except (KeyError, TypeError, ValidationError) as e:
            logger.error("AI response JSON schema mismatch: %s", e)
            return self._create_fallback_report(
                review_input=batch_input,
                error_message=f"AI response schema mismatch: {e}",
                start_time=batch_start_time,
                response=response,
            )

    async def _create_llm_batch_response(
        self,
        batch_input: AIReviewInput,
        enable_prompt_cache: bool,
    ) -> anthropic.types.Message:
        """建立單批 LLM 請求，必要時自動降級關閉 prompt cache 重試"""
        use_prompt_cache = enable_prompt_cache and self._prompt_cache_supported is not False
        message_content = self._build_batch_message_content(
            batch_input=batch_input,
            enable_prompt_cache=use_prompt_cache,
        )

        try:
            response = await self._request_batch_completion(message_content)
            if use_prompt_cache:
                self._prompt_cache_supported = True
            return response
        except Exception as exc:
            if use_prompt_cache and self._is_prompt_cache_unsupported_error(exc):
                logger.warning(
                    "AI Review prompt cache 不支援，降級為非 cache 模式重試: error=%s",
                    exc,
                )
                self._prompt_cache_fallback_used = True
                self._prompt_cache_supported = False
                message_content = self._build_batch_message_content(
                    batch_input=batch_input,
                    enable_prompt_cache=False,
                )
                return await self._request_batch_completion(message_content)
            raise

    async def _request_batch_completion(
        self,
        message_content: list[dict[str, Any]],
    ) -> anthropic.types.Message:
        """送出單批 LLM completion 請求（async streaming 避免阻塞 event loop）"""
        async with self.client.messages.stream(
            model=settings.anthropic_model,
            max_tokens=settings.ai_review_response_max_tokens,
            system=AI_REVIEW_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": message_content}],
        ) as stream:
            return await stream.get_final_message()

    @staticmethod
    def _is_prompt_cache_unsupported_error(error: Exception) -> bool:
        """判斷是否為 cache_control 不支援類型錯誤"""
        message = str(error).lower()
        indicators = (
            "cache_control",
            "prompt cache",
            "cache is not supported",
            "unknown field",
            "unsupported",
        )
        return "cache" in message and any(item in message for item in indicators)

    @staticmethod
    def _extract_response_text(response: anthropic.types.Message) -> str:
        """清理並取得 LLM JSON 回應文字"""
        if not response.content:
            raise ValueError("Empty content from AI model response")

        text_blocks = collect_text_blocks(response.content)
        if not text_blocks:
            first_block = response.content[0]
            raise ValueError(f"Unexpected response block type: {type(first_block).__name__}")

        response_text = "".join(text_blocks)
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            lines = [line for line in lines if not line.startswith("```")]
            response_text = "\n".join(lines)
        return response_text

    def _build_report_from_data(
        self,
        report_data: dict[str, Any],
        response: anthropic.types.Message,
        duration_ms: int,
    ) -> AIReviewReport:
        """從 LLM JSON 建構單一批次報告"""
        device_results = report_data.get("device_results", {})
        processed_results = {
            "successful": [
                DeviceResult(**self._normalize_device_result(d, "success"))
                for d in device_results.get("successful", [])
            ],
            "failed": [
                DeviceResult(**self._normalize_device_result(d, "failed"))
                for d in device_results.get("failed", [])
            ],
            "warnings": [
                DeviceResult(**self._normalize_device_result(d, "warning"))
                for d in device_results.get("warnings", [])
            ],
        }

        input_tokens = getattr(response.usage, "input_tokens", 0)
        output_tokens = getattr(response.usage, "output_tokens", 0)
        cache_creation_input_tokens = getattr(response.usage, "cache_creation_input_tokens", 0)
        cache_read_input_tokens = getattr(response.usage, "cache_read_input_tokens", 0)

        return AIReviewReport(
            summary=AIReviewSummary(**report_data["summary"]),
            changes_overview=ChangesOverview(**report_data["changes_overview"]),
            device_results=processed_results,
            recommendations=[Recommendation(**r) for r in report_data.get("recommendations", [])],
            metadata=AIReviewMetadata(
                generated_at=datetime.now(UTC),
                model_used=settings.anthropic_model,
                tokens_used=input_tokens + output_tokens,
                review_duration_ms=duration_ms,
                cache_creation_input_tokens=cache_creation_input_tokens,
                cache_read_input_tokens=cache_read_input_tokens,
            ),
        )

    @staticmethod
    def _build_batch_fixed_prefix_text(batch_input: AIReviewInput) -> str:
        """建立固定前綴（適合 prompt caching）"""
        task_description = batch_input.task_description or "(none)"
        return (
            f"## Task Name: {batch_input.task_name}\n"
            f"## Task Description: {task_description}\n\n"
            f"## Script Type: {batch_input.script_type}\n\n"
            f"## Script Content:\n```\n{batch_input.script_content}\n```\n\n"
            "## Execution Data (JSON):\n"
        )

    @staticmethod
    def _build_batch_execution_data_text(batch_input: AIReviewInput) -> str:
        """建立每批次動態 execution 區段"""
        payload = {
            "total_devices": batch_input.total_devices,
            "executions": [execution.model_dump() for execution in batch_input.executions],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @staticmethod
    def _build_prompt_cache_control() -> dict[str, str]:
        """
        建立 cache_control 區塊

        AWS Bedrock Claude（InvokeModel / Anthropic Messages）官方範例使用：
        {"type": "ephemeral"}
        """
        return {"type": "ephemeral"}

    def _build_batch_message_content(
        self,
        batch_input: AIReviewInput,
        enable_prompt_cache: bool,
    ) -> list[dict[str, Any]]:
        """建立單批 user message blocks（固定前綴 + 動態 execution 區段）"""
        fixed_prefix_block: dict[str, Any] = {
            "type": "text",
            "text": self._build_batch_fixed_prefix_text(batch_input),
        }
        if enable_prompt_cache:
            fixed_prefix_block["cache_control"] = self._build_prompt_cache_control()

        return [
            fixed_prefix_block,
            {
                "type": "text",
                "text": self._build_batch_execution_data_text(batch_input),
            },
        ]

    def _calculate_token_count_metrics(self) -> tuple[int, int, int | None]:
        """回傳 token counting 監控指標：calls、total_ms、p95_ms"""
        calls = len(self._token_count_durations_ms)
        if calls == 0:
            return 0, 0, None

        total_ms = int(round(sum(self._token_count_durations_ms)))
        sorted_durations = sorted(self._token_count_durations_ms)
        p95_index = max(0, math.ceil(calls * 0.95) - 1)
        p95_ms = int(round(sorted_durations[p95_index]))
        return calls, total_ms, p95_ms

    async def _count_tokens_with_timing(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
    ) -> Any:
        """呼叫 count_tokens 並記錄耗時"""
        start = time.perf_counter()
        try:
            return await self.client.messages.count_tokens(
                model=model,
                system=system,
                messages=messages,
            )
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            self._token_count_durations_ms.append(duration_ms)

    @staticmethod
    def _calculate_batch_input_token_budget() -> int:
        """
        計算單批可用的 input token 預算

        budget = context_window - response_max_tokens - guard_tokens
        """
        context_window = settings.ai_review_context_window_tokens
        response_max_tokens = settings.ai_review_response_max_tokens
        guard_tokens = settings.ai_review_token_guard_tokens
        input_budget = context_window - response_max_tokens - guard_tokens
        if input_budget <= 0:
            raise ValueError(
                "Invalid AI review token budget configuration: "
                f"context_window={context_window}, "
                f"response_max_tokens={response_max_tokens}, "
                f"guard_tokens={guard_tokens}"
            )
        return input_budget

    async def _count_batch_input_tokens(self, batch_input: AIReviewInput) -> int:
        """使用 Claude SDK count_tokens 計算單批 input tokens"""
        message_content = self._build_batch_message_content(
            batch_input=batch_input,
            enable_prompt_cache=False,
        )
        response = await self._count_tokens_with_timing(
            model=settings.anthropic_model,
            system=AI_REVIEW_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": message_content}],
        )
        input_tokens = getattr(response, "input_tokens", None)
        if not isinstance(input_tokens, int) or input_tokens <= 0:
            raise ValueError(f"Invalid count_tokens response: input_tokens={input_tokens}")
        return input_tokens

    async def _count_range_tokens(
        self,
        review_input: AIReviewInput,
        start: int,
        end: int,
        token_cache: dict[tuple[int, int], int],
    ) -> int:
        """計算 executions[start:end] 的 input token，並做快取"""
        cache_key = (start, end)
        cached = token_cache.get(cache_key)
        if cached is not None:
            return cached

        batch_input = self._build_batch_input(
            review_input,
            review_input.executions[start:end],
        )
        input_tokens = await self._count_batch_input_tokens(batch_input)
        token_cache[cache_key] = input_tokens
        return input_tokens

    async def _find_max_fitting_batch_end(
        self,
        review_input: AIReviewInput,
        start: int,
        input_budget: int,
        token_cache: dict[tuple[int, int], int],
    ) -> int:
        """
        用二分搜尋找出從 start 開始，在 input_budget 內可容納的最大 end（不含）

        保證回傳值 >= start + 1。
        """
        total = len(review_input.executions)
        single_tokens = await self._count_range_tokens(
            review_input=review_input,
            start=start,
            end=start + 1,
            token_cache=token_cache,
        )
        if single_tokens > input_budget:
            logger.warning(
                "AI Review 單台設備已超過 token 預算，改為單台一批: "
                "execution_id=%s, tokens=%s, budget=%s",
                review_input.executions[start].execution_id,
                single_tokens,
                input_budget,
            )
            return start + 1

        low = start + 1
        high = total
        best_end = start + 1
        while low <= high:
            mid = (low + high) // 2
            candidate_tokens = await self._count_range_tokens(
                review_input=review_input,
                start=start,
                end=mid,
                token_cache=token_cache,
            )
            if candidate_tokens <= input_budget:
                best_end = mid
                low = mid + 1
            else:
                high = mid - 1

        return best_end

    async def _split_review_batches(
        self, review_input: AIReviewInput,
    ) -> list[list[DeviceReviewInput]]:
        """依 count_tokens + token 預算切分 executions 批次（不採樣）"""
        if not review_input.executions:
            return []

        self._token_count_durations_ms = []
        input_budget = self._calculate_batch_input_token_budget()
        token_cache: dict[tuple[int, int], int] = {}
        batches: list[list[DeviceReviewInput]] = []
        start = 0
        total = len(review_input.executions)

        try:
            # 快速路徑：若全量可容納，直接單批返回，避免額外二分計數呼叫
            full_tokens = await self._count_range_tokens(
                review_input=review_input,
                start=0,
                end=total,
                token_cache=token_cache,
            )
            if full_tokens <= input_budget:
                return [review_input.executions]

            while start < total:
                end = await self._find_max_fitting_batch_end(
                    review_input=review_input,
                    start=start,
                    input_budget=input_budget,
                    token_cache=token_cache,
                )
                batches.append(review_input.executions[start:end])
                start = end
        except Exception as e:
            logger.exception(
                "AI Review count_tokens 分批失敗，改用單台一批 fallback: run_devices=%s, error=%s",
                total,
                e,
            )
            return [[execution] for execution in review_input.executions]

        return batches

    def _merge_batch_reports(
        self,
        full_input: AIReviewInput,
        batch_reports: list[AIReviewReport],
        batch_sizes: list[int],
        total_tokens_used: int,
        duration_ms: int,
        token_count_calls: int = 0,
        token_count_total_ms: int = 0,
        token_count_p95_ms: int | None = None,
        total_cache_creation_tokens: int | None = None,
        total_cache_read_tokens: int | None = None,
        prompt_cache_fallback_used: bool = False,
    ) -> AIReviewReport:
        """以 deterministic 規則合併多批次報告"""
        if total_cache_creation_tokens is None:
            total_cache_creation_tokens = sum(
                report.metadata.cache_creation_input_tokens for report in batch_reports
            )
        if total_cache_read_tokens is None:
            total_cache_read_tokens = sum(
                report.metadata.cache_read_input_tokens for report in batch_reports
            )

        execution_map: dict[str, DeviceReviewInput] = {}
        hostname_index: dict[tuple[str, str | None], list[str]] = {}
        for execution in full_input.executions:
            if not execution.execution_id:
                continue
            execution_map[execution.execution_id] = execution
            key = (execution.hostname, execution.ip_address)
            hostname_index.setdefault(key, []).append(execution.execution_id)

        merged_device_map: dict[str, DeviceResult] = {}
        for report in batch_reports:
            for group in ("successful", "failed", "warnings"):
                for device_result in report.device_results.get(group, []):
                    execution_id = self._resolve_execution_id(
                        device_result=device_result,
                        execution_map=execution_map,
                        hostname_index=hostname_index,
                    )
                    if not execution_id:
                        continue

                    canonical = execution_map[execution_id]
                    normalized = DeviceResult(
                        execution_id=execution_id,
                        hostname=canonical.hostname,
                        ip_address=canonical.ip_address,
                        vendor=canonical.vendor,
                        status=device_result.status,
                        diff_summary=device_result.diff_summary,
                        changes_validated=device_result.changes_validated,
                        issues=device_result.issues,
                        failure_reason=device_result.failure_reason,
                        warning_reason=device_result.warning_reason,
                    )

                    existing = merged_device_map.get(execution_id)
                    if existing is None:
                        merged_device_map[execution_id] = normalized
                    else:
                        merged_device_map[execution_id] = self._merge_device_result(
                            existing,
                            normalized,
                        )

        # coverage 補齊：若 LLM 漏掉設備，使用 execution 原始狀態補回
        for execution in full_input.executions:
            if not execution.execution_id:
                continue
            if execution.execution_id not in merged_device_map:
                merged_device_map[execution.execution_id] = self._create_default_device_result(
                    execution
                )

        grouped_results = {"successful": [], "failed": [], "warnings": []}
        for execution in full_input.executions:
            if not execution.execution_id:
                continue
            result = merged_device_map[execution.execution_id]
            if result.status == "success":
                grouped_results["successful"].append(result)
            elif result.status == "failed":
                grouped_results["failed"].append(result)
            else:
                grouped_results["warnings"].append(result)

        script_purposes = [
            report.changes_overview.script_purpose
            for report in batch_reports
            if report.changes_overview.script_purpose
        ]
        merged_changes_overview = ChangesOverview(
            script_purpose=self._pick_most_common_text(script_purposes, fallback=""),
            expected_changes=self._merge_string_lists(
                [report.changes_overview.expected_changes for report in batch_reports]
            ),
            common_patterns=self._merge_string_lists(
                [report.changes_overview.common_patterns for report in batch_reports]
            ),
            unexpected_changes=self._merge_string_lists(
                [report.changes_overview.unexpected_changes for report in batch_reports]
            ),
            ignored_patterns=self._merge_string_lists(
                [report.changes_overview.ignored_patterns for report in batch_reports]
            ),
        )

        merged_recommendations = self._merge_recommendations(batch_reports)
        failed = len(grouped_results["failed"])
        warnings = len(grouped_results["warnings"])
        successful = len(grouped_results["successful"])
        total_devices = len(full_input.executions)
        unvalidated_count = sum(
            1
            for result in (
                grouped_results["successful"]
                + grouped_results["failed"]
                + grouped_results["warnings"]
            )
            if not result.changes_validated
        )
        critical_count = sum(1 for rec in merged_recommendations if rec.severity == "critical")

        durations = [
            e.execution_duration
            for e in full_input.executions
            if e.execution_duration is not None
        ]
        avg_execution_time = float(mean(durations)) if durations else None
        weighted_confidence = self._calculate_weighted_confidence(batch_reports, batch_sizes)

        summary = AIReviewSummary(
            verdict=self._compute_deterministic_verdict(
                total_devices=total_devices,
                failed=failed,
                warnings=warnings,
                critical_count=critical_count,
                unvalidated_count=unvalidated_count,
            ),
            confidence=weighted_confidence,
            total_devices=total_devices,
            successful=successful,
            failed=failed,
            warnings=warnings,
            avg_execution_time=avg_execution_time,
        )

        return AIReviewReport(
            summary=summary,
            changes_overview=merged_changes_overview,
            device_results=grouped_results,
            recommendations=merged_recommendations,
            metadata=AIReviewMetadata(
                generated_at=datetime.now(UTC),
                model_used=settings.anthropic_model,
                tokens_used=total_tokens_used,
                review_duration_ms=duration_ms,
                token_count_calls=token_count_calls,
                token_count_total_ms=token_count_total_ms,
                token_count_p95_ms=token_count_p95_ms,
                cache_creation_input_tokens=total_cache_creation_tokens,
                cache_read_input_tokens=total_cache_read_tokens,
                prompt_cache_fallback_used=prompt_cache_fallback_used,
            ),
        )

    @staticmethod
    def _resolve_execution_id(
        device_result: DeviceResult,
        execution_map: dict[str, DeviceReviewInput],
        hostname_index: dict[tuple[str, str | None], list[str]],
    ) -> str | None:
        """優先用 execution_id 對位；沒有時退回 hostname+ip（僅唯一匹配）"""
        if device_result.execution_id and device_result.execution_id in execution_map:
            return device_result.execution_id

        key = (device_result.hostname, device_result.ip_address)
        matched = hostname_index.get(key, [])
        if len(matched) == 1:
            return matched[0]
        return None

    @staticmethod
    def _merge_device_result(existing: DeviceResult, incoming: DeviceResult) -> DeviceResult:
        """合併同一 execution 的重複結果，採用固定優先序"""
        priority = {"success": 1, "warning": 2, "failed": 3}

        preferred = incoming
        if priority.get(existing.status, 0) >= priority.get(incoming.status, 0):
            preferred = existing

        issues = list(dict.fromkeys(existing.issues + incoming.issues))
        status = preferred.status

        failure_reason = existing.failure_reason or incoming.failure_reason
        warning_reason = existing.warning_reason or incoming.warning_reason
        if status == "failed":
            warning_reason = None
        elif status == "warning":
            failure_reason = None
        else:
            failure_reason = None
            warning_reason = None

        return DeviceResult(
            execution_id=existing.execution_id or incoming.execution_id,
            hostname=existing.hostname,
            ip_address=existing.ip_address,
            vendor=existing.vendor,
            status=status,
            diff_summary=preferred.diff_summary or existing.diff_summary or incoming.diff_summary,
            changes_validated=existing.changes_validated and incoming.changes_validated,
            issues=issues,
            failure_reason=failure_reason,
            warning_reason=warning_reason,
        )

    @staticmethod
    def _create_default_device_result(execution: DeviceReviewInput) -> DeviceResult:
        """當 LLM 漏掉設備時，使用 execution 原始狀態建立預設結果"""
        if execution.status == "failed":
            return DeviceResult(
                execution_id=execution.execution_id,
                hostname=execution.hostname,
                ip_address=execution.ip_address,
                vendor=execution.vendor,
                status="failed",
                diff_summary="",
                changes_validated=False,
                issues=[execution.error_message] if execution.error_message else [],
                failure_reason=execution.error_message or "Execution failed",
                warning_reason=None,
            )

        if execution.status == "completed":
            return DeviceResult(
                execution_id=execution.execution_id,
                hostname=execution.hostname,
                ip_address=execution.ip_address,
                vendor=execution.vendor,
                status="success",
                diff_summary="No AI output for this device",
                changes_validated=True,
                issues=[],
                failure_reason=None,
                warning_reason=None,
            )

        return DeviceResult(
            execution_id=execution.execution_id,
            hostname=execution.hostname,
            ip_address=execution.ip_address,
            vendor=execution.vendor,
            status="warning",
            diff_summary="",
            changes_validated=False,
            issues=[f"Execution status: {execution.status}"],
            failure_reason=None,
            warning_reason=f"Execution status: {execution.status}",
        )

    @staticmethod
    def _merge_string_lists(values: list[list[str]]) -> list[str]:
        """合併多個字串列表並去重，保留首次出現順序"""
        merged: list[str] = []
        seen: set[str] = set()
        for items in values:
            for item in items:
                if item in seen:
                    continue
                seen.add(item)
                merged.append(item)
        return merged

    @staticmethod
    def _pick_most_common_text(values: list[str], fallback: str) -> str:
        """取最常出現的文字，若沒有則使用 fallback"""
        if not values:
            return fallback
        counter = Counter(values)
        return counter.most_common(1)[0][0]

    @staticmethod
    def _merge_recommendations(batch_reports: list[AIReviewReport]) -> list[Recommendation]:
        """去重合併 recommendation，並合併受影響設備"""
        merged: dict[tuple[str, str, str], set[str]] = {}
        for report in batch_reports:
            for recommendation in report.recommendations:
                key = (
                    recommendation.severity,
                    recommendation.category,
                    recommendation.message.strip(),
                )
                merged.setdefault(key, set()).update(recommendation.affected_devices)

        severity_order = {"critical": 0, "warning": 1, "info": 2}
        result: list[Recommendation] = []
        for key in sorted(
            merged.keys(),
            key=lambda item: (severity_order.get(item[0], 99), item[1], item[2]),
        ):
            severity, category, message = key
            result.append(
                Recommendation(
                    severity=severity,
                    category=category,
                    message=message,
                    affected_devices=sorted(merged[key]),
                )
            )
        return result

    @staticmethod
    def _calculate_weighted_confidence(
        batch_reports: list[AIReviewReport],
        batch_sizes: list[int],
    ) -> int:
        """依批次設備數計算加權 confidence"""
        weighted_total = 0
        device_total = 0
        for report, batch_size in zip(batch_reports, batch_sizes, strict=False):
            weighted_total += report.summary.confidence * batch_size
            device_total += batch_size
        if device_total == 0:
            return 0
        confidence = round(weighted_total / device_total)
        return max(0, min(100, int(confidence)))

    @staticmethod
    def _compute_deterministic_verdict(
        total_devices: int,
        failed: int,
        warnings: int,
        critical_count: int,
        unvalidated_count: int,
    ) -> str:
        """
        最終 verdict 規則（deterministic）

        1. 有 critical issue 或失敗率 > 50% -> FAIL
        2. 無失敗、無警告、全數 validated -> PASS
        3. 其他 -> PARTIAL
        """
        if total_devices <= 0:
            return "PARTIAL"

        failure_rate = failed / total_devices
        if critical_count > 0 or failure_rate > 0.5:
            return "FAIL"

        if failed == 0 and warnings == 0 and unvalidated_count == 0:
            return "PASS"

        return "PARTIAL"

    async def _save_review(
        self,
        run_id: UUID,
        user_id: UUID,
        report: AIReviewReport,
    ) -> AIReview:
        """儲存 AI Review 到資料庫"""
        report_payload = report.model_dump(mode="json")
        result = await self.db.execute(
            select(AIReview).where(AIReview.run_id == run_id)
        )
        ai_review = result.scalar_one_or_none()

        if ai_review is None:
            ai_review = AIReview(run_id=run_id)
            self.db.add(ai_review)

        self._apply_review_fields(
            ai_review=ai_review,
            user_id=user_id,
            report=report,
            report_payload=report_payload,
        )

        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            if not self._is_ai_review_run_id_unique_violation(exc):
                raise

            # 併發情境下若他人先 insert，改為讀回既有列並做 update 重試一次
            result = await self.db.execute(
                select(AIReview).where(AIReview.run_id == run_id)
            )
            ai_review = result.scalar_one_or_none()
            if ai_review is None:
                raise

            self._apply_review_fields(
                ai_review=ai_review,
                user_id=user_id,
                report=report,
                report_payload=report_payload,
            )
            await self.db.commit()

        await self.db.refresh(ai_review)

        logger.info(f"AI Review saved to database: id={ai_review.id}, run_id={run_id}")

        return ai_review

    @staticmethod
    def _apply_review_fields(
        *,
        ai_review: AIReview,
        user_id: UUID,
        report: AIReviewReport,
        report_payload: dict[str, Any],
    ) -> None:
        """將 AIReviewReport 欄位同步到資料庫模型"""
        ai_review.generated_by = user_id
        ai_review.verdict = report.summary.verdict
        ai_review.confidence = report.summary.confidence
        ai_review.report = report_payload
        ai_review.tokens_used = report.metadata.tokens_used
        ai_review.duration_ms = report.metadata.review_duration_ms
        ai_review.model_used = report.metadata.model_used

    @staticmethod
    def _is_ai_review_run_id_unique_violation(error: IntegrityError) -> bool:
        """判斷是否為 ai_reviews.run_id 唯一鍵衝突"""
        message = str(error)
        return "ix_ai_reviews_run_id" in message or "Key (run_id)=" in message

    async def _collect_review_data(self, run_id: UUID) -> AIReviewInput:
        """收集 review 所需資料"""
        # 取得 run 和相關 executions
        result = await self.db.execute(
            select(ExecutionRun)
            .options(
                selectinload(ExecutionRun.task),
                selectinload(ExecutionRun.executions).selectinload(Execution.device),
            )
            .where(ExecutionRun.id == run_id)
        )
        run = result.scalar_one_or_none()

        if not run:
            raise ValueError(f"Execution run not found: {run_id}")

        if not run.executions:
            raise ValueError(f"No executions found for run: {run_id}")

        # 全量設備，不做截斷
        executions = run.executions

        # 取得 script content（從第一個 execution）
        script_content = ""
        for execution in executions:
            if execution.script_content:
                script_content = execution.script_content
                break

        # 收集每台設備的資料
        executions_data: list[DeviceReviewInput] = []
        for execution in executions:
            device = execution.device

            # 計算 config diff
            config_diff = await self._get_config_diff(execution)

            # 取得 execution output（所有狀態都傳，讓 AI 驗證成功/失敗）
            execution_output = None
            error_logs = None
            if execution.logs:
                truncated = execution.logs[: settings.ai_review_max_log_chars]
                if len(execution.logs) > settings.ai_review_max_log_chars:
                    truncated += "\n... (truncated)"

                execution_output = truncated
                if execution.status == "failed":
                    error_logs = truncated

            executions_data.append(
                DeviceReviewInput(
                    execution_id=str(execution.id),
                    hostname=device.hostname if device else "Unknown",
                    ip_address=str(device.ip_address) if device and device.ip_address else None,
                    vendor=device.vendor if device else None,
                    hardware_type=device.device_type if device else None,
                    status=execution.status,
                    execution_duration=execution.duration,
                    retry_count=execution.retry_count,
                    config_diff=config_diff,
                    execution_output=execution_output,
                    error_message=execution.error_message,
                    error_logs=error_logs,
                )
            )

        # 安全取得 task description（Task model 可能沒有此欄位）
        task_description = None
        if run.task:
            task_description = getattr(run.task, "description", None)

        return AIReviewInput(
            task_name=run.task.name if run.task else "Unknown Task",
            task_description=task_description,
            script_content=script_content,
            script_type=run.task.task_type if run.task else "unknown",
            total_devices=len(executions_data),
            executions=executions_data,
        )

    @staticmethod
    def _normalize_device_result(
        data: dict,
        default_status: str,
    ) -> dict:
        """
        正規化 device result，確保所有必要欄位都存在

        Args:
            data: LLM 回傳的 device 資料
            default_status: 預設的 status 值
        """
        return {
            "execution_id": data.get("execution_id"),
            "hostname": data.get("hostname", "Unknown"),
            "ip_address": data.get("ip_address"),
            "vendor": data.get("vendor"),
            "status": data.get("status", default_status),
            "diff_summary": data.get("diff_summary", ""),
            "changes_validated": data.get("changes_validated", True),
            "issues": data.get("issues", []),
            "failure_reason": data.get("failure_reason"),
            "warning_reason": data.get("warning_reason"),
        }

    async def _get_config_diff(self, execution: Execution) -> str | None:
        """取得 execution 的 config diff"""
        if not execution.output:
            return None

        pre_config_id = execution.output.get("pre_config_id")
        post_config_id = execution.output.get("post_config_id")
        rollback_config_id = execution.output.get("rollback_config_id")

        # 決定要比較的 config
        if not pre_config_id:
            return None

        compare_id = post_config_id or rollback_config_id
        if not compare_id:
            return None

        try:
            diff_result = await self.config_service.get_config_diff(
                UUID(pre_config_id), UUID(compare_id)
            )
            diff_content = diff_result.get("diff_content", "")

            # 截斷過長的 diff
            if len(diff_content) > settings.ai_review_max_diff_chars:
                diff_content = diff_content[: settings.ai_review_max_diff_chars]
                diff_content += "\n... (diff truncated)"

            return diff_content if diff_content else None

        except Exception as e:
            logger.warning(f"Failed to get config diff for execution {execution.id}: {e}")
            return None

    def _create_fallback_report(
        self,
        review_input: AIReviewInput,
        error_message: str,
        start_time: float,
        response: anthropic.types.Message | None,
    ) -> AIReviewReport:
        """建立 fallback 報告（當 LLM 回應解析失敗時）"""
        duration_ms = int((time.time() - start_time) * 1000)

        # 統計基本資訊
        successful = sum(1 for e in review_input.executions if e.status == "completed")
        failed = sum(1 for e in review_input.executions if e.status == "failed")

        input_tokens = 0
        output_tokens = 0
        cache_creation_input_tokens = 0
        cache_read_input_tokens = 0
        if response is not None:
            input_tokens = getattr(response.usage, "input_tokens", 0)
            output_tokens = getattr(response.usage, "output_tokens", 0)
            cache_creation_input_tokens = getattr(response.usage, "cache_creation_input_tokens", 0)
            cache_read_input_tokens = getattr(response.usage, "cache_read_input_tokens", 0)

        return AIReviewReport(
            summary=AIReviewSummary(
                verdict="FAIL" if failed > successful else "PARTIAL",
                confidence=30,  # 低信心度
                total_devices=review_input.total_devices,
                successful=successful,
                failed=failed,
                warnings=0,
                avg_execution_time=None,
            ),
            changes_overview=ChangesOverview(
                script_purpose="Unable to analyze (parsing error)",
                expected_changes=[],
                common_patterns=[],
                unexpected_changes=[],
                ignored_patterns=[],
            ),
            device_results={
                "successful": [],
                "failed": [],
                "warnings": [],
            },
            recommendations=[
                Recommendation(
                    severity="warning",
                    category="system",
                    message=f"AI analysis failed to parse response: {error_message}",
                    affected_devices=[],
                )
            ],
            metadata=AIReviewMetadata(
                generated_at=datetime.now(UTC),
                model_used=settings.anthropic_model,
                tokens_used=input_tokens + output_tokens,
                review_duration_ms=duration_ms,
                cache_creation_input_tokens=cache_creation_input_tokens,
                cache_read_input_tokens=cache_read_input_tokens,
            ),
        )
