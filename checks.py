from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from rich.console import Console

from crawler import PageData
import config

console = Console()


@dataclass
class Issue:
    severity: str   # critical | medium | low | info
    category: str   # indexability | content | structured_data | performance | links
    url: str
    issue_type: str
    description: str
    recommendation: str
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SiteReport:
    base_url: str
    pages: List[PageData] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)
    robots_txt: Optional[str] = None
    sitemap_urls: List[str] = field(default_factory=list)


class SEOChecker:
    def __init__(self, pages: List[PageData], base_url: str):
        self.pages = pages
        self.base_url = base_url.rstrip("/")
        self.domain = urlparse(base_url).netloc
        self.issues: List[Issue] = []
        self.robots_txt: Optional[str] = None
        self.sitemap_urls: List[str] = []

    def run_all_checks(self) -> SiteReport:
        self._check_robots_txt()
        self._check_sitemap()

        titles: Dict[str, str] = {}
        descriptions: Dict[str, str] = {}

        for page in self.pages:
            self._check_page_status(page)
            self._check_page_performance(page)

            if page.error or not page.html or "text/html" not in page.content_type:
                continue

            soup = BeautifulSoup(page.html, "lxml")
            self._check_indexability(page, soup)
            self._check_content(page, soup, titles, descriptions)
            self._check_structured_data(page, soup)
            self._check_internal_links(page, soup)

        self._check_duplicate_content(titles, descriptions)

        report = SiteReport(base_url=self.base_url, pages=self.pages)
        report.issues = self.issues
        report.robots_txt = self.robots_txt
        report.sitemap_urls = self.sitemap_urls
        return report

    # ──────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────

    def _add(self, severity, category, url, issue_type, description, recommendation, **details):
        self.issues.append(Issue(
            severity=severity,
            category=category,
            url=url,
            issue_type=issue_type,
            description=description,
            recommendation=recommendation,
            details=details,
        ))

    def _get(self, path: str) -> Optional[requests.Response]:
        try:
            return requests.get(
                path,
                headers={"User-Agent": config.USER_AGENT},
                timeout=10,
                allow_redirects=True,
            )
        except Exception:
            return None

    # ──────────────────────────────────────────────────────────────
    # Site-level checks
    # ──────────────────────────────────────────────────────────────

    def _check_robots_txt(self):
        url = f"{self.base_url}/robots.txt"
        resp = self._get(url)
        if not resp:
            self._add("medium", "indexability", url, "robots_error",
                      "No se pudo acceder a robots.txt",
                      "Verifica que el servidor responda en /robots.txt.")
            return

        if resp.status_code == 200:
            self.robots_txt = resp.text
            # Check for total block
            lines = [l.strip().lower() for l in resp.text.splitlines()]
            user_agent_all = False
            has_disallow_root = False
            has_allow_root = False
            for line in lines:
                if line == "user-agent: *":
                    user_agent_all = True
                if user_agent_all and line == "disallow: /":
                    has_disallow_root = True
                if user_agent_all and line in ("allow: /", "allow: /*"):
                    has_allow_root = True

            if has_disallow_root and not has_allow_root:
                self._add("critical", "indexability", url, "robots_blocks_all",
                          "robots.txt contiene 'Disallow: /' — bloquea todo el sitio a los bots",
                          "Revisa robots.txt. Solo bloquea con Disallow las rutas que no deban indexarse (admin, login, etc.).")

            if "sitemap:" not in resp.text.lower():
                self._add("low", "indexability", url, "robots_no_sitemap",
                          "robots.txt no declara la ubicación del sitemap",
                          "Agrega 'Sitemap: https://tudominio.com/sitemap.xml' al final de robots.txt.")
        else:
            self._add("medium", "indexability", url, "robots_missing",
                      f"robots.txt responde HTTP {resp.status_code}",
                      "Crea un robots.txt en la raíz del dominio con directivas básicas y referencia al sitemap.")

    def _check_sitemap(self):
        candidates = [
            f"{self.base_url}/sitemap.xml",
            f"{self.base_url}/sitemap_index.xml",
            f"{self.base_url}/sitemap-index.xml",
        ]

        # Try to extract sitemap URL from robots.txt first
        if self.robots_txt:
            for line in self.robots_txt.splitlines():
                if line.lower().startswith("sitemap:"):
                    sitemap_url = line.split(":", 1)[1].strip()
                    candidates.insert(0, sitemap_url)
                    break

        for sitemap_url in candidates:
            resp = self._get(sitemap_url)
            if not resp or resp.status_code != 200:
                continue

            try:
                root = ET.fromstring(resp.content)
                ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
                locs = [loc.text for loc in root.findall(".//sm:loc", ns) if loc.text]
                self.sitemap_urls = locs

                if not locs:
                    self._add("medium", "indexability", sitemap_url, "sitemap_empty",
                              "sitemap.xml encontrado pero sin URLs",
                              "Regenera el sitemap para que incluya todas las páginas indexables.")
                return
            except ET.ParseError:
                self._add("medium", "indexability", sitemap_url, "sitemap_invalid_xml",
                          "sitemap.xml tiene XML inválido",
                          "Valida el XML con Google Search Console → Sitemaps, o con xmllint.")
                return

        self._add("medium", "indexability", self.base_url, "sitemap_missing",
                  "No se encontró sitemap.xml en ninguna ruta estándar",
                  "Genera un sitemap.xml y agrégalo a robots.txt con 'Sitemap: URL'.")

    # ──────────────────────────────────────────────────────────────
    # Page-level checks
    # ──────────────────────────────────────────────────────────────

    def _check_page_status(self, page: PageData):
        if page.error:
            self._add("critical", "indexability", page.url, "page_error",
                      f"Error al cargar la página: {page.error}",
                      "Verifica disponibilidad del servidor y configuración de red.")
            return

        if page.status_code == 404:
            self._add("critical", "indexability", page.url, "page_404",
                      "Página retorna 404 (Not Found)",
                      "Redirige con 301 a la URL correcta o elimina el enlace interno.")
        elif page.status_code >= 500:
            self._add("critical", "indexability", page.url, f"page_{page.status_code}",
                      f"Error de servidor {page.status_code}",
                      "Revisa los logs del servidor (PHP, Nginx, Apache) para identificar la causa.")
        elif page.is_redirect and len(page.redirect_chain) > 2:
            chain = " → ".join(page.redirect_chain + [page.final_url])
            self._add("medium", "indexability", page.url, "redirect_chain",
                      f"Cadena larga de redirecciones ({len(page.redirect_chain)} saltos): {chain}",
                      "Actualiza los enlaces internos para apuntar directamente a la URL final.",
                      chain=chain)

    def _check_page_performance(self, page: PageData):
        if page.response_time > config.SLOW_PAGE_THRESHOLD:
            self._add("medium", "performance", page.url, "slow_page",
                      f"Página lenta: {page.response_time:.2f}s (umbral: {config.SLOW_PAGE_THRESHOLD}s)",
                      "Implementa caché, CDN, compresión GZIP y optimiza consultas a la base de datos.",
                      response_time_s=round(page.response_time, 2))

    def _check_indexability(self, page: PageData, soup: BeautifulSoup):
        # Meta robots
        meta_robots = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
        if meta_robots:
            content = meta_robots.get("content", "").lower()
            if "noindex" in content:
                self._add("critical", "indexability", page.url, "meta_noindex",
                          f"Meta robots contiene 'noindex' — Google no indexará esta página",
                          "Elimina la directiva noindex si quieres que la página aparezca en buscadores.",
                          meta_content=content)
            if "nofollow" in content:
                self._add("low", "indexability", page.url, "meta_nofollow",
                          "Meta robots contiene 'nofollow' — los enlaces no pasan autoridad",
                          "Evalúa si necesitas bloquear el seguimiento de enlaces en toda la página.")

        # X-Robots-Tag header
        x_robots = page.headers.get("X-Robots-Tag", "").lower()
        if "noindex" in x_robots:
            self._add("critical", "indexability", page.url, "header_noindex",
                      "Header HTTP X-Robots-Tag contiene 'noindex'",
                      "Revisa la configuración del servidor para eliminar este header en páginas públicas.")

        # Canonical
        canonical_tag = soup.find("link", rel="canonical")
        if not canonical_tag:
            self._add("low", "indexability", page.url, "missing_canonical",
                      "Falta el tag <link rel='canonical'>",
                      "Agrega <link rel='canonical' href='URL_CANÓNICA'> en el <head>.")
        else:
            canonical_href = canonical_tag.get("href", "").strip()
            if canonical_href and canonical_href != page.final_url:
                self._add("medium", "indexability", page.url, "canonical_mismatch",
                          f"Canonical apunta a URL diferente: {canonical_href}",
                          "Asegúrate de que el canonical sea la URL real de la página (con/sin trailing slash, con/sin www).",
                          canonical=canonical_href, actual=page.final_url)

    def _check_content(self, page: PageData, soup: BeautifulSoup,
                       titles: Dict[str, str], descriptions: Dict[str, str]):
        # <title>
        title_tag = soup.find("title")
        if not title_tag or not title_tag.get_text(strip=True):
            self._add("critical", "content", page.url, "missing_title",
                      "Falta el tag <title>",
                      f"Agrega un título único y descriptivo de {config.TITLE_MIN_LEN}–{config.TITLE_MAX_LEN} caracteres con la keyword principal.")
        else:
            title_text = title_tag.get_text(strip=True)
            titles[page.url] = title_text
            title_len = len(title_text)
            if title_len < config.TITLE_MIN_LEN:
                self._add("medium", "content", page.url, "title_too_short",
                          f"Título muy corto ({title_len} chars): '{title_text}'",
                          f"Expande el título incluyendo la keyword principal y el nombre de marca. Mínimo {config.TITLE_MIN_LEN} chars.",
                          length=title_len, title=title_text)
            elif title_len > config.TITLE_MAX_LEN:
                self._add("medium", "content", page.url, "title_too_long",
                          f"Título muy largo ({title_len} chars) — Google lo truncará: '{title_text[:60]}...'",
                          f"Reduce el título a máximo {config.TITLE_MAX_LEN} caracteres. Coloca la keyword al inicio.",
                          length=title_len, title=title_text)

        # Meta description
        meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        if not meta_desc or not meta_desc.get("content", "").strip():
            self._add("medium", "content", page.url, "missing_description",
                      "Falta la meta description",
                      f"Agrega una meta description única con llamado a la acción. Ideal {config.DESCRIPTION_MIN_LEN}–{config.DESCRIPTION_MAX_LEN} chars.")
        else:
            desc_text = meta_desc["content"].strip()
            descriptions[page.url] = desc_text
            desc_len = len(desc_text)
            if desc_len < config.DESCRIPTION_MIN_LEN:
                self._add("low", "content", page.url, "description_too_short",
                          f"Meta description muy corta ({desc_len} chars)",
                          f"Expande la descripción a mínimo {config.DESCRIPTION_MIN_LEN} chars. Incluye keyword y CTA.",
                          length=desc_len)
            elif desc_len > config.DESCRIPTION_MAX_LEN:
                self._add("low", "content", page.url, "description_too_long",
                          f"Meta description muy larga ({desc_len} chars) — Google la truncará",
                          f"Reduce a máximo {config.DESCRIPTION_MAX_LEN} chars y pon lo más importante al inicio.",
                          length=desc_len)

        # H1
        h1_tags = soup.find_all("h1")
        if not h1_tags:
            self._add("critical", "content", page.url, "missing_h1",
                      "Falta el tag <h1>",
                      "Agrega exactamente un H1 que contenga la keyword principal de la página.")
        elif len(h1_tags) > 1:
            self._add("medium", "content", page.url, "multiple_h1",
                      f"Hay {len(h1_tags)} tags H1 — solo debe haber uno por página",
                      "Mantén un solo H1. Los demás cámbalos a H2, H3, etc.",
                      count=len(h1_tags),
                      texts=[h.get_text(strip=True)[:60] for h in h1_tags])

        # H2
        if not soup.find_all("h2"):
            self._add("low", "content", page.url, "missing_h2",
                      "No hay tags H2 en la página",
                      "Agrega subtítulos H2 para estructurar el contenido y mejorar la legibilidad y SEO.")

        # Word count (body visible text)
        body = soup.find("body")
        if body:
            # Remove scripts and styles before counting
            for tag in body(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            word_count = len(body.get_text(separator=" ", strip=True).split())
            if word_count < config.CONTENT_MIN_WORDS:
                self._add("medium", "content", page.url, "thin_content",
                          f"Contenido escaso: ~{word_count} palabras (mínimo recomendado: {config.CONTENT_MIN_WORDS})",
                          "Amplía el contenido con texto útil, preguntas frecuentes o descripciones detalladas.",
                          word_count=word_count)

    def _check_structured_data(self, page: PageData, soup: BeautifulSoup):
        scripts = soup.find_all("script", type="application/ld+json")
        if not scripts:
            self._add("medium", "structured_data", page.url, "missing_schema",
                      "No hay datos estructurados JSON-LD en esta página",
                      "Implementa esquemas relevantes: Organization, LocalBusiness, WebSite, BreadcrumbList, FAQPage.")
            return

        found_types = []
        for script in scripts:
            raw = script.string or ""
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                self._add("medium", "structured_data", page.url, "schema_invalid_json",
                          "JSON-LD con sintaxis JSON inválida",
                          "Valida el markup en https://search.google.com/test/rich-results")
                continue

            items = data if isinstance(data, list) else [data]
            for item in items:
                if not isinstance(item, dict):
                    continue
                schema_type = item.get("@type", "desconocido")
                found_types.append(schema_type)

                if schema_type == "LocalBusiness":
                    for required_field in ("name", "address", "telephone", "url"):
                        if not item.get(required_field):
                            self._add("low", "structured_data", page.url,
                                      f"schema_localbusiness_missing_{required_field}",
                                      f"LocalBusiness schema sin campo requerido: '{required_field}'",
                                      f"Agrega '{required_field}' al schema para mejorar resultados locales en Google.")

                if schema_type == "FAQPage":
                    if not item.get("mainEntity"):
                        self._add("low", "structured_data", page.url, "schema_faq_empty",
                                  "FAQPage schema sin preguntas en 'mainEntity'",
                                  "Agrega preguntas y respuestas al array mainEntity.")

                if schema_type == "WebSite":
                    if not item.get("potentialAction"):
                        self._add("low", "structured_data", page.url, "schema_website_no_sitelinks",
                                  "WebSite schema sin SearchAction (sitelinks searchbox)",
                                  "Considera agregar potentialAction con SearchAction para habilitar el cuadro de búsqueda en Google.")

    def _check_internal_links(self, page: PageData, soup: BeautifulSoup):
        base_url = page.final_url or page.url
        for a_tag in soup.find_all("a", href=True):
            href = a_tag.get("href", "").strip()
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue

            # Image links without alt
            img = a_tag.find("img")
            if img and not img.get("alt", "").strip():
                self._add("low", "content", page.url, "image_link_no_alt",
                          f"Enlace con imagen sin atributo alt — mala accesibilidad y SEO: {urljoin(base_url, href)[:100]}",
                          "Agrega alt descriptivo a todas las imágenes, especialmente las usadas como enlaces.")
                break  # one per page is enough to surface the pattern

    def _check_duplicate_content(self, titles: Dict[str, str], descriptions: Dict[str, str]):
        # Group pages by normalized title
        title_map: Dict[str, List[str]] = {}
        for url, title in titles.items():
            key = title.lower().strip()
            title_map.setdefault(key, []).append(url)

        for title, urls in title_map.items():
            if len(urls) > 1:
                for url in urls:
                    others = [u for u in urls if u != url]
                    self._add("medium", "content", url, "duplicate_title",
                              f"Título duplicado con {len(others)} otra(s) página(s): '{title[:60]}'",
                              "Cada página debe tener un título único que describa su contenido específico.",
                              other_urls=others)

        # Group pages by normalized description
        desc_map: Dict[str, List[str]] = {}
        for url, desc in descriptions.items():
            key = desc.lower().strip()
            desc_map.setdefault(key, []).append(url)

        for desc, urls in desc_map.items():
            if len(urls) > 1:
                for url in urls:
                    others = [u for u in urls if u != url]
                    self._add("low", "content", url, "duplicate_description",
                              f"Meta description duplicada con {len(others)} otra(s) página(s)",
                              "Escribe una meta description única y atractiva para cada página.",
                              other_urls=others)
