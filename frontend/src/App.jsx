import { useEffect, useState } from "react";
import Ajustes from "./Ajustes.jsx";

const API = "http://localhost:8000";

export default function App() {
  const [estado, setEstado] = useState(null);
  const [falhou, setFalhou] = useState(false);
  const [ajustes, setAjustes] = useState(false);

  const carregar = async () => {
    try {
      const r = await fetch(`${API}/resumo`);
      setEstado(await r.json());
      setFalhou(false);
    } catch {
      setFalhou(true);
    }
  };

  useEffect(() => { carregar(); }, []);

  // Enquanto o backend coleta, consulta de novo a cada 4 segundos
  useEffect(() => {
    if (!estado?.atualizando) return;
    const t = setInterval(carregar, 4000);
    return () => clearInterval(t);
  }, [estado?.atualizando]);

  const atualizar = async () => {
    await fetch(`${API}/atualizar`, { method: "POST" });
    setEstado((e) => ({ ...e, atualizando: true }));
  };

  if (falhou) return <main><p className="aviso">Não consegui falar com o backend em {API}. Ele está rodando?</p></main>;
  if (!estado) return <main><p className="aviso">Carregando…</p></main>;

  const { dados, audio, atualizando, erro } = estado;
  const c = dados?.clima;
  const porSite = (dados?.noticias || []).reduce((acc, n) => {
    (acc[n.site] ||= []).push(n);
    return acc;
  }, {});

  if (ajustes) {
    return (
      <main>
        <Ajustes api={API} aoCancelar={() => setAjustes(false)}
                 aoSalvar={() => { setAjustes(false); setEstado((e) => ({ ...e, atualizando: true })); }} />
      </main>
    );
  }

  return (
    <main>
      <header className="topo">
        <h1>Resumo do dia</h1>
        <div className="acoes">
          <button onClick={() => setAjustes(true)}>Ajustes</button>
          <button onClick={atualizar} disabled={atualizando}>
            {atualizando ? "Atualizando…" : "Atualizar agora"}
          </button>
        </div>
      </header>

      {erro && <p className="aviso">Erro na última coleta: {erro}</p>}
      {!dados && atualizando && <p className="aviso">Coleta em andamento…</p>}
      {!dados && !atualizando && !erro && <p className="aviso">Nenhum resumo ainda. Clique em "Atualizar agora".</p>}

      {dados && audio && (
        <section className="player">
          <p>Ouvir o resumo</p>
          <audio controls preload="none" src={`${API}/audio?v=${dados.atualizado_em}`} />
        </section>
      )}
      {dados && !audio && !atualizando && (
        <p className="aviso">O áudio do dia anterior foi apagado. Clique em "Atualizar agora" para gerar um novo.</p>
      )}

      {c && (
        <section className="clima">
          <p className="cidade">{c.cidade}</p>
          <p className="temp">{Math.round(c.temperatura)}°</p>
          <p className="desc">{c.descricao}, sensação de {Math.round(c.sensacao)}°</p>
          <p className="detalhes">
            Mín {Math.round(c.min)}° · Máx {Math.round(c.max)}° · Chuva {c.chuva}% · Vento {Math.round(c.vento)} km/h
          </p>
        </section>
      )}

      {Object.entries(porSite).map(([site, itens]) => (
        <section key={site} className="fonte">
          <h2>{site}</h2>
          {itens.map((n) => (
            <article key={n.url}>
              <h3><a href={n.url} target="_blank" rel="noreferrer">{n.titulo}</a></h3>
              <p>{n.resumo}</p>
            </article>
          ))}
        </section>
      ))}

      {dados && <footer>Atualizado em {new Date(dados.atualizado_em).toLocaleString("pt-BR")}</footer>}
    </main>
  );
}
