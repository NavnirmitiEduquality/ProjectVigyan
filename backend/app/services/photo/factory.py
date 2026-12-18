from pathlib import Path

from app.services.photo.processing import PhotoProcessingService
from app.services.photo.service import PhotoService
from app.services.photo.storage.local import LocalPrivatePhotoStorage


def create_photo_service() -> PhotoService:
    """Create the application photo service using private local storage."""
    return PhotoService(
        processing_service=PhotoProcessingService(),
        storage=LocalPrivatePhotoStorage(Path("storage") / "photos"),
    )
