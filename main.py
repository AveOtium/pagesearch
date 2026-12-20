from contextlib import asynccontextmanager

import soupsieve
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, HttpUrl, field_validator

from storage import Source, database, digest, initialize, source_status
from worker import Worker


class Registration(BaseModel):
    url: HttpUrl
    selector: str = Field(min_length=1, max_length=4096)

    @field_validator("selector")
    @classmethod
    def valid_selector(cls, value):
        value = value.strip()
        if not value or "\x00" in value:
            raise ValueError("Укажите CSS-селектор")
        try:
            soupsieve.compile(value)
        except (soupsieve.SelectorSyntaxError, NotImplementedError) as exc:
            raise ValueError(f"Некорректный CSS-селектор: {exc}") from exc
        return value


@asynccontextmanager
async def lifespan(app):
    initialize()
    worker = Worker()
    worker.start()
    try:
        yield
    finally:
        worker.stop()


app = FastAPI(title="Pagesearch", lifespan=lifespan)


@app.post("/sources", status_code=201)
def register(body: Registration):
    if body.url.username or body.url.password:
        raise HTTPException(422, "Укажите URL без логина и пароля")
    url = str(body.url).partition("#")[0]
    key = digest(url + "\x00" + body.selector)
    with database.connection_context(), database.atomic():
        (Source.insert(key=key, url=url, selector=body.selector)
         .on_conflict_ignore().as_rowcount().execute())
        return source_status(Source.key == key)


@app.get("/sources/{source_id}")
def get_source(source_id: int):
    with database.connection_context():
        result = source_status(Source.id == source_id)
    if result is None:
        raise HTTPException(404, "Источник не найден")
    return result
