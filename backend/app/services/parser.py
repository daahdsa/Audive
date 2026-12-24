import ipaddress
import socket
from urllib.parse import urlsplit, urljoin
import httpx
from bs4 import BeautifulSoup

class ParseError(Exception): pass

async def validate_url(url):
    import asyncio
    try:
        p = urlsplit(url)
        port = p.port or (443 if p.scheme == 'https' else 80)
        if p.scheme not in ('https','http') or not p.hostname or p.username or p.password or port not in (80,443):
            raise ValueError()
        records = await asyncio.wait_for(asyncio.to_thread(socket.getaddrinfo, p.hostname, port, type=socket.SOCK_STREAM), timeout=5)
        if not records or any(not ipaddress.ip_address(r[4][0]).is_global for r in records):
            raise ValueError()
    except (ValueError, OSError, TimeoutError):
        raise ParseError('Некорректная или недоступная публичная ссылка.') from None


def extract_html(html):
    soup = BeautifulSoup(html, 'html.parser')
    heading = soup.find('h1') or soup.title
    title = heading.get_text(' ', strip=True) if heading else 'Статья'
    text = None
    try:
        import trafilatura
        text = trafilatura.extract(html, include_comments=False, include_tables=False)
    except ImportError:
        pass
    if not text:
        for node in soup.select('script,style,nav,header,footer,aside,form,iframe,noscript,[role=banner],[role=navigation],.advertisement,.ads,.ad,.cookie-banner'):
            node.decompose()
        body = soup.find('article') or soup.find('main') or soup.body or soup
        text = '\n\n'.join(x.get_text(' ', strip=True) for x in body.find_all(['p','h1','h2','h3','li']) if x.get_text(strip=True)) or body.get_text('\n', strip=True)
    if len(text.strip()) < 30:
        raise ParseError('Не удалось извлечь текст статьи.')
    return title[:200], text.strip()

async def fetch_article(url):
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False, headers={'User-Agent':'Audive/0.1 Article Reader'}) as client:
            for _ in range(5):
                await validate_url(url)
                async with client.stream('GET', url) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers['location']); continue
                    response.raise_for_status()
                    if 'html' not in response.headers.get('content-type','').lower():
                        raise ParseError('Ссылка должна вести на HTML-страницу.')
                    body = bytearray()
                    async for part in response.aiter_bytes():
                        body.extend(part)
                        if len(body)>3_000_000: raise ParseError('Страница слишком большая.')
                    return extract_html(body.decode(response.encoding or 'utf-8', errors='replace'))
            raise ParseError('Слишком много перенаправлений.')
    except (httpx.HTTPError, KeyError, LookupError):
        raise ParseError('Не удалось загрузить статью.') from None
