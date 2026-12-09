import React, { useEffect, useRef, useState } from "react";
import { Dialogo, moeda, nomeMes } from "./Interface.jsx";
import { chavePendencia, efeitoGasto, lerPendencia, montarPedido, preverFatura, rascunhoDoPedido, reciboConfere } from "./operacao.js";

const dataFmt = data => data?.split("-").reverse().join("/") || "A confirmar";
const vazio = () => rascunhoDoPedido(null);

function textoFatura(competencia, vencimento) {
  if (!competencia) return "Fatura a confirmar";
  const mes = nomeMes(competencia).toLocaleLowerCase("pt-BR");
  return "Fatura de " + mes + (vencimento ? " · vence em " + dataFmt(vencimento) : "");
}

export function useOperacao(ambiente) {
  const [dados, definirDados] = useState(null);
  const [erro, definirErro] = useState("");
  const [versao, atualizar] = useState(0);
  useEffect(() => {
    let ativo = true;
    const controle = new AbortController();
    const timeout = setTimeout(() => controle.abort(), 12000);
    definirDados(null);
    definirErro("");
    async function carregar() {
      try {
        if (!["teste"].includes(ambiente)) throw new Error("Ambiente desconhecido. Abra a aplicação pelo endereço local informado.");
        const resposta = await fetch("/api/v1/operacao?ambiente=" + ambiente, {cache:"no-store",signal:controle.signal});
        if (!resposta.ok) throw new Error("Os lançamentos estão indisponíveis. Tente novamente quando o banco local estiver pronto.");
        const resultado = await resposta.json();
        if (resultado.ambiente !== ambiente) throw new Error("Não foi possível confirmar o ambiente dos lançamentos.");
        if (ativo) definirDados(resultado);
      } catch (e) {
        if (ativo) definirErro(e.name === "AbortError" ? "A consulta aos lançamentos demorou demais. Tente novamente." : e.message);
      } finally { clearTimeout(timeout); }
    }
    carregar();
    return () => { ativo = false; clearTimeout(timeout); controle.abort(); };
  }, [ambiente, versao]);
  return {dados:dados?.ambiente === ambiente ? dados : null, erro, atualizar:() => atualizar(v => v + 1)};
}

export function EstadoOperacao({operacao}) {
  if (operacao.erro) return <section className="pg-painel"><p role="alert" className="pg-nota">{operacao.erro}</p><button className="mf-texto" onClick={operacao.atualizar}>Tentar novamente</button></section>;
  return <p className="pg-nota" role="status">Consultando os lançamentos salvos…</p>;
}

