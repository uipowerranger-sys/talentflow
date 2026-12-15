from pathlib import Path
from uuid import uuid4

from app.core.config import settings


class ResumeStorage:
    """Keeps resume files on local disk, in Azure Blob Storage, or in the database."""

    def __init__(self) -> None:
        self.local_root = Path(settings.resume_storage_dir).resolve()
        self.azure = None
        if settings.azure_storage_connection_string:
            from azure.storage.blob import BlobServiceClient
            self.azure = BlobServiceClient.from_connection_string(settings.azure_storage_connection_string)
        self.in_database = self.azure is None and settings.resume_storage.lower() == "database"

    def _local_path(self, key: str) -> Path:
        target = (self.local_root / key).resolve()
        if self.local_root not in target.parents:
            raise ValueError("Invalid storage key")
        return target

    def save(self, filename: str, content: bytes, content_type: str) -> str:
        suffix = Path(filename).suffix.lower()
        key = f"{uuid4().hex}{suffix}"
        if self.azure:
            from azure.storage.blob import ContentSettings
            container = self.azure.get_container_client(settings.azure_resume_container)
            if not container.exists():
                container.create_container()
            container.upload_blob(name=key, data=content, overwrite=False, content_settings=ContentSettings(content_type=content_type))
        elif self.in_database:
            from app.core.database import SessionLocal
            from app.models import StoredFile
            with SessionLocal() as db:
                db.add(StoredFile(key=key, content_type=content_type or "application/octet-stream", content=content))
                db.commit()
        else:
            self.local_root.mkdir(parents=True, exist_ok=True)
            self._local_path(key).write_bytes(content)
        return key

    def read(self, key: str) -> bytes:
        if self.azure:
            return self.azure.get_blob_client(settings.azure_resume_container, key).download_blob().readall()
        if self.in_database:
            from app.core.database import SessionLocal
            from app.models import StoredFile
            with SessionLocal() as db:
                stored = db.get(StoredFile, key)
                if stored is None:
                    raise FileNotFoundError(key)
                return stored.content
        return self._local_path(key).read_bytes()

    def delete(self, key: str) -> None:
        if self.azure:
            self.azure.get_blob_client(settings.azure_resume_container, key).delete_blob(delete_snapshots="include")
            return
        if self.in_database:
            from app.core.database import SessionLocal
            from app.models import StoredFile
            with SessionLocal() as db:
                stored = db.get(StoredFile, key)
                if stored is not None:
                    db.delete(stored)
                    db.commit()
            return
        self._local_path(key).unlink(missing_ok=True)


resume_storage = ResumeStorage()
