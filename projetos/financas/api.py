import os

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pathlib import Path
from validacao import validar_gasto, DadosInvalidos

app = FastAPI(title="Carteira demonstrativa")
base = Path(__file__).resolve().parent

@app.get("/", response_class=HTMLResponse)
def inicio():
    return (base / "index.html").read_text(encoding="utf-8")

@app.get("/operacao.js")
def operacao():
    from fastapi.responses import FileResponse
    return FileResponse(base / "operacao.js", media_type="text/javascript")

@app.post("/api/v1/gastos")
@app.post("/gastos")
def confirmar(pedido: dict, ambiente: str = "teste"):
    if ambiente != "teste" or pedido.get("carteira_id") != "dinheiro" or pedido.get("competencia_fatura") is not None:
        raise HTTPException(422, "Use a carteira de demonstração.")
    try:
        d = validar_gasto(pedido)
    except DadosInvalidos as erro:
        raise HTTPException(422, str(erro)) from erro
    chave = d["chave_operacao"]
    with psycopg.connect(os.environ["DATABASE_URL"]) as con, con.cursor() as cur:
        campos = (d["carteira_id"], d["valor_centavos"], d["descricao"], d["data_efetiva"],
                  d["competencia_fatura"])
        cur.execute("""INSERT INTO gastos_demo
                       (chave, carteira, centavos, descricao, dia, competencia)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (chave) DO NOTHING""",
                    (chave, *campos))
        cur.execute("SELECT carteira,centavos,descricao,dia,competencia FROM gastos_demo WHERE chave=%s", (chave,))
        if cur.fetchone() != campos:
            raise HTTPException(409, "Esta chave já corresponde a outro lançamento.")
    return {**d, "ambiente": "teste", "id": chave, "tipo": "dinheiro", "vencimento_fatura": None}


@app.get("/api/v1/operacao")
def consultar(ambiente: str = "teste"):
    if ambiente != "teste":
        raise HTTPException(422, "Ambiente desconhecido.")
    with psycopg.connect(os.environ["DATABASE_URL"]) as con, con.cursor() as cur:
        cur.execute("SELECT chave, carteira, centavos, descricao, dia FROM gastos_demo ORDER BY dia DESC, chave")
        gastos = [{"id": str(chave), "carteira_id": carteira, "carteira_nome": "Carteira fictícia",
                   "tipo": "dinheiro", "valor_centavos": centavos, "descricao": descricao,
                   "data_efetiva": dia} for chave, carteira, centavos, descricao, dia in cur]
    total = sum(g["valor_centavos"] for g in gastos)
    from validacao import hoje_local
    return {"ambiente": ambiente, "data_local": hoje_local(),
            "carteiras": [{"id": "dinheiro", "tipo": "dinheiro",
                          "nome": "Carteira fictícia", "saldo_centavos": None}],
            "impacto_caixa_centavos": -total, "gastos": gastos}
