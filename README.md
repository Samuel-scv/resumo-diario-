# Resumo do dia (FastAPI + React)

Coleta notícias por RSS, resume com o Claude, mostra o clima e gera um áudio narrado.

## Backend (um terminal)
cd backend
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
set ANTHROPIC_API_KEY=sua_chave    # opcional (Mac/Linux: export ...); sem ela o resumo é simples
uvicorn main:app --reload

## Frontend (outro terminal)
cd frontend
npm install
npm run dev     # abre em http://localhost:5173

## Como funciona
- Atualização automática todo dia às 7h; "Atualizar agora" força uma coleta (e gera outro áudio).
- À meia-noite o áudio do dia é apagado.
- Ajustes: busca a cidade pelo nome e adiciona/remove sites (endereço do feed RSS ou da home).
  As escolhas ficam em backend/config.json.
- Voz: variável VOZ (padrão pt-BR-FranciscaNeural; masculina: pt-BR-AntonioNeural).
