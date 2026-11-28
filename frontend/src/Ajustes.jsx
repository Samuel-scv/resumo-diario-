import { useEffect, useState } from "react";

const VAZIO = { nome: "", url: "" };

export default function Ajustes({ api, aoSalvar, aoCancelar }) {
  const [cfg, setCfg] = useState(null);
  const [busca, setBusca] = useState("");
  const [achadas, setAchadas] = useState(null);
  const [novo, setNovo] = useState(VAZIO);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    fetch(`${api}/config`).then((r) => r.json()).then(setCfg).catch(() => setMsg("Backend fora do ar."));
  }, [api]);

  const procurar = async (e) => {
    e.preventDefault();
    try {
      const r = await fetch(`${api}/cidades?q=${encodeURIComponent(busca)}`);
      setAchadas(await r.json());
    } catch {
      setMsg("Não consegui buscar cidades.");
    }
  };

  const escolher = (c) => {
    setCfg({ ...cfg, cidade: { nome: c.nome, lat: c.lat, lon: c.lon } });
    setAchadas(null);
    setBusca("");
  };

  const adicionar = (e) => {
    e.preventDefault();
    const url = novo.url.trim();
    if (!url) return;
    let nome = novo.nome.trim();
    if (!nome) {
      try { nome = new URL(url.includes("://") ? url : `https://${url}`).hostname.replace(/^www\./, ""); }
      catch { nome = url; }
    }
    setCfg({ ...cfg, sites: [...cfg.sites, { ...novo, nome, url }] });
    setNovo(VAZIO);
  };

  const remover = (i) => setCfg({ ...cfg, sites: cfg.sites.filter((_, j) => j !== i) });

  const salvar = async () => {
    const r = await fetch(`${api}/config`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cfg),
    });
    if (!r.ok) return setMsg("Não consegui salvar.");
    await fetch(`${api}/atualizar`, { method: "POST" });
    aoSalvar();
  };

  if (!cfg) return <p className="aviso">{msg || "Carregando…"}</p>;

  return (
    <div className="ajustes">
      <header className="topo">
        <h1>Ajustes</h1>
        <button onClick={aoCancelar}>Voltar</button>
      </header>
      {msg && <p className="aviso">{msg}</p>}

      <h2>Cidade do clima</h2>
      <p>Atual: <strong>{cfg.cidade.nome}</strong></p>
      <form className="linha" onSubmit={procurar}>
        <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Digite o nome da cidade" />
        <button type="submit">Buscar</button>
      </form>
      {achadas && achadas.length === 0 && <p>Nenhuma cidade encontrada.</p>}
      {achadas && achadas.map((c) => (
        <button key={`${c.lat},${c.lon}`} className="opcao" onClick={() => escolher(c)}>
          {c.nome}{c.regiao && `, ${c.regiao}`}{c.pais && ` — ${c.pais}`}
        </button>
      ))}

      <h2>Sites de notícias</h2>
      {cfg.sites.length === 0 && <p>Nenhum site. Adicione abaixo.</p>}
      <ul className="sites">
        {cfg.sites.map((s, i) => (
          <li key={`${s.url}-${i}`}>
            <span><strong>{s.nome}</strong><br /><small>{s.url}</small></span>
            <button onClick={() => remover(i)} aria-label={`Remover ${s.nome}`}>Remover</button>
          </li>
        ))}
      </ul>

      <form className="novo" onSubmit={adicionar}>
        <input value={novo.url} onChange={(e) => setNovo({ ...novo, url: e.target.value })}
               placeholder="Site ou feed RSS (ex.: g1.globo.com/rss/g1)" required />
        <input value={novo.nome} onChange={(e) => setNovo({ ...novo, nome: e.target.value })}
               placeholder="Nome (opcional)" />
        <button type="submit">Adicionar site</button>
      </form>

      <button className="salvar" onClick={salvar}>Salvar e atualizar</button>
    </div>
  );
}
