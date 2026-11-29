"""Cloudflare R2 object storage client for CiteLab."""

import json
import logging
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config  # type: ignore[import-untyped]

from citelab.config import get_settings

logger = logging.getLogger(__name__)


class R2Store:
    """Manages Cloudflare R2 connection and operations."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.client = None
        self._init_client()

    def _init_client(self) -> None:
        """Initialize R2 client."""
        if not all([
            self.settings.r2.account_id,
            self.settings.r2.access_key_id,
            self.settings.r2.secret_access_key,
        ]):
            logger.warning("R2 credentials not configured")
            return

        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{self.settings.r2.account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=self.settings.r2.access_key_id,
            aws_secret_access_key=self.settings.r2.secret_access_key,
            config=Config(signature_version="s3v4"),
            region_name="auto",
        )
        logger.info("R2 client initialized")

    def upload_file(self, local_path: Path, key: str) -> str:
        """Upload file to R2 and return public URL."""
        if not self.client:
            raise RuntimeError("R2 client not initialized. Check credentials.")

        self.client.upload_file(
            str(local_path),
            self.settings.r2.bucket_name,
            key,
            ExtraArgs={"ContentType": self._guess_content_type(local_path)},
        )
        public_url = f"{self.settings.r2.public_url}/{key}"
        logger.info(f"Uploaded {local_path} to R2: {public_url}")
        return public_url

    def download_file(self, key: str, local_path: Path) -> None:
        """Download file from R2."""
        if not self.client:
            raise RuntimeError("R2 client not initialized. Check credentials.")

        local_path.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.settings.r2.bucket_name, key, str(local_path))
        logger.info(f"Downloaded {key} from R2 to {local_path}")

    def upload_json(self, data: dict[str, Any], key: str) -> str:
        """Upload JSON data to R2."""
        if not self.client:
            raise RuntimeError("R2 client not initialized. Check credentials.")

        self.client.put_object(
            Bucket=self.settings.r2.bucket_name,
            Key=key,
            Body=json.dumps(data, ensure_ascii=False, indent=2),
            ContentType="application/json",
        )
        public_url = f"{self.settings.r2.public_url}/{key}"
        logger.info(f"Uploaded JSON to R2: {public_url}")
        return public_url

    def download_json(self, key: str) -> dict[str, Any]:
        """Download JSON data from R2."""
        if not self.client:
            raise RuntimeError("R2 client not initialized. Check credentials.")

        response = self.client.get_object(Bucket=self.settings.r2.bucket_name, Key=key)
        body = response["Body"].read().decode("utf-8")
        return json.loads(body)

    def file_exists(self, key: str) -> bool:
        """Check if file exists in R2."""
        if not self.client:
            return False

        try:
            self.client.head_object(Bucket=self.settings.r2.bucket_name, Key=key)
            return True
        except Exception:
            return False

    def _guess_content_type(self, path: Path) -> str:
        """Guess content type from file extension."""
        ext = path.suffix.lower()
        return {
            ".json": "application/json",
            ".pdf": "application/pdf",
            ".txt": "text/plain",
            ".md": "text/markdown",
        }.get(ext, "application/octet-stream")


def get_r2_store() -> R2Store:
    """Get R2 store instance."""
    return R2Store()