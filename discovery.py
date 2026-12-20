from time import monotonic
from urllib.parse import urldefrag, urljoin

import httpx
from bs4 import BeautifulSoup
from pydantic import HttpUrl

headers = {
    "User-Agent": (
        "PageSearchBot/1.0 "
        "(https://github.com/AveOtium/pagesearch)"
    )
}

def resolve_url(base, href):
    try:
        url = HttpUrl(urldefrag(urljoin(base, href)).url)
    except ValueError:
        return None
    if url.username or url.password:
        return None
    return str(url)
httpx.stream

def extract_links(html, final_url, selector, encoding=None):
    document = BeautifulSoup(html, "html5lib", from_encoding=encoding)
    base = document.find("base", href=True)
    base_url = (resolve_url(final_url, base["href"]) if base else None) or final_url
    links = set()
    for container in document.select(selector):
        for anchor in container.find_all("a", href=True):
            href = anchor["href"].strip()
            if href and not href.startswith("#"):
                url = resolve_url(base_url, href)
                if url:
                    links.add(url)
    return sorted(links)


def discover(url, selector):
    deadline = monotonic() + 30
    with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=10) as response:
        response.raise_for_status()
        media = response.headers.get("content-type", "").partition(";")[0].strip().lower()
        if media and media not in {"text/html", "application/xhtml+xml"}:
            raise ValueError(f"Ожидался HTML, получен {media}")
        html = bytearray()
        for chunk in response.iter_bytes(32768):
            if len(html) + len(chunk) > 8 * 1024 * 1024 or monotonic() > deadline:
                raise ValueError("Превышен лимит размера или времени загрузки HTML")
            html.extend(chunk)
        return extract_links(bytes(html), str(response.url), selector, response.charset_encoding)
