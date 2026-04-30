"""
ConfigChunk model for RAG-based device configuration retrieval.

儲存切分後的設備配置片段及其向量嵌入，用於語意檢索。
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ConfigChunk(Base):
    """
    ConfigChunk model for storing chunked device configurations with embeddings.

    將設備配置切分為語意區塊，並儲存其向量嵌入，用於 RAG 檢索。

    Attributes:
        id: 唯一識別碼 (UUID)
        device_config_id: 關聯的 DeviceConfig ID
        device_id: 設備 ID (denormalized for query efficiency)
        section_type: 區段類型 (interface, routing, acl, vlan, general, etc.)
        section_name: 區段名稱 (e.g., "GigabitEthernet0/1", "ospf 1")
        chunk_index: 區塊在配置中的順序
        content: 區塊文字內容
        content_hash: 內容 SHA256 hash (用於去重)
        embedding: 向量嵌入 (1024 dims for BGE-M3)
        created_at: 建立時間
    """

    __tablename__ = "config_chunks"

    # HNSW index for vector similarity search (must be defined in __table_args__)
    __table_args__ = (
        Index(
            "ix_config_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Foreign keys
    device_config_id: Mapped[UUID] = mapped_column(
        ForeignKey("device_configs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    device_id: Mapped[UUID] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Chunk metadata
    section_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    section_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )

    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Content
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    # Vector embedding (1024 dims for BGE-M3)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(1024),
        nullable=True,
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationships
    device_config: Mapped[DeviceConfig] = relationship(
        "DeviceConfig",
        back_populates="chunks",
        lazy="raise_on_sql",
    )

    device: Mapped[Device] = relationship(
        "Device",
        back_populates="config_chunks",
        lazy="raise_on_sql",
    )

    def __repr__(self) -> str:
        return (
            f"<ConfigChunk(id={self.id}, device_id={self.device_id}, "
            f"section_type={self.section_type}, section_name={self.section_name})>"
        )
