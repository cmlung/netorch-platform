"""
Vector Search Service

提供向量相似度搜尋功能，用於 RAG 檢索。
支援 device filtering、score threshold、top-k 等參數。
"""

import logging
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.config_chunk import ConfigChunk
from app.services.embedding_service import get_embedding_service

logger = logging.getLogger(__name__)


class VectorSearchService:
    """
    向量搜尋服務

    使用 pgvector 進行向量相似度搜尋，
    支援設備過濾、相似度門檻等功能。
    """

    def __init__(self, db: AsyncSession):
        """
        初始化向量搜尋服務

        Args:
            db: 資料庫 session
        """
        self.db = db
        self.embedding_service = get_embedding_service()

    async def search_similar_chunks(
        self,
        query: str,
        device_ids: list[UUID] | None = None,
        top_k: int | None = None,
        score_threshold: float | None = None,
        section_types: list[str] | None = None,
    ) -> list[dict]:
        """
        搜尋與查詢語意相似的配置片段

        Args:
            query: 查詢文字
            device_ids: 限定搜尋的設備 ID 列表 (None 表示搜尋所有設備)
            top_k: 回傳的最相似 chunks 數量
            score_threshold: 相似度門檻 (0-1，越高越相似)
            section_types: 限定搜尋的區段類型

        Returns:
            相似 chunks 列表，每個元素包含 chunk 資訊和相似度分數
        """
        if top_k is None:
            top_k = settings.vector_search_top_k
        if score_threshold is None:
            score_threshold = settings.vector_search_score_threshold

        # Embed query
        query_embedding = self.embedding_service.embed_query(query)

        # Build raw SQL query for vector similarity search
        # Using cosine distance: 1 - (a <=> b) gives similarity score
        # Note: Use $1 style parameters directly for asyncpg compatibility
        embedding_str = str(query_embedding)

        # Build WHERE clause conditions
        where_conditions = ["embedding IS NOT NULL"]
        params = {"embedding": embedding_str, "limit": top_k * 2}

        if device_ids:
            device_id_strs = [str(d) for d in device_ids]
            where_conditions.append("device_id = ANY(:device_ids)")
            params["device_ids"] = device_id_strs

        if section_types:
            where_conditions.append("section_type = ANY(:section_types)")
            params["section_types"] = section_types

        where_clause = " AND ".join(where_conditions)

        # Use raw SQL with text() - the embedding is passed as a string
        # and cast to vector type in the SQL
        sql = text(f"""
            SELECT
                id, device_id, device_config_id, section_type,
                section_name, chunk_index, content,
                1 - (embedding <=> CAST(:embedding AS vector)) as similarity
            FROM config_chunks
            WHERE {where_clause}
            ORDER BY similarity DESC
            LIMIT :limit
        """)

        result = await self.db.execute(sql, params)
        rows = result.fetchall()

        # Filter by score threshold and limit to top_k
        chunks = []
        for row in rows:
            # Use _mapping for named column access (safer than index-based)
            row_dict = row._mapping
            similarity = row_dict["similarity"]
            if similarity >= score_threshold:
                chunks.append({
                    "id": str(row_dict["id"]),
                    "device_id": str(row_dict["device_id"]),
                    "device_config_id": str(row_dict["device_config_id"]),
                    "section_type": row_dict["section_type"],
                    "section_name": row_dict["section_name"],
                    "chunk_index": row_dict["chunk_index"],
                    "content": row_dict["content"],
                    "similarity": float(similarity),
                })

                if len(chunks) >= top_k:
                    break

        logger.info(
            f"向量搜尋完成: query='{query[:50]}...', "
            f"找到 {len(chunks)} 個相關 chunks (門檻={score_threshold})"
        )

        return chunks

    async def search_by_section_type(
        self,
        query: str,
        section_type: str,
        device_ids: list[UUID] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        """
        在特定區段類型中搜尋

        適用於使用者明確指定要查詢 interface、routing 等特定配置

        Args:
            query: 查詢文字
            section_type: 區段類型 (interface, routing, acl, etc.)
            device_ids: 限定設備
            top_k: 回傳數量

        Returns:
            相似 chunks 列表
        """
        return await self.search_similar_chunks(
            query=query,
            device_ids=device_ids,
            top_k=top_k,
            section_types=[section_type],
        )

    async def get_device_chunks(
        self,
        device_id: UUID,
        section_types: list[str] | None = None,
    ) -> list[ConfigChunk]:
        """
        取得特定設備的所有 chunks

        Args:
            device_id: 設備 ID
            section_types: 限定區段類型

        Returns:
            ConfigChunk 列表
        """
        stmt = (
            select(ConfigChunk)
            .where(ConfigChunk.device_id == device_id)
            .order_by(ConfigChunk.chunk_index)
        )

        if section_types:
            stmt = stmt.where(ConfigChunk.section_type.in_(section_types))

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_chunks_by_config_id(
        self,
        device_config_id: UUID,
    ) -> list[ConfigChunk]:
        """
        取得特定配置版本的所有 chunks

        Args:
            device_config_id: DeviceConfig ID

        Returns:
            ConfigChunk 列表
        """
        stmt = (
            select(ConfigChunk)
            .where(ConfigChunk.device_config_id == device_config_id)
            .order_by(ConfigChunk.chunk_index)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def delete_chunks_by_config_id(
        self,
        device_config_id: UUID,
    ) -> int:
        """
        刪除特定配置版本的所有 chunks

        用於重新索引前清理舊資料

        Args:
            device_config_id: DeviceConfig ID

        Returns:
            刪除的 chunks 數量
        """
        from sqlalchemy import delete

        stmt = delete(ConfigChunk).where(ConfigChunk.device_config_id == device_config_id)
        result = await self.db.execute(stmt)
        await self.db.commit()

        deleted_count = result.rowcount
        logger.info(f"刪除 {deleted_count} 個 chunks (config_id={device_config_id})")

        return deleted_count

    async def build_rag_context(
        self,
        query: str,
        device_ids: list[UUID],
        max_chunks: int = 10,
        max_tokens: int = 10000,
    ) -> str:
        """
        建立 RAG context 供 LLM 使用

        Args:
            query: 使用者查詢
            device_ids: 設備 ID 列表
            max_chunks: 最大 chunks 數量
            max_tokens: 最大 token 數量

        Returns:
            組合後的 context 字串
        """
        # Search for relevant chunks
        chunks = await self.search_similar_chunks(
            query=query,
            device_ids=device_ids,
            top_k=max_chunks,
        )

        if not chunks:
            return "No relevant configuration found for your query."

        # Build context string with token limit
        context_parts = []
        total_tokens = 0

        for chunk in chunks:
            chunk_content = chunk["content"]
            chunk_tokens = len(chunk_content) // 4  # Rough estimate

            if total_tokens + chunk_tokens > max_tokens:
                break

            # Add chunk with metadata header
            section_info = chunk["section_type"]
            if chunk["section_name"]:
                section_info += f": {chunk['section_name']}"

            context_parts.append(
                f"--- [{section_info}] (similarity: {chunk['similarity']:.2f}) ---\n"
                f"{chunk_content}\n"
            )
            total_tokens += chunk_tokens

        context = "\n".join(context_parts)

        logger.info(
            f"RAG context 建立完成: {len(context_parts)} chunks, "
            f"~{total_tokens} tokens"
        )

        return context
