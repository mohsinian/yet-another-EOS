"""Small models shared by several route groups."""

from __future__ import annotations

from pydantic import BaseModel


class UserRef(BaseModel):
    """A person as shown next to an item: owner, facilitator, rater."""

    id: str
    name: str
