import asyncio, json, os, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import feedparser
import requests
import trafilatura
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
CACHE = BASE / "cache.json"
AUDIO = BASE / "resumo.mp3"
CONFIG = BASE / "config.json"
VOZ = os.getenv("VOZ", "pt-BR-FranciscaNeural")  # masculina: pt-BR-AntonioNeural
NOTICIAS_POR_SITE = int(os.getenv("NOTICIAS_POR_SITE", "5"))
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

CODIGOS = {0: "Céu limpo", 1: "Quase limpo", 2: "Parcialmente nublado", 3: "Nublado",
           45: "Neblina", 48: "Neblina", 51: "Garoa", 53: "Garoa", 55: "Garoa forte",
           61: "Chuva fraca", 63: "Chuva", 65: "Chuva forte", 80: "Pancadas de chuva",
           81: "Pancadas de chuva", 82: "Pancadas fortes", 95: "Tempestade"}


class Site(BaseModel):
    nome: str
    url: str


class Cidade(BaseModel):
    nome: str
    lat: float
    lon: float


class Config(BaseModel):
    sites: list[Site]
    cidade: Cidade


app = FastAPI(title="Resumo diário")
app.add_middleware(CORSMiddleware,
                   allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

estado = {"atualizando": False, "erro": None}


# ---------- Configuração (cidade e sites) ----------
def carregar_config():
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    return {  # primeira execução: usa sites.json e a cidade padrão
        "sites": json.loads((BASE / "sites.json").read_text(encoding="utf-8")),
        "cidade": {"nome": os.getenv("CIDADE", "Pelotas"),
                   "lat": float(os.getenv("LAT", "-31.77")),
                   "lon": float(os.getenv("LON", "-52.34"))},
    }


def salvar_config(cfg):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- Clima ----------
def clima(cidade):
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=15, params={
        "latitude": cidade["lat"], "longitude": cidade["lon"], "timezone": "America/Sao_Paulo",
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
    })
    r.raise_for_status()
    d = r.json()
    return {
        "cidade": cidade["nome"],
        "temperatura": d["current"]["temperature_2m"],
        "sensacao": d["current"]["apparent_temperature"],
        "vento": d["current"]["wind_speed_10m"],
        "descricao": CODIGOS.get(d["current"]["weather_code"], "—"),
        "max": d["daily"]["temperature_2m_max"][0],
        "min": d["daily"]["temperature_2m_min"][0],
        "chuva": d["daily"]["precipitation_probability_max"][0],
    }


def clima_seguro(cidade):
    """Tenta 3 vezes; se falhar, segue sem clima (as notícias não são perdidas)."""
    for tentativa in range(3):
        try:
            return clima(cidade)
        except Exception as e:
            print(f"Clima falhou ({tentativa + 1}/3): {e}")
            time.sleep(3)
    return None


# ---------- Resumo e áudio ----------
def resumir(titulo, texto):
    texto = texto[:6000]
    if os.getenv("ANTHROPIC_API_KEY") and texto:
        try:
            import anthropic
            msg = anthropic.Anthropic().messages.create(
                model="claude-sonnet-5-5", max_tokens=300,
                messages=[{"role": "user", "content":
                    f"Resuma esta notícia em português, em 2 a 3 frases objetivas.\n\nTítulo: {titulo}\n\n{texto}"}])
            return msg.content[0].text.strip()
        except Exception as e:
            print(f"Resumo pelo Claude falhou, usando versão simples: {e}")
    # Sem chave (ou com falha): usa as primeiras frases do texto
    return ". ".join(texto.split(". ")[:3])[:400]


def roteiro(dados):
    """Monta o texto que será falado."""
    c = dados["clima"]
    hora = datetime.now().hour
    saudacao = "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
    partes = [f"{saudacao}."]
    if c:
        partes += [
            f"Agora em {c['cidade']} faz {round(c['temperatura'])} graus, {c['descricao'].lower()}.",
            f"A mínima de hoje é {round(c['min'])} e a máxima {round(c['max'])} graus, "
            f"com {c['chuva']} por cento de chance de chuva.",
        ]
    partes.append("Vamos às notícias.")
    for n in dados["noticias"]:
        partes.append(f"{n['site']}: {n['titulo']}. {n['resumo']}")
    return "\n\n".join(partes)


def gerar_audio(dados):
    import edge_tts
    asyncio.run(edge_tts.Communicate(roteiro(dados), VOZ).save(str(AUDIO)))


