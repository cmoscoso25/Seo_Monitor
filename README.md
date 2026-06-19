# IDS Digital SEO Monitor

Herramienta de auditoría técnica de SEO para tus propios sitios web.  
Rastreo ético: respeta `robots.txt`, se identifica como bot, no simula usuarios ni toca Google.

**Sitios auditados por defecto:**
- https://asesoriasisapres.com
- https://idsdigital.cl

---

## Qué revisa

| Categoría | Checks |
|---|---|
| **Indexabilidad** | robots.txt, sitemap.xml, meta robots, X-Robots-Tag, canonical, HTTP status, redirecciones |
| **Contenido** | title, meta description, H1/H2, contenido escaso, duplicados de título/descripción |
| **Datos estructurados** | JSON-LD, Organization, LocalBusiness, FAQPage, WebSite, BreadcrumbList |
| **Rendimiento** | Tiempo de respuesta por página |
| **Google Search Console** | Clics, impresiones, CTR, posición promedio, páginas con CTR bajo (oportunidades) |

Cada problema se clasifica como **CRÍTICO**, **MEDIO** o **BAJO** con una recomendación concreta.

---

## Instalación

```bash
cd seo_monitor
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

Copia el archivo de configuración:

```bash
cp .env.example .env
```

---

## Uso

```bash
# Auditar todos los sitios configurados en config.py
python main.py

# Auditar un sitio específico
python main.py --site https://asesoriasisapres.com

# Incluir datos reales de Google Search Console
python main.py --gsc

# Combinado
python main.py --site https://idsdigital.cl --gsc
```

Los reportes se guardan en `reports/`:
- `<dominio>_<fecha>.html` — reporte visual completo
- `<dominio>_<fecha>.json` — datos estructurados para integración

---

## Conectar Google Search Console API

La integración con GSC es opcional. Permite ver clics, impresiones, CTR real y detectar páginas con potencial de mejora.

### Paso 1 — Google Cloud Console

1. Ir a https://console.cloud.google.com/
2. Crear un proyecto nuevo (o usar uno existente)
3. Habilitar **Google Search Console API**:
   - APIs & Services → Enable APIs → buscar "Search Console API" → Habilitar
4. Crear credenciales OAuth 2.0:
   - APIs & Services → Credentials → Create Credentials → OAuth client ID
   - Application type: **Desktop app**
   - Descargar el JSON → renombrar a `credentials.json`
   - Colocar `credentials.json` en la carpeta `seo_monitor/`

### Paso 2 — Configurar OAuth consent screen

- APIs & Services → OAuth consent screen
- User type: External (para uso personal está bien)
- Agregar tu email como Test user

### Paso 3 — Verificar propiedad en Search Console

Tu sitio debe estar verificado en https://search.google.com/search-console/

### Paso 4 — Primera ejecución con GSC

```bash
python main.py --gsc
```

Se abrirá el navegador para autorizar el acceso. Tras autorizarlo, se guardará `token.json` y las siguientes ejecuciones no pedirán autorización.

---

## Configuración avanzada

Edita `config.py` o `.env` para cambiar:

| Variable | Defecto | Descripción |
|---|---|---|
| `MAX_PAGES` | 100 | Máximo de páginas a rastrear por sitio |
| `MAX_DEPTH` | 4 | Profundidad máxima de links |
| `REQUEST_DELAY` | 1.5 | Segundos entre solicitudes |
| `REQUEST_TIMEOUT` | 15 | Timeout por página (segundos) |
| `SLOW_PAGE_THRESHOLD` | 3.0 | Umbral para marcar página como lenta |

Para agregar más sitios, edita `SITES` en `config.py`:

```python
SITES = [
    "https://asesoriasisapres.com",
    "https://idsdigital.cl",
    "https://otrodominio.com",
]
```

---

## Estructura del proyecto

```
seo_monitor/
├── main.py          # Orquestador principal, CLI
├── crawler.py       # Rastreador ético (respeta robots.txt)
├── checks.py        # Todos los checks SEO
├── gsc_client.py    # Integración Google Search Console API
├── report.py        # Generación de reportes HTML y JSON
├── config.py        # Configuración centralizada
├── requirements.txt
├── .env.example
└── reports/         # Reportes generados aquí
```

---

## Nota sobre el User-Agent

El monitor se identifica como:

```
IDS Digital SEO Monitor/1.0 (+https://idsdigital.cl/seo-monitor)
```

Es un bot transparente y ético. Si en algún momento ves sus visitas en tus logs de servidor, es normal: eres tú auditando tu propio sitio.
