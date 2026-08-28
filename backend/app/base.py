"""Model metadata without configuration, engines, or database connections."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
