"""Single-owner guard for the shared prototype Pi."""

import os

import models


def pi_owner_username() -> str:
    return os.environ.get("PI_OWNER_USERNAME", "").strip().lower()


def is_pi_owner(user: models.User | None) -> bool:
    owner = pi_owner_username()
    return bool(owner) and user is not None and user.username.lower() == owner


def is_pi_owned_category(category: models.Category) -> bool:
    owner = pi_owner_username()
    return bool(owner) and category.game.user.username.lower() == owner
