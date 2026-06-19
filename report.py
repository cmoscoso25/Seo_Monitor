import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from checks import Issue, SiteReport
import config

console = Console()

SEVERITY_ORDER = {"critical": 0, "medium": 1, "low": 2, "info": 3}

SEVERITY_BADGE_HTML = {
    "critical": '<span class="badge critical">CRÍTICO</span>',
    "medium":   '<span class="badge medium">MEDIO</span>',
    "low":      '<span class="badge low">BAJO</span>',
    "info":     '<span class="badge info">INFO</span>',
}

CATEGORY_LABELS = {
    "indexability":    "Indexabilidad",
    "content":         "Contenido",
    "structured_data": "Datos Estructurados",
    "performance":     "Rendimiento",
    "links":           "Enlaces",
}


class Reporter:
    def __init__(
        self,
        site_report: SiteReport,
        gsc_rows: Optional[List[Dict]] = None,
        low_ctr_pages: Optional[List[Dict]] = None,
    ):
        self.report = site_report
        self.gsc_rows = gsc_rows or []
        self.low_ctr_pages = low_ctr_pages or []
        self.timestamp = datetime.now()
        domain = (
            site_report.base_url
            .replace("https://", "")
            .replace("http://", "")
            .replace("/", "_")
            .replace(".", "_")
        )
        self.slug = f"{domain}_{self.timestamp.strftime('%Y%m%d_%H%M')}"

    # ──────────────────────────────────────────────────────────────
    # Console
    # ──────────────────────────────────────────────────────────────

    def print_console_summary(self):
        issues = sorted(self.report.issues, key=lambda x: SEVERITY_ORDER.get(x.severity, 99))
        by_sev: Dict[str, List[Issue]] = defaultdict(list)
        for issue in issues:
            by_sev[issue.severity].append(issue)

        console.print()
        console.print(Panel(
            f"[bold]{self.report.base_url}[/bold]\n"
            f"Fecha:    {self.timestamp.strftime('%Y-%m-%d %H:%M')}\n"
            f"Páginas:  {len(self.report.pages)}\n"
            f"Sitemap:  {len(self.report.sitemap_urls)} URLs",
            title="[bold blue]SEO Monitor — Resumen[/bold blue]",
            border_style="blue",
        ))

        table = Table(title="Problemas detectados", box=box.ROUNDED, show_lines=False)
        table.add_column("Severidad", style="bold", width=12)
        table.add_column("Cantidad", justify="right", width=10)

        colors = {"critical": "red", "medium": "yellow", "low": "blue", "info": "dim"}
        for sev in ("critical", "medium", "low", "info"):
            count = len(by_sev.get(sev, []))
            color = colors[sev]
            table.add_row(f"[{color}]{sev.upper()}[/{color}]", f"[bold]{count}[/bold]")
        console.print(table)

        if by_sev["critical"]:
            console.print("\n[bold red]Problemas críticos:[/bold red]")
            for issue in by_sev["critical"][:15]:
                short_url = issue.url.replace(self.report.base_url, "")
                console.print(f"  [red]✗[/red] [dim]{short_url or '/'}[/dim] — {issue.description}")

        if self.low_ctr_pages:
            console.print(f"\n[bold yellow]Oportunidades de CTR (GSC): {len(self.low_ctr_pages)} páginas[/bold yellow]")
            for opp in self.low_ctr_pages[:5]:
                console.print(
                    f"  [yellow]▲[/yellow] {opp['page']} — "
                    f"{opp['impressions']:,} impresiones, CTR: {opp['ctr_pct']}%"
                )

    # ──────────────────────────────────────────────────────────────
    # JSON
    # ──────────────────────────────────────────────────────────────

    def save_json(self) -> Path:
        output_path = config.OUTPUT_DIR / f"{self.slug}.json"
        issues = sorted(self.report.issues, key=lambda x: SEVERITY_ORDER.get(x.severity, 99))

        data = {
            "generated_at": self.timestamp.isoformat(),
            "site": self.report.base_url,
            "summary": {
                "total_pages": len(self.report.pages),
                "sitemap_urls": len(self.report.sitemap_urls),
                "issues": {
                    sev: len([i for i in issues if i.severity == sev])
                    for sev in ("critical", "medium", "low", "info")
                },
            },
            "issues": [
                {
                    "severity": i.severity,
                    "category": i.category,
                    "url": i.url,
                    "type": i.issue_type,
                    "description": i.description,
                    "recommendation": i.recommendation,
                    "details": i.details,
                }
                for i in issues
            ],
            "pages": [
                {
                    "url": p.url,
                    "status_code": p.status_code,
                    "response_time_s": round(p.response_time, 2),
                    "final_url": p.final_url,
                    "is_redirect": p.is_redirect,
                    "redirect_chain": p.redirect_chain,
                    "error": p.error,
                }
                for p in self.report.pages
            ],
            "gsc_low_ctr_opportunities": self.low_ctr_pages,
        }

        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

        console.print(f"[green]✓[/green] JSON → {output_path}")
        return output_path

    # ──────────────────────────────────────────────────────────────
    # HTML
    # ──────────────────────────────────────────────────────────────

    def save_html(self) -> Path:
        output_path = config.OUTPUT_DIR / f"{self.slug}.html"
        html = self._build_html()
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(html)
        console.print(f"[green]✓[/green] HTML → {output_path}")
        return output_path

    def _build_html(self) -> str:
        issues = sorted(self.report.issues, key=lambda x: SEVERITY_ORDER.get(x.severity, 99))
        by_sev: Dict[str, List[Issue]] = defaultdict(list)
        for i in issues:
            by_sev[i.severity].append(i)

        critical_n = len(by_sev["critical"])
        medium_n = len(by_sev["medium"])
        low_n = len(by_sev["low"])

        # Issues HTML
        issues_html = ""
        for issue in issues:
            badge = SEVERITY_BADGE_HTML.get(issue.severity, "")
            cat = CATEGORY_LABELS.get(issue.category, issue.category)
            short_url = issue.url.replace(self.report.base_url, "") or "/"
            issues_html += f"""
      <div class="issue {issue.severity}">
        <div class="issue-top">
          {badge}
          <span class="cat">{cat}</span>
          <code class="iurl" title="{issue.url}">{short_url}</code>
        </div>
        <p class="desc">{issue.description}</p>
        <p class="rec"><strong>Recomendación:</strong> {issue.recommendation}</p>
      </div>"""

        # GSC table
        gsc_html = ""
        if self.low_ctr_pages:
            rows_html = ""
            for opp in self.low_ctr_pages[:30]:
                queries = ", ".join(opp.get("top_queries", [])[:3])
                pos = opp.get("avg_position") or "—"
                rows_html += (
                    f"<tr>"
                    f"<td class='pu'>{opp['page']}</td>"
                    f"<td>{opp['impressions']:,}</td>"
                    f"<td>{opp['clicks']:,}</td>"
                    f"<td class='clow'>{opp['ctr_pct']}%</td>"
                    f"<td>{pos}</td>"
                    f"<td>{queries}</td>"
                    f"</tr>"
                )
            gsc_html = f"""
    <section class="card">
      <h2>Oportunidades de CTR — Google Search Console</h2>
      <p class="sub">Páginas con buena visibilidad pero bajo CTR. Mejorar title y description puede aumentar el tráfico sin subir posiciones.</p>
      <table>
        <thead>
          <tr><th>Página</th><th>Impresiones</th><th>Clics</th><th>CTR</th><th>Pos. promedio</th><th>Top queries</th></tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>
    </section>"""

        # Pages table
        page_rows = ""
        for p in self.report.pages:
            sc = p.status_code
            sc_class = "err" if sc >= 400 else ("warn" if p.is_redirect else "ok")
            redirect_info = f"→ {p.final_url}" if p.is_redirect else "—"
            err = p.error or "—"
            page_rows += (
                f"<tr>"
                f"<td class='pu'>{p.url}</td>"
                f"<td class='{sc_class}'>{sc}</td>"
                f"<td>{p.response_time:.2f}s</td>"
                f"<td class='pu'>{redirect_info}</td>"
                f"<td class='err'>{err}</td>"
                f"</tr>"
            )

        return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SEO Monitor — {self.report.base_url}</title>
