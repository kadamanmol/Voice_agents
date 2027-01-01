"""Who is asking. There is no login yet, so everyone is the same local business."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import psycopg
import voice_store as store
from fastapi import Depends

BUSINESS = "Local"  # replaced by the signed-in business once there is a login
USER = "Local user"


def database() -> Iterator[psycopg.Connection]:
    with store.connect() as db:
        yield db


Db = Annotated[psycopg.Connection, Depends(database)]


def current_business(db: Db) -> UUID:
    return store.business(db, BUSINESS)


Business = Annotated[UUID, Depends(current_business)]
