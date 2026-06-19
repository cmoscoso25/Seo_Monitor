from typing import Dict, List, Optional
from pathlib import Path
from datetime import datetime, timedelta
from rich.console import Console

import config

console = Console()

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


class GSCClient:
    """
    Google Search Console API client.
    Reads real search performance data for your own verified properties.
    Requires credentials.json from Google Cloud Console (OAuth 2.0 Desktop app).
    """

    def __init__(
        self,
        site_url: str,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
    ):
        self.site_url = site_url
        self.credentials_path = credentials_path or config.GSC_CREDENTIALS_PATH
        self.token_path = token_path or config.GSC_TOKEN_PATH
        self.service = None

    def authenticate(self) -> bool:
        try:
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from google.auth.transport.requests import Request
            from googleapiclient.discovery import build
        except ImportError:
            console.print(
                "[yellow]Google API client no instalado.\n"
                "Ejecuta: pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib[/yellow]"
            )
            return False

        creds_file = Path(self.credentials_path)
        token_file = Path(self.token_path)

        if not creds_file.exists():
            console.print(
                f"[yellow]credentials.json no encontrado en '{creds_file}'.\n"
                "Sigue las instrucciones del README para obtenerlo desde Google Cloud Console.[/yellow]"
            )
            return False

        creds = None
        if token_file.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
            except Exception:
                creds = None

        if not creds or not creds.valid:
            try:
                if creds and creds.expired and creds.refresh_token:
                    from google.auth.transport.requests import Request as GoogleRequest
                    creds.refresh(GoogleRequest())
                else:
                    flow = InstalledAppFlow.from_client_secrets_file(str(creds_file), SCOPES)
                    creds = flow.run_local_server(port=0)

                with open(token_file, "w") as fh:
                    fh.write(creds.to_json())
            except Exception as e:
                console.print(f"[red]Error durante autenticación OAuth: {e}[/red]")
                return False

        try:
            self.service = build("searchconsole", "v1", credentials=creds)
            console.print(f"[green]✓[/green] GSC autenticado para {self.site_url}")
            return True
        except Exception as e:
            console.print(f"[red]Error construyendo el servicio GSC: {e}[/red]")
            return False

    def get_performance_data(self, days: int = 28) -> List[Dict]:
        """Fetch clicks, impressions, CTR and position by page+query."""
        if not self.service:
            return []

        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        try:
            response = (
                self.service.searchanalytics()
                .query(
                    siteUrl=self.site_url,
                    body={
                        "startDate": start_date,
                        "endDate": end_date,
                        "dimensions": ["page", "query"],
                        "rowLimit": 1000,
                        "dataState": "final",
                    },
                )
                .execute()
            )
            rows = response.get("rows", [])
            console.print(f"  GSC: {len(rows)} filas recuperadas ({start_date} → {end_date})")
            return rows
        except Exception as e:
            console.print(f"[red]Error obteniendo datos de rendimiento GSC: {e}[/red]")
            return []

    def find_low_ctr_pages(
        self,
        rows: List[Dict],
        impressions_threshold: int = 50,
        ctr_threshold: float = 0.05,
    ) -> List[Dict]:
        """
        Pages with many impressions but low CTR — prime candidates for
        title and meta description improvements.
        """
        page_data: Dict[str, Dict] = {}

        for row in rows:
            keys = row.get("keys", [])
            if len(keys) < 2:
                continue
            page, query = keys[0], keys[1]

            if page not in page_data:
                page_data[page] = {
                    "page": page,
                    "top_queries": [],
                    "total_impressions": 0,
                    "total_clicks": 0,
                    "avg_position": [],
                }

            entry = page_data[page]
            entry["total_impressions"] += row.get("impressions", 0)
            entry["total_clicks"] += row.get("clicks", 0)
            if row.get("position"):
                entry["avg_position"].append(row["position"])
            if len(entry["top_queries"]) < 5:
                entry["top_queries"].append(query)

        opportunities = []
        for url, data in page_data.items():
            impressions = data["total_impressions"]
            clicks = data["total_clicks"]
            ctr = clicks / impressions if impressions > 0 else 0
            avg_pos = (
                sum(data["avg_position"]) / len(data["avg_position"])
                if data["avg_position"]
                else None
            )

            if impressions >= impressions_threshold and ctr < ctr_threshold:
                opportunities.append({
                    "page": url,
                    "impressions": impressions,
                    "clicks": clicks,
                    "ctr_pct": round(ctr * 100, 2),
                    "avg_position": round(avg_pos, 1) if avg_pos else None,
                    "top_queries": data["top_queries"],
                })

        return sorted(opportunities, key=lambda x: x["impressions"], reverse=True)
