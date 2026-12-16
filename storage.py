import os
from datetime import datetime, timezone
from hashlib import sha256

from peewee import CharField, IntegerField, Model, TextField
from playhouse.db_url import connect
from playhouse.postgres_ext import DateTimeTZField


database = connect(os.getenv("DATABASE_URL", "postgresql://localhost/pagesearch"),
                   connect_timeout=5, options="-c timezone=UTC")


def now():
    return datetime.now(timezone.utc)


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


class BaseModel(Model):
    class Meta:
        database = database


class Source(BaseModel):
    key = CharField(max_length=64, unique=True)
    url = TextField()
    selector = TextField()
    next_check_at = DateTimeTZField(default=now, index=True)
    last_checked_at = DateTimeTZField(null=True)
    link_count = IntegerField(null=True)
    last_error = TextField(null=True)


class Delivery(BaseModel):
    key = CharField(max_length=64, unique=True)
    url = TextField()
    next_attempt_at = DateTimeTZField(default=now, null=True, index=True)
    pagewatch_id = IntegerField(null=True)
    last_error = TextField(null=True)


def initialize():
    with database.connection_context(), database.atomic():
        database.execute_sql("SELECT pg_advisory_xact_lock(781063244)")
        database.create_tables([Source, Delivery])


def source_status(condition):
    return (Source.select(Source.id, Source.url, Source.selector, Source.last_checked_at,
                          Source.next_check_at, Source.link_count, Source.last_error)
            .where(condition).dicts().first())