def apagar_audio():
    try:
        AUDIO.unlink(missing_ok=True)
    except OSError as e:  # arquivo em uso (ex.: sendo tocado ou gerado)
        print(f"Não consegui apagar o áudio: {e}")


# ---------- Coleta das notícias (RSS + extração do texto) ----------
def baixar(url):
    r = requests.get(url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r


def listar_links(site):
    """Aceita o endereço do feed RSS ou da home (tenta achar o feed sozinho)."""
    url = site["url"]
    r = baixar(url)
    feed = feedparser.parse(r.content)
    if not feed.entries:
        tag = re.search(r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', r.text, re.I)
        href = tag and re.search(r'href=["\']([^"\']+)', tag.group(0))
        if href:
            feed = feedparser.parse(baixar(urljoin(url, href.group(1))).content)
    if feed.entries:
        return [(e.link, e.get("title", "")) for e in feed.entries[:NOTICIAS_POR_SITE]]
    from trafilatura.feeds import find_feed_urls
    return [(link, "") for link in find_feed_urls(url)[:NOTICIAS_POR_SITE]]


def ler_materia(site, link, titulo):
    try:
        html = baixar(link).content  
        texto = trafilatura.extract(html, include_comments=False) or ""
        if not titulo:
            meta = trafilatura.extract_metadata(html)
            titulo = meta.title if meta and meta.title else link
        return {"site": site["nome"], "titulo": titulo, "url": link,
                "resumo": resumir(titulo, texto)}
    except Exception as e:
        print(f"Erro em {link}: {e}")
        return None


def coletar(sites):
    tarefas = []
    for site in sites:
        try:
            tarefas += [(site, link, titulo) for link, titulo in listar_links(site)]
        except Exception as e:
            print(f"Erro em {site['nome']}: {e}")
    with ThreadPoolExecutor(max_workers=6) as ex:
        resultados = list(ex.map(lambda t: ler_materia(*t), tarefas))
    return [n for n in resultados if n and n["resumo"]]


def atualizar():
    if estado["atualizando"]:
        return
    estado.update(atualizando=True, erro=None)
    try:
        cfg = carregar_config()
        dados = {"atualizado_em": datetime.now().isoformat(timespec="minutes"),
                 "clima": clima_seguro(cfg["cidade"]), "noticias": coletar(cfg["sites"])}
        CACHE.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        gerar_audio(dados)
    except Exception as e:
        estado["erro"] = str(e)
    finally:
        estado["atualizando"] = False


# ---------- Agenda ----------
scheduler = BackgroundScheduler()
scheduler.add_job(atualizar, "cron", hour=7)                 # coleta diária às 7h
scheduler.add_job(apagar_audio, "cron", hour=0, minute=0)    # apaga o áudio à meia-noite


@app.on_event("startup")
def iniciar():
    scheduler.start()
    # Se o backend ficou desligado à meia-noite, remove o áudio de outro dia
    if AUDIO.exists():
        dia_audio = datetime.fromtimestamp(AUDIO.stat().st_mtime).date()
        if dia_audio != datetime.now().date():
            apagar_audio()
    if not CACHE.exists():
        threading.Thread(target=atualizar, daemon=True).start()


# ---------- Rotas ----------
@app.get("/resumo")
def resumo():
    dados = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else None
    return {"dados": dados, "audio": AUDIO.exists(), **estado}


@app.post("/atualizar")
def forcar():
    threading.Thread(target=atualizar, daemon=True).start()
    return {"atualizando": True}


@app.get("/audio")
def audio():
    if not AUDIO.exists():
        raise HTTPException(404, "Áudio não encontrado")
    return FileResponse(AUDIO, media_type="audio/mpeg")


@app.get("/config")
def ler_config():
    return carregar_config()


@app.put("/config")
def gravar_config(cfg: Config):
    for site in cfg.sites:
        site.url = site.url.strip()
        if not site.url:
            raise HTTPException(400, "Site sem endereço")
        if not site.url.startswith(("http://", "https://")):
            site.url = "https://" + site.url
    salvar_config(cfg.model_dump())
    return cfg


@app.get("/cidades")
def buscar_cidades(q: str):
    if len(q.strip()) < 2:
        return []
    r = requests.get("https://geocoding-api.open-meteo.com/v1/search", timeout=10,
                     params={"name": q.strip(), "count": 6, "language": "pt"})
    r.raise_for_status()
    return [{"nome": c["name"], "regiao": c.get("admin1", ""), "pais": c.get("country", ""),
             "lat": c["latitude"], "lon": c["longitude"]}
            for c in r.json().get("results", [])]
