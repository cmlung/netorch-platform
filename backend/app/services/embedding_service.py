"""
Embedding Service

提供文本向量嵌入功能，支援本地模型 (BGE-M3) 和雲端 API。
使用 Provider 抽象設計，方便切換不同的 embedding 後端。

重要：本地模型完全離線運行，不會與 Hugging Face API 通訊。
"""

import logging
import os
from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any

from app.core.config import settings

# 強制 Hugging Face Hub 完全離線模式
# 這對企業隱私至關重要 - 阻止所有 HF API 請求（包括 metadata）
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

logger = logging.getLogger(__name__)


class EmbeddingProvider(ABC):
    """Embedding Provider 抽象基類"""

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """回傳嵌入向量維度"""
        pass

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """
        將文本列表轉換為向量嵌入

        Args:
            texts: 文本列表

        Returns:
            向量嵌入列表 (每個向量為 float list)
        """
        pass

    @abstractmethod
    def embed_query(self, query: str) -> list[float]:
        """
        將查詢文本轉換為向量嵌入

        某些模型對 query 和 document 使用不同的 embedding 策略

        Args:
            query: 查詢文本

        Returns:
            向量嵌入 (float list)
        """
        pass


class LocalEmbeddingProvider(EmbeddingProvider):
    """
    本地 Embedding Provider

    使用 sentence-transformers 運行本地模型 (預設 BGE-M3)。
    完全本地運行，無需網路連線，保護資料隱私。
    """

    def __init__(
        self,
        model_name: str | None = None,
        device: str | None = None,
    ):
        """
        初始化本地 embedding provider

        Args:
            model_name: 模型名稱 (預設從 settings 讀取)
            device: 運算裝置 ("cpu", "cuda", "mps")，None 為自動選擇
        """
        self.model_name = model_name or settings.embedding_model
        self._device = device
        self._model = None
        self._dimensions = settings.embedding_dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _load_model(self) -> Any:
        """延遲載入模型"""
        if self._model is None:
            logger.info(f"載入本地 embedding 模型: {self.model_name}")
            try:
                from sentence_transformers import SentenceTransformer

                # 強制使用本地快取，不發送任何網路請求
                # 這對企業隱私至關重要
                self._model = SentenceTransformer(
                    self.model_name,
                    device=self._device,
                    local_files_only=True,
                )
                # 更新實際維度
                self._dimensions = self._model.get_sentence_embedding_dimension()
                logger.info(f"模型載入完成，向量維度: {self._dimensions}")
            except Exception as e:
                logger.error(f"載入模型失敗: {e}")
                raise

        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """批次轉換文本為向量"""
        if not texts:
            return []

        model = self._load_model()

        logger.debug(f"Embedding {len(texts)} texts")
        embeddings = model.encode(
            texts,
            batch_size=settings.embedding_batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,  # L2 normalize for cosine similarity
        )

        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        """轉換查詢文本為向量"""
        model = self._load_model()

        # BGE-M3 建議在 query 前加上 instruction
        # 但為了簡化，這裡直接 encode
        embedding = model.encode(
            query,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )

        return embedding.tolist()


class EmbeddingService:
    """
    Embedding 服務

    統一的 embedding 介面，根據設定自動選擇 provider。
    Singleton 由 get_embedding_service() 的 lru_cache 實現。
    """

    def __init__(self):
        """初始化 embedding service"""
        provider_type = settings.embedding_provider.lower()

        if provider_type == "local":
            self._provider = LocalEmbeddingProvider()
        else:
            raise ValueError(f"Unknown embedding provider: {provider_type}")

        logger.info(f"EmbeddingService 初始化完成，使用 provider: {provider_type}")

    @property
    def dimensions(self) -> int:
        """回傳嵌入向量維度"""
        return self._provider.dimensions

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        批次轉換文本為向量

        Args:
            texts: 文本列表

        Returns:
            向量嵌入列表
        """
        return self._provider.embed(texts)

    def embed_query(self, query: str) -> list[float]:
        """
        轉換查詢文本為向量

        Args:
            query: 查詢文本

        Returns:
            向量嵌入
        """
        return self._provider.embed_query(query)

    def embed_chunks(
        self,
        chunks: list[str],
        batch_size: int | None = None,
    ) -> list[list[float]]:
        """
        批次轉換 chunks 為向量

        支援大量資料的分批處理

        Args:
            chunks: chunk 內容列表
            batch_size: 批次大小 (預設使用 settings)

        Returns:
            向量嵌入列表
        """
        if not chunks:
            return []

        batch_size = batch_size or settings.embedding_batch_size
        all_embeddings = []

        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            embeddings = self._provider.embed(batch)
            all_embeddings.extend(embeddings)

        return all_embeddings


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    """
    取得 EmbeddingService singleton instance

    使用 lru_cache 確保只初始化一次模型
    """
    return EmbeddingService()
