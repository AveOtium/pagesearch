import logging
import os
from datetime import timedelta
from threading import Event, Thread

import httpx
from peewee import chunked

from discovery import discover
from storage import Delivery, Source, database, digest, now


log = logging.getLogger(__name__)


class Worker:
    def __init__(self):
        seconds = int(os.getenv("CHECK_INTERVAL_SECONDS", "3600"))
        if seconds < 1:
            raise ValueError("CHECK_INTERVAL_SECONDS должен быть положительным")
        self.interval = timedelta(seconds=seconds)
        self.pagewatch = os.getenv("PAGEWATCH_BASE_URL", "http://localhost:8000").rstrip("/")
        self.stopping = Event()
        self.thread = None

    def scan(self, source):
        try:
            links = discover(source.url, source.selector)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
            source.last_error = str(exc).replace("\x00", "")[:2000]
            log.warning("Источник %s: %s", source.id, source.last_error)
        else:
            for batch in chunked(links, 250):
                (Delivery.insert_many([{"key": digest(url), "url": url} for url in batch])
                 .on_conflict_ignore().execute())
            source.link_count = len(links)
            source.last_error = None
        source.last_checked_at = now()
        source.next_check_at = source.last_checked_at + self.interval
        source.save()

    def deliver(self, item):
        try:
            response = httpx.post(f"{self.pagewatch}/pages", json={"url": item.url},
                                  timeout=45)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or type(payload.get("id")) is not int:
                raise ValueError("В ответе pagewatch отсутствует числовой id")
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
            item.last_error = str(exc).replace("\x00", "")[:2000]
            item.next_attempt_at = now() + timedelta(minutes=1)
            log.warning("Отправка ссылки %s: %s", item.id, item.last_error)
        else:
            item.pagewatch_id = payload["id"]
            item.next_attempt_at = None
            item.last_error = None
        item.save()

    def process_due(self, field, handle):
        # A row lock covers one request. A stopped process releases it on disconnect.
        with database.connection_context(), database.atomic():
            row = (field.model.select().where(field <= now()).order_by(field, field.model.id)
                   .for_update("FOR UPDATE SKIP LOCKED").first())
            if row is None:
                return False
            handle(row)
            return True

    def run(self):
        while not self.stopping.is_set():
            try:
                scanned = self.process_due(Source.next_check_at, self.scan)
                delivered = self.process_due(Delivery.next_attempt_at, self.deliver)
                if scanned or delivered:
                    continue
            except Exception:
                log.exception("Ошибка фоновой обработки")
            self.stopping.wait(1)

    def start(self):
        self.stopping.clear()
        self.thread = Thread(target=self.run, name="pagesearch-worker", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.thread.join()
