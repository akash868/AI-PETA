from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings


convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s"
}

metadata = MetaData(naming_convention=convention)

Base = declarative_base(metadata=metadata)

# Pool sizing is explicit because SQLAlchemy's default (pool_size=5,
# max_overflow=10) is easy to exhaust here: several endpoints call out to AI
# providers while holding their session, so connections stay checked out for
# the length of a network round-trip rather than a query.
#
# pool_recycle is the important one for MySQL — the server drops idle
# connections at wait_timeout (8h by default), and a pooled connection handed
# out after that fails with "MySQL server has gone away". pool_pre_ping already
# catches this, but recycling avoids paying for the failed round-trip.
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    pool_recycle=3600,
    pool_timeout=30,
    future=True
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()