<style>
:root{{--c:#dc2626;--m:#d97706;--l:#2563eb;--ok:#16a34a;--bg:#f1f5f9;--card:#fff;--border:#e2e8f0;--txt:#1e293b;--sub:#64748b}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--bg);color:var(--txt);font-size:14px}}
.hdr{{background:linear-gradient(135deg,#1e3a5f,#2563eb);color:#fff;padding:1.75rem 2rem}}
.hdr h1{{font-size:1.5rem;margin-bottom:.35rem}}
.hdr p{{opacity:.82;font-size:.85rem}}
.wrap{{max-width:1200px;margin:0 auto;padding:1.5rem 1rem}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1rem;margin-bottom:1.5rem}}
.stat{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:1.25rem;text-align:center}}
.stat .n{{font-size:2.2rem;font-weight:700}}
.stat .lbl{{font-size:.78rem;color:var(--sub);margin-top:.2rem}}
.stat.c .n{{color:var(--c)}}
.stat.m .n{{color:var(--m)}}
.stat.l .n{{color:var(--l)}}
.stat.ok .n{{color:var(--ok)}}
.card{{background:var(--card);border:1px solid var(--border);border-radius:10px;margin-bottom:1.25rem;padding:1.25rem}}
.card h2{{font-size:1rem;margin-bottom:.9rem;padding-bottom:.6rem;border-bottom:1px solid var(--border)}}
.sub{{color:var(--sub);font-size:.82rem;margin-bottom:.9rem}}
.issue{{border:1px solid var(--border);border-left:4px solid;border-radius:7px;padding:.85rem;margin-bottom:.65rem}}
.issue.critical{{border-left-color:var(--c);background:#fff5f5}}
.issue.medium{{border-left-color:var(--m);background:#fffbeb}}
.issue.low{{border-left-color:var(--l);background:#eff6ff}}
.issue-top{{display:flex;align-items:center;flex-wrap:wrap;gap:.4rem;margin-bottom:.4rem}}
.badge{{display:inline-block;padding:.15rem .5rem;border-radius:3px;font-size:.68rem;font-weight:700;letter-spacing:.05em}}
.badge.critical{{background:#fee2e2;color:var(--c)}}
.badge.medium{{background:#fef3c7;color:var(--m)}}
.badge.low{{background:#dbeafe;color:var(--l)}}
.cat{{font-size:.75rem;color:var(--sub)}}
.iurl{{font-size:.72rem;color:var(--sub);word-break:break-all;max-width:400px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.desc{{font-size:.88rem;margin-bottom:.35rem}}
.rec{{font-size:.82rem;color:#374151}}
table{{width:100%;border-collapse:collapse;font-size:.82rem}}
th{{background:#f8fafc;padding:.6rem .75rem;text-align:left;font-weight:600;border-bottom:2px solid var(--border)}}
td{{padding:.5rem .75rem;border-bottom:1px solid var(--border);vertical-align:top}}
.pu{{font-family:monospace;font-size:.72rem;word-break:break-all;max-width:280px}}
.clow{{color:var(--c);font-weight:600}}
.err{{color:var(--c)}}
.warn{{color:var(--m)}}
.ok{{color:var(--ok)}}
.foot{{text-align:center;padding:2rem;color:var(--sub);font-size:.78rem}}
</style>
</head>
<body>
<div class="hdr">
  <h1>SEO Monitor — {self.report.base_url}</h1>
  <p>Generado: {self.timestamp.strftime('%Y-%m-%d %H:%M')} &nbsp;|&nbsp; User-Agent: IDS Digital SEO Monitor/1.0 &nbsp;|&nbsp; Auditoría técnica ética</p>
</div>
<div class="wrap">
  <div class="stats">
    <div class="stat ok"><div class="n">{len(self.report.pages)}</div><div class="lbl">Páginas rastreadas</div></div>
    <div class="stat"><div class="n">{len(self.report.sitemap_urls)}</div><div class="lbl">URLs en sitemap</div></div>
    <div class="stat c"><div class="n">{critical_n}</div><div class="lbl">Críticos</div></div>
    <div class="stat m"><div class="n">{medium_n}</div><div class="lbl">Medios</div></div>
    <div class="stat l"><div class="n">{low_n}</div><div class="lbl">Bajos</div></div>
    <div class="stat"><div class="n">{len(issues)}</div><div class="lbl">Total problemas</div></div>
  </div>

  <div class="card">
    <h2>Todos los problemas</h2>
    {issues_html if issues_html else '<p class="sub">Sin problemas detectados.</p>'}
  </div>

  {gsc_html}

  <div class="card">
    <h2>Páginas rastreadas ({len(self.report.pages)})</h2>
    <table>
      <thead><tr><th>URL</th><th>Status</th><th>Tiempo</th><th>Redirección</th><th>Error</th></tr></thead>
      <tbody>{page_rows}</tbody>
    </table>
  </div>
</div>
<div class="foot">IDS Digital SEO Monitor — auditoría ética de SEO técnico &nbsp;·&nbsp; {self.report.base_url}</div>
</body>
</html>"""