export function RegistroGasto({aberto, fechar, ambiente, operacao, aoHistorico, carteiraSugerida = ""}) {
  const [pendencia, definirPendencia] = useState(() => lerPendencia(ambiente));
  const [rascunho, definirRascunho] = useState(() => rascunhoDoPedido(pendencia?.pedido));
  const pendenteRef = useRef(pendencia);
  const [revisao, definirRevisao] = useState(Boolean(pendencia));
  const [salvando, definirSalvando] = useState(false);
  const envioRef = useRef(false);
  const [recibo, definirRecibo] = useState(null);
  const [erro, definirErro] = useState("");
  const dados = operacao.dados;
  const carteira = dados?.carteiras.find(c => c.id === rascunho.carteira);
  const previa = preverFatura(carteira, rascunho.data_efetiva);
  useEffect(() => {
    if (dados) definirRascunho(r => ({...r, carteira:r.carteira || dados.carteiras[0]?.id || "", data_efetiva:r.data_efetiva || dados.data_local}));
  }, [dados]);
  useEffect(() => {
    if (!aberto || pendenteRef.current || salvando) return;
    definirRevisao(false);
    definirErro("");
    if (recibo) {
      novo();
    } else if (carteiraSugerida) {
      definirRascunho(r => ({...r, carteira:carteiraSugerida}));
    }
  }, [aberto, carteiraSugerida]);

  function alterar(campo, valor) {
    definirRascunho(r => ({...r, [campo]:valor}));
    definirErro("");
  }
  function revisar(e) {
    e.preventDefault();
    try { montarPedido(rascunho, carteira, "revisao", dados.data_local); definirErro(""); definirRevisao(true); }
    catch (e) { definirErro(e.message); }
  }
  async function confirmar() {
    if (envioRef.current || recibo || pendenteRef.current?.rejeitada_por_conflito) return;
    envioRef.current = true;
    let tentativa = pendenteRef.current;
    try {
      if (!tentativa) {
        tentativa = {ambiente, pedido:montarPedido(rascunho, carteira, crypto.randomUUID(), dados.data_local),
          carteira:{id:carteira.id,nome:carteira.nome,tipo:carteira.tipo}, previa_fatura:previa};
      }
      sessionStorage.setItem(chavePendencia(ambiente), JSON.stringify(tentativa));
    } catch {
      definirErro("Não foi possível preparar uma confirmação segura nesta aba. Os campos continuam preservados; tente novamente.");
      envioRef.current = false;
      return;
    }
    pendenteRef.current = tentativa;
    definirPendencia(tentativa);
    definirSalvando(true);
    definirErro("");
    const controle = new AbortController();
    const timeout = setTimeout(() => controle.abort(), 12000);
    let confirmado = false;
    try {
      const resposta = await fetch("/api/v1/gastos?ambiente=" + ambiente, {
        method:"POST", headers:{"Content-Type":"application/json","X-Carteira-Demo":"1"},
        body:JSON.stringify(tentativa.pedido), signal:controle.signal,
      });
      const resultado = await resposta.json();
      if (!resposta.ok) {
        if (resposta.status === 409) {
          tentativa = {...tentativa, rejeitada_por_conflito:true};
          pendenteRef.current = tentativa;
          definirPendencia(tentativa);
          try { sessionStorage.setItem(chavePendencia(ambiente), JSON.stringify(tentativa)); }
          catch { /* O snapshot anterior conserva a mesma chave se a aba for recarregada. */ }
          throw new Error("Esta tentativa foi rejeitada: a chave já pertence a um gasto com outros dados. Consulte o histórico antes de descartar a tentativa.");
        }
        if ([400,403,422].includes(resposta.status)) {
          sessionStorage.removeItem(chavePendencia(ambiente));
          definirRascunho(rascunhoDoPedido(tentativa.pedido));
          pendenteRef.current = null;
          definirPendencia(null);
          definirRevisao(false);
          throw new Error(typeof resultado.detail === "string" ? resultado.detail : "Confira os campos do gasto antes de tentar novamente.");
        }
        throw new Error("A resposta não foi confirmada. Tente verificar a mesma confirmação; seus dados estão preservados.");
      }
      if (!reciboConfere(resultado, tentativa)) {
        throw new Error("A resposta não pôde ser conferida. Verifique a mesma confirmação novamente.");
      }
      sessionStorage.removeItem(chavePendencia(ambiente));
      pendenteRef.current = null;
      definirPendencia(null);
      definirRecibo(resultado);
      confirmado = true;
      operacao.atualizar();
    } catch (e) {
      definirErro(e.name === "AbortError" || e instanceof TypeError
        ? "A resposta não foi confirmada. Verifique a mesma confirmação novamente; seus dados estão preservados." : e.message);
    } finally {
      clearTimeout(timeout);
      definirSalvando(false);
      envioRef.current = confirmado;
    }
  }
  function novo() {
    envioRef.current = false;
    definirRecibo(null); definirErro(""); definirRevisao(false);
    definirRascunho({...vazio(),carteira:carteiraSugerida || dados?.carteiras[0]?.id || "",data_efetiva:dados?.data_local || ""});
  }
  function descartarRejeitada() {
    if (envioRef.current || !pendenteRef.current?.rejeitada_por_conflito) return;
    try { sessionStorage.removeItem(chavePendencia(ambiente)); }
    catch { definirErro("Não foi possível descartar a tentativa nesta aba. Tente novamente."); return; }
    pendenteRef.current = null;
    definirPendencia(null);
    novo();
  }
  if (!aberto) return null;
  const r = pendencia?.pedido;
  const exibicao = recibo || (r ? {...r,...pendencia.previa_fatura,carteira_nome:pendencia.carteira.nome,tipo:pendencia.carteira.tipo} : {
    carteira_id:carteira?.id, carteira_nome:carteira?.nome, tipo:carteira?.tipo, descricao:rascunho.descricao,
    valor_centavos:null, data_efetiva:rascunho.data_efetiva, ...previa,
  });
  return <Dialogo titulo={recibo ? "Gasto salvo" : "Registrar gasto"} fechar={fechar}>
    {ambiente === "teste" && <p><strong>Ambiente de teste · dados fictícios</strong></p>}
    <p className="mf-sec">{recibo ? "O lançamento está disponível no histórico." : "Confira o gasto antes de salvar."}</p>
    {revisao || recibo ? <>
      <dl className="mf-revisao"><dt>Carteira</dt><dd>{exibicao.carteira_nome}</dd>
        <dt>Valor informado</dt><dd>{exibicao.valor_centavos === null ? "R$ " + rascunho.valor : moeda(exibicao.valor_centavos)}</dd>
        <dt>Descrição</dt><dd>{exibicao.descricao}</dd>
        <dt>Data do gasto</dt><dd>{dataFmt(exibicao.data_efetiva)}</dd>
        {exibicao.tipo === "cartao" && <><dt>Fatura</dt><dd>{textoFatura(exibicao.competencia_fatura, exibicao.vencimento_fatura)}</dd></>}
        <dt>Efeito do gasto</dt><dd>{efeitoGasto(exibicao.tipo, exibicao.carteira_id)}</dd>
        {recibo && <><dt>Comprovante</dt><dd>{recibo.id}</dd></>}
      </dl>
      {erro && <p role="alert">{erro}</p>}
      {recibo ? <><p role="status">Gasto salvo uma única vez{ambiente === "teste" ? " na base de teste" : ""}.</p><button className="mf-acao" onClick={aoHistorico}>Ver no histórico</button><button className="mf-texto" onClick={novo}>Registrar outro gasto</button></>
        : <><p role="status">{salvando ? "Salvando o gasto…" : pendencia?.rejeitada_por_conflito ? "Tentativa rejeitada por conflito. Descartá-la não altera o gasto já salvo nem envia outro gasto." : pendencia ? "Confirmação pendente. Uma nova tentativa recupera o mesmo lançamento." : "O gasto será salvo somente ao confirmar."}</p>
          {!pendencia?.rejeitada_por_conflito && <button className="mf-acao" disabled={salvando} onClick={confirmar}>{salvando ? "Salvando…" : pendencia ? "Verificar confirmação" : "Confirmar e salvar gasto"}</button>}
          {!pendencia && <button className="mf-texto" disabled={salvando} onClick={() => definirRevisao(false)}>Editar rascunho</button>}
          {pendencia && <button className="mf-texto" onClick={aoHistorico}>Consultar histórico</button>}
          {pendencia?.rejeitada_por_conflito && <button className="mf-texto" disabled={salvando} onClick={descartarRejeitada}>Descartar tentativa rejeitada</button>}
        </>}
    </> : <>
      {!dados ? <EstadoOperacao operacao={operacao}/> : <form className="mf-form" onSubmit={revisar}>
        <label>Carteira<select required value={rascunho.carteira} onChange={e => alterar("carteira",e.target.value)}>{dados.carteiras.map(c => <option key={c.id} value={c.id}>{c.nome}</option>)}</select></label>
        <label>Valor em reais<input required inputMode="decimal" maxLength={11} pattern="[0-9]{1,8}([,.][0-9]{1,2})?" value={rascunho.valor} onChange={e => alterar("valor",e.target.value)}/></label>
        <label>Descrição<input required maxLength={200} value={rascunho.descricao} onChange={e => alterar("descricao",e.target.value)}/></label>
        <label>Data do gasto<input required type="date" min="1900-01-01" max={dados.data_local} value={rascunho.data_efetiva} onChange={e => alterar("data_efetiva",e.target.value)}/></label>
        {carteira?.tipo === "cartao" && <p className="mf-sec" role="status">{previa
          ? textoFatura(previa.competencia_fatura, previa.vencimento_fatura)
          : rascunho.data_efetiva ? "Fatura indisponível para este cartão e data." : "Informe a data da compra para ver a fatura."}</p>}
        {erro && <p role="alert">{erro}</p>}
        <button className="mf-acao">Revisar rascunho</button>
      </form>}
    </>}
  </Dialogo>;
}

