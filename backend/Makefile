# NetOrch Backend Makefile

.PHONY: help install test lint format clean worker beat dev

help:
	@echo "NetOrch Backend - Available Commands:"
	@echo ""
	@echo "Development:"
	@echo "  make install       - 安裝所有依賴"
	@echo "  make test          - 執行所有測試"
	@echo "  make lint          - 執行 linting"
	@echo "  make format        - 格式化程式碼"
	@echo "  make clean         - 清理暫存檔案"
	@echo ""
	@echo "Server:"
	@echo "  make dev           - 啟動開發伺服器"
	@echo "  make worker        - 啟動 Celery worker"
	@echo "  make beat          - 啟動 Celery beat"

# 安裝依賴
install:
	uv sync

# 執行測試
test:
	uv run pytest tests/ -v

# Linting
lint:
	uv run ruff check app/
	uv run mypy app/

# 格式化程式碼
format:
	uv run black app/ tests/
	uv run ruff check --fix app/

# 清理暫存檔案
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	rm -rf htmlcov/
	rm -rf .coverage

# 開發伺服器
dev:
	uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Celery Worker
worker:
	uv run celery -A app.core.celery_app worker --loglevel=info --concurrency=4

# Celery Beat
beat:
	uv run celery -A app.core.celery_app beat --loglevel=info
