"""The request's database session. ``scope="function"`` commits before the response is sent, so a
client that got a success can read its own write and a failed commit is a 500, not a lost write."""

from typing import Annotated

from fastapi import Depends
from py_common.db.session import get_db_session
from sqlalchemy.ext.asyncio import AsyncSession

Db = Annotated[AsyncSession, Depends(get_db_session, scope="function")]