export function HistoricoGastos({operacao, registrar}) {
  if (!operacao.dados) return <EstadoOperacao operacao={operacao}/>;
  const dados = operacao.dados;
  const dinheiro = dados.carteiras.filter(c => c.tipo === "dinheiro");
  return <><section className="pg-painel"><div className="pg-cabeca"><h2>Lançamentos confirmados</h2><button className="pg-botao" onClick={registrar}>Registrar gasto</button></div>
    <div className="pg-metricas"><div className="pg-metrica"><span>Efeito dos gastos no caixa</span><strong>{moeda(dados.impacto_caixa_centavos)}</strong><small>Pagamentos com a conta bancária ou em espécie.</small></div>
      {dinheiro.map(c => <div className="pg-metrica" key={c.id}><span>Saldo · {c.nome}</span><strong>{moeda(c.saldo_centavos)}</strong><small>{c.saldo_centavos === null ? "Saldo inicial ainda não informado." : "Saldo inicial e lançamentos confirmados."}</small></div>)}
    </div>
    {dados.gastos.length ? <ul className="pg-lista">{dados.gastos.map(g => <li key={g.id}><div className="pg-dado"><strong>{g.descricao}</strong><span>{g.carteira_nome} · {dataFmt(g.data_efetiva)}</span><span>{g.tipo === "cartao" ? textoFatura(g.competencia_fatura, g.vencimento_fatura) : efeitoGasto(g.tipo, g.carteira_id)}</span><small>Confirmado · {g.id}</small></div><b className="pg-valor">{moeda(g.valor_centavos)}</b></li>)}</ul>
      : <p className="pg-nota">Nenhum gasto confirmado neste ambiente.</p>}
  </section></>;
}
