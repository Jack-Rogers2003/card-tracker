"""`cards-sync`: import TCGdex card metadata; image downloads are opt-in."""

import argparse
import logging
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cardtracker.adapters.outbound.images import LocalImageStore, PillowThumbnailer, R2ImageStore
from cardtracker.adapters.outbound.persistence.repositories import (
    SqlCardRepository,
    SqlRefreshSessionRepository,
    SqlSetRepository,
)
from cardtracker.adapters.outbound.tcgdex import TcgdexSource
from cardtracker.application.auth import RefreshSessionService
from cardtracker.application.ports import ImageStore
from cardtracker.application.sync import SyncService
from cardtracker.config import Settings


def build_image_store(settings: Settings) -> ImageStore:
    if settings.r2_bucket:
        return R2ImageStore(
            settings.r2_endpoint_url,
            settings.r2_bucket,
            settings.r2_access_key_id,
            settings.r2_secret_access_key,
        )
    return LocalImageStore(Path(settings.local_image_dir))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default="en", help="comma separated, e.g. en,ja,fr")
    parser.add_argument("--max-sets", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="list work without writing data")
    parser.add_argument(
        "--download-images",
        action="store_true",
        help="download card art after confirming redistribution rights",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    settings = Settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        service = SyncService(
            TcgdexSource(),
            build_image_store(settings),
            PillowThumbnailer(),
            SqlCardRepository(session),
            SqlSetRepository(session),
        )
        total = service.run(
            args.languages.split(","),
            args.max_sets,
            dry_run=args.dry_run,
            include_images=args.download_images,
        )
    verb = "would sync" if args.dry_run else "synced"
    print(f"{verb} {total} cards")


def cleanup_tokens_main() -> None:
    parser = argparse.ArgumentParser(description="Remove expired and old revoked refresh tokens.")
    parser.add_argument(
        "--retention-days",
        type=int,
        default=7,
        help="Days to retain revoked tokens for reuse detection (default: 7)",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    settings = Settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        service = RefreshSessionService(
            SqlRefreshSessionRepository(session), settings.refresh_token_ttl_days
        )
        deleted = service.cleanup(retention_days=args.retention_days)
    print(f"deleted {deleted} refresh tokens")


if __name__ == "__main__":
    main()
