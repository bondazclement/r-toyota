"""Amorçage de la bibliothèque d'instruments (M4-1.5).

    uv run python -m app.bootstrap_instruments            # corpus seul (rapide)
    uv run python -m app.bootstrap_instruments --index    # + rendus/empreintes
    uv run python -m app.bootstrap_instruments --index --limit 12   # sous-ensemble

L'indexation complète (189 presets × 24 rendus) prend ~20-40 min : à lancer en
tâche de fond sur le serveur. Relançable : seuls les instruments non indexés
sont traités (sauf --force).
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import models
from app.config import get_settings
from app.instrument_index import (
    count_indexed,
    index_instrument,
    refresh_corpus_stats,
    sync_corpus,
)


async def _main(args: argparse.Namespace) -> int:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        added = await sync_corpus(sessions, Path(args.sf2), limit=args.limit)
        total, indexed = await count_indexed(sessions)
        print(f"corpus : {total} instruments ({added} ajoutés), {indexed} indexés")
        if not args.index:
            return 0

        async with sessions() as session:
            query = select(models.Instrument).order_by(models.Instrument.instrument_id)
            if not args.force:
                query = query.where(models.Instrument.indexed_at.is_(None))
            if args.limit is not None:
                query = query.limit(args.limit)
            targets = (await session.scalars(query)).all()
        for position, instrument in enumerate(targets, 1):
            points = await index_instrument(sessions, instrument.id)
            print(f"[{position}/{len(targets)}] {instrument.instrument_id} : {points} empreintes")
        count = await refresh_corpus_stats(sessions)
        print(f"statistiques corpus recalculées sur {count} empreintes")
        return 0
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sf2", default="/usr/share/sounds/sf2/FluidR3_GM.sf2")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--index", action="store_true")
    parser.add_argument("--force", action="store_true", help="réindexe aussi les déjà indexés")
    return asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
