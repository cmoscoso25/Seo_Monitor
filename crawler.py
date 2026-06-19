from dataclasses import dataclass, field
from typing import Optional, List
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import time
import requests
from bs4 import BeautifulSoup
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

import config

console = Console()


@dataclass
class PageData:
    url: str
    status_code: int = 0
    response_time: float = 0.0
    final_url: str = ""
    content_type: str = ""
    html: str = ""
    headers: dict = field(default_factory=dict)
    depth: int = 0
    links: List[str] = field(default_factory=list)
    error: Optional[str] = None
    is_redirect: bool = False
    redirect_chain: List[str] = field(default_factory=list)


class Crawler:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.parsed_base = urlparse(self.base_url)
        self.domain = self.parsed_base.netloc
        self.visited: set = set()
        self.pages: List[PageData] = []
        self.session = self._build_session()
        self.robot_parser = self._build_robot_parser()

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update({
            "User-Agent": config.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
        })
        return session

    def _build_robot_parser(self) -> RobotFileParser:
        rp = RobotFileParser()
        robots_url = f"{self.base_url}/robots.txt"
        try:
            rp.set_url(robots_url)
            rp.read()
        except Exception:
            pass
        return rp

    def _is_allowed(self, url: str) -> bool:
        return self.robot_parser.can_fetch(config.USER_AGENT, url)

    def _is_internal(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.netloc == self.domain or parsed.netloc == ""

    def _normalize_url(self, href: str, base: str) -> Optional[str]:
        try:
            full = urljoin(base, href.strip())
            parsed = urlparse(full)
            if parsed.scheme not in ("http", "https"):
                return None
            return parsed._replace(fragment="").geturl()
        except Exception:
            return None

    def _fetch_page(self, url: str, depth: int) -> PageData:
        page = PageData(url=url, depth=depth)
        try:
            start = time.time()
            response = self.session.get(
                url,
                timeout=config.REQUEST_TIMEOUT,
                allow_redirects=True,
            )
            page.response_time = time.time() - start
            page.status_code = response.status_code
            page.final_url = response.url
            page.content_type = response.headers.get("Content-Type", "")
            page.headers = dict(response.headers)
            page.is_redirect = len(response.history) > 0
            page.redirect_chain = [r.url for r in response.history]

            if "text/html" in page.content_type and response.status_code == 200:
                page.html = response.text
                soup = BeautifulSoup(page.html, "lxml")
                page.links = self._extract_links(soup, response.url)

        except requests.exceptions.Timeout:
            page.error = "timeout"
        except requests.exceptions.TooManyRedirects:
            page.error = "too_many_redirects"
        except requests.exceptions.ConnectionError as e:
            page.error = f"connection_error: {str(e)[:80]}"
        except Exception as e:
            page.error = f"error: {str(e)[:80]}"
        return page

    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        links = set()
        for tag in soup.find_all("a", href=True):
            normalized = self._normalize_url(tag["href"], base_url)
            if normalized and self._is_internal(normalized):
                # Skip media and document URLs
                skip_ext = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
                            ".pdf", ".zip", ".mp4", ".mp3", ".css", ".js")
                path = urlparse(normalized).path.lower()
                if not any(path.endswith(ext) for ext in skip_ext):
                    links.add(normalized)
        return list(links)

    def crawl(self) -> List[PageData]:
        queue: List[tuple] = [(self.base_url, 0)]

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TextColumn("páginas"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task(
                f"Crawling {self.domain}...", total=config.MAX_PAGES
            )

            while queue and len(self.pages) < config.MAX_PAGES:
                url, depth = queue.pop(0)

                if url in self.visited:
                    continue
                if depth > config.MAX_DEPTH:
                    continue
                if not self._is_allowed(url):
                    console.print(f"  [yellow]robots.txt:[/yellow] bloqueado {url}")
                    self.visited.add(url)
                    continue

                self.visited.add(url)
                console.print(f"  [dim]GET[/dim] {url} [dim](depth {depth})[/dim]")

                page = self._fetch_page(url, depth)
                self.pages.append(page)
                progress.advance(task)

                if page.links and depth < config.MAX_DEPTH:
                    for link in page.links:
                        if link not in self.visited:
                            queue.append((link, depth + 1))

                if len(self.pages) < config.MAX_PAGES and queue:
                    time.sleep(config.REQUEST_DELAY)

        return self.pages
