"""
IDS Digital SEO Monitor
Auditoría técnica ética de SEO para tus propios sitios.

Uso:
    python main.py                                    # auditar todos los sitios configurados
    python main.py --site https://midominio.com       # un sitio específico
    python main.py --gsc                              # incluir datos de Google Search Console
    python main.py --site https://midominio.com --gsc
"""
import argparse
import sys
from datetime import datetime

from rich.console import Console
from rich.panel import Panel

import config
from crawler import Crawler
from checks import SEOChecker
from gsc_client import GSCClient
from report import Reporter

console = Console()


def run_audit(site_url: str, use_gsc: bool = False) -> None:
    console.print(Panel(
        f"[bold cyan]IDS Digital SEO Monitor[/bold cyan]\n"
        f"Sitio:   {site_url}\n"
        f"Inicio:  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Límite:  {config.MAX_PAGES} páginas · profundidad {config.MAX_DEPTH} · "
        f"{config.REQUEST_DELAY}s entre solicitudes",
        border_style="cyan",
    ))

    # ── Fase 1: Crawl ──────────────────────────────────────────────
    console.rule("[bold]Fase 1 — Rastreo")
    crawler = Crawler(site_url)
    pages = crawler.crawl()
    console.print(f"[green]✓[/green] {len(pages)} páginas rastreadas")

    # ── Fase 2: Análisis SEO ───────────────────────────────────────
    console.rule("[bold]Fase 2 — Análisis SEO")
    checker = SEOChecker(pages, site_url)
    site_report = checker.run_all_checks()

    critical = len([i for i in site_report.issues if i.severity == "critical"])
    medium   = len([i for i in site_report.issues if i.severity == "medium"])
    low      = len([i for i in site_report.issues if i.severity == "low"])
    console.print(
        f"[green]✓[/green] Análisis completado — "
        f"[red]{critical} críticos[/red], [yellow]{medium} medios[/yellow], [blue]{low} bajos[/blue]"
    )

    # ── Fase 3: Google Search Console (opcional) ───────────────────
    gsc_rows = []
    low_ctr_pages = []

    if use_gsc:
        console.rule("[bold]Fase 3 — Google Search Console")
        gsc = GSCClient(site_url=site_url)
        if gsc.authenticate():
            gsc_rows = gsc.get_performance_data(days=28)
            low_ctr_pages = gsc.find_low_ctr_pages(gsc_rows)
            console.print(
                f"[green]✓[/green] GSC: {len(gsc_rows)} filas · "
                f"{len(low_ctr_pages)} oportunidades de CTR"
            )
        else:
            console.print("[yellow]⚠[/yellow] GSC omitido — sin credenciales válidas")

    # ── Fase 4: Reportes ───────────────────────────────────────────
    console.rule("[bold]Fase 4 — Reportes")
    reporter = Reporter(site_report, gsc_rows, low_ctr_pages)
    reporter.print_console_summary()
    reporter.save_json()
    reporter.save_html()

    console.print(f"\n[bold green]Auditoría completada.[/bold green] Reportes en: {config.OUTPUT_DIR}/\n")


def main():
    parser = argparse.ArgumentParser(
        description="IDS Digital SEO Monitor — auditoría técnica ética",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--site",
        metavar="URL",
        help="URL del sitio a auditar (por defecto: todos los de config.py)",
    )
    parser.add_argument(
        "--gsc",
        action="store_true",
        help="Conectar con Google Search Console API para datos reales",
    )
    args = parser.parse_args()

    sites = [args.site] if args.site else config.SITES

    for site in sites:
        try:
            run_audit(site, use_gsc=args.gsc)
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrumpido por el usuario.[/yellow]")
            sys.exit(0)
        except Exception as exc:
            console.print(f"[red]Error inesperado en {site}: {exc}[/red]")
            raise


if __name__ == "__main__":
    main()
