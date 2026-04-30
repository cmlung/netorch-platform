"""
Embedding Tasks

Celery tasks for indexing device configurations into vector embeddings.
在配置備份後自動執行，將配置切分並產生向量嵌入供 RAG 檢索使用。
"""

from uuid import UUID

from celery import Task
from sqlalchemy import select

from app.core.async_utils import run_async
from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.models.config_chunk import ConfigChunk
from app.models.device import Device, DeviceConfig
from app.services.chunking_service import NetworkConfigChunker
from app.services.embedding_service import get_embedding_service


@celery_app.task(
    bind=True,
    name="app.tasks.embedding_tasks.index_device_config",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
)
def index_device_config(
    self: Task,
    device_config_id: str,
    force_reindex: bool = False,
) -> dict:
    """
    索引設備配置

    將 DeviceConfig 的內容切分為語意區塊，
    產生向量嵌入並儲存到 config_chunks 表。

    Args:
        device_config_id: DeviceConfig UUID
        force_reindex: 強制重新索引 (刪除舊 chunks)

    Returns:
        索引結果 dict
    """
    return run_async(_index_impl(device_config_id, force_reindex))


async def _index_impl(
    device_config_id: str,
    force_reindex: bool = False,
) -> dict:
    """索引實作"""
    async with AsyncSessionLocal() as session:
        config_uuid = UUID(device_config_id)

        # Load DeviceConfig with Device info
        result = await session.execute(
            select(DeviceConfig)
            .where(DeviceConfig.id == config_uuid)
        )
        device_config = result.scalar_one_or_none()

        if not device_config:
            raise ValueError(f"DeviceConfig not found: {device_config_id}")

        if not device_config.content:
            logger.warning(
                "config_empty_skip_indexing",
                device_config_id=device_config_id,
            )
            return {
                "status": "skipped",
                "reason": "empty_content",
                "device_config_id": device_config_id,
            }

        # Load Device for context
        result = await session.execute(
            select(Device).where(Device.id == device_config.device_id)
        )
        device = result.scalar_one_or_none()

        if not device:
            raise ValueError(f"Device not found: {device_config.device_id}")

        # Check if already indexed (by content hash)
        if not force_reindex:
            existing = await session.execute(
                select(ConfigChunk.id)
                .where(ConfigChunk.device_config_id == config_uuid)
                .limit(1)
            )
            if existing.scalar_one_or_none():
                logger.info(
                    "config_already_indexed",
                    device_config_id=device_config_id,
                    hostname=device.hostname,
                )
                return {
                    "status": "skipped",
                    "reason": "already_indexed",
                    "device_config_id": device_config_id,
                    "hostname": device.hostname,
                }

        logger.info(
            "config_indexing_started",
            device_config_id=device_config_id,
            hostname=device.hostname,
            content_length=len(device_config.content),
        )

        # Delete existing chunks if force reindex
        if force_reindex:
            from sqlalchemy import delete

            await session.execute(
                delete(ConfigChunk).where(ConfigChunk.device_config_id == config_uuid)
            )
            await session.commit()
            logger.info(
                "config_old_chunks_deleted",
                device_config_id=device_config_id,
            )

        # Chunk the config
        chunker = NetworkConfigChunker()
        chunks = chunker.chunk_config(
            config_content=device_config.content,
            device_hostname=device.hostname,
            device_type=device.device_type,
            device_ip=str(device.ip_address) if device.ip_address else None,
        )

        if not chunks:
            logger.warning(
                "config_no_chunks_produced",
                device_config_id=device_config_id,
                hostname=device.hostname,
            )
            return {
                "status": "completed",
                "chunks_created": 0,
                "device_config_id": device_config_id,
                "hostname": device.hostname,
            }

        # Generate embeddings
        embedding_service = get_embedding_service()
        chunk_contents = [c.content for c in chunks]
        embeddings = embedding_service.embed_texts(chunk_contents)

        # Save chunks with embeddings
        chunk_models = []
        for chunk_data, embedding in zip(chunks, embeddings):
            chunk_model = ConfigChunk(
                device_config_id=config_uuid,
                device_id=device.id,
                section_type=chunk_data.section_type,
                section_name=chunk_data.section_name,
                chunk_index=chunk_data.chunk_index,
                content=chunk_data.content,
                content_hash=chunk_data.content_hash,
                embedding=embedding,
            )
            chunk_models.append(chunk_model)
            session.add(chunk_model)

        await session.commit()

        logger.info(
            "config_indexing_completed",
            device_config_id=device_config_id,
            hostname=device.hostname,
            chunks_created=len(chunk_models),
        )

        return {
            "status": "completed",
            "chunks_created": len(chunk_models),
            "device_config_id": device_config_id,
            "device_id": str(device.id),
            "hostname": device.hostname,
        }


@celery_app.task(
    bind=True,
    name="app.tasks.embedding_tasks.index_all_configs",
    max_retries=0,
)
def index_all_configs(
    self: Task,
    force_reindex: bool = False,
) -> dict:
    """
    索引所有設備配置

    掃描所有成功的 DeviceConfig 並觸發索引任務。

    Args:
        force_reindex: 強制重新索引所有配置

    Returns:
        觸發的任務統計
    """
    return run_async(_index_all_impl(force_reindex))


async def _index_all_impl(force_reindex: bool = False) -> dict:
    """索引所有配置實作"""
    async with AsyncSessionLocal() as session:
        # Get all successful configs
        result = await session.execute(
            select(DeviceConfig.id)
            .where(DeviceConfig.status == "success")
            .where(DeviceConfig.content.isnot(None))
        )
        config_ids = [str(row[0]) for row in result.fetchall()]

        logger.info(
            "index_all_configs_started",
            total_configs=len(config_ids),
            force_reindex=force_reindex,
        )

        # Trigger individual indexing tasks
        for config_id in config_ids:
            index_device_config.delay(config_id, force_reindex=force_reindex)

        return {
            "status": "triggered",
            "total_configs": len(config_ids),
            "force_reindex": force_reindex,
        }


@celery_app.task(
    bind=True,
    name="app.tasks.embedding_tasks.cleanup_orphan_chunks",
)
def cleanup_orphan_chunks(self: Task) -> dict:
    """
    清理孤兒 chunks

    刪除沒有對應 DeviceConfig 的 chunks。
    """
    return run_async(_cleanup_impl())


async def _cleanup_impl() -> dict:
    """清理實作"""
    async with AsyncSessionLocal() as session:
        from sqlalchemy import delete, not_, select

        # Find chunks without valid device_config
        subq = select(DeviceConfig.id)
        result = await session.execute(
            delete(ConfigChunk)
            .where(not_(ConfigChunk.device_config_id.in_(subq)))
            .returning(ConfigChunk.id)
        )
        deleted_ids = result.fetchall()
        await session.commit()

        logger.info(
            "orphan_chunks_cleaned",
            deleted_count=len(deleted_ids),
        )

        return {
            "status": "completed",
            "deleted_count": len(deleted_ids),
        }
