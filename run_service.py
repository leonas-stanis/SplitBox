"""Shared run persistence and MQTT event handling."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

import models
import schemas
from database import SessionLocal
from pi_access import is_pi_owned_category

logger = logging.getLogger("splitbox.mqtt")


def save_run_record(
    db: Session,
    category: models.Category,
    payload: schemas.RunCreate,
) -> tuple[models.Run, models.Run | None]:
    valid_split_ids = {split.id for split in category.splits}
    if not payload.splits or any(
        item.split_id not in valid_split_ids for item in payload.splits
    ):
        raise ValueError("The run does not match this category's split route.")

    previous_best = category.personal_best
    run = models.Run(
        category_id=category.id,
        started_at=payload.started_at,
        finished_at=payload.finished_at,
        total_ms=payload.total_ms,
    )
    for item in payload.splits:
        run.splits.append(
            models.RunSplit(
                split_id=item.split_id,
                name=item.name,
                position=item.position,
                segment_ms=item.segment_ms,
                cumulative_ms=item.cumulative_ms,
            )
        )

    db.add(run)
    db.commit()
    db.refresh(run)
    db.expire(category, ["runs"])
    return run, previous_best


def handle_mqtt_event(topic: str, payload: dict[str, Any]) -> None:
    if payload.get("type") != "run_finished":
        logger.info("Ignoring MQTT event on %s: %s", topic, payload)
        return

    try:
        category_id = int(payload["category_id"])
    except (KeyError, TypeError, ValueError):
        logger.warning("MQTT run event has no valid category_id")
        return

    try:
        run_payload = schemas.RunCreate.model_validate(payload)
    except ValidationError as exc:
        logger.warning("Invalid MQTT run payload: %s", exc)
        return

    with SessionLocal() as db:
        category = db.get(models.Category, category_id)
        if category is None:
            logger.warning("MQTT run references unknown category %s", category_id)
            return
        if not is_pi_owned_category(category):
            logger.warning("MQTT run category %s is not owned by the Pi owner", category_id)
            return

        try:
            run, previous_best = save_run_record(db, category, run_payload)
        except ValueError as exc:
            logger.warning("Rejected MQTT run: %s", exc)
            return
        except Exception:
            db.rollback()
            logger.exception("Failed to save MQTT run")
            return

        is_pb = previous_best is None or run.total_ms < previous_best.total_ms
        logger.info(
            "MQTT run %s saved for category %s (%s, pb=%s)",
            run.id,
            category_id,
            run.total_ms,
            is_pb,
        )
