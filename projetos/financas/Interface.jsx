import React, { useEffect, useRef } from "react";

const desenhos = {
  painel: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
  calendario: <><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M4 10h16"/></>,
  cartoes: <><rect x="2.5" y="5" width="19" height="14" rx="3"/><path d="M3 10h18M6 15h3"/></>,
  planejamento: <><path d="M3 3v17h18M7 15l4-5 3 2 5-7"/></>,
  menu: <><path d="M3 6h18M3 12h18M3 18h18"/><circle cx="8" cy="6" r="2"/><circle cx="17" cy="12" r="2"/><circle cx="10" cy="18" r="2"/></>,
  sino: <><path d="M5 16h14l-2-3V9a5 5 0 0 0-10 0v4l-2 3Zm5 3a2 2 0 0 0 4 0"/></>,
  seta: <><path d="M6 18 18 6M7 6h11v11"/></>,
  voltar: <path d="m14 5-7 7 7 7"/>,
  fechar: <path d="m5 5 14 14M19 5 5 19"/>,
  mais: <path d="M12 4v16M4 12h16"/>,
  filtro: <><path d="m7 10 5 5 5-5"/></>,
  carteira: <><rect x="3" y="6" width="18" height="14" rx="3"/><path d="M4 7V5l12-2v3m5 5h-6v4h6"/></>,
  grupo: <><circle cx="12" cy="12" r="8"/><path d="M8 12h8m-4-4v8"/></>,
};
export function Icone({nome, tamanho=20}) {
  return <svg aria-hidden="true" width={tamanho} height={tamanho} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.55" strokeLinecap="round" strokeLinejoin="round">{desenhos[nome] || desenhos.grupo}</svg>;
}
export function Marca() {
  return <span className="mf-marca"><span aria-hidden="true" className="mf-raio"><i/><i/><i/></span>Carteira demonstrativa</span>;
}
export function Dialogo({titulo, fechar, children}) {
  const ref = useRef(null);
  useEffect(() => {
    const elemento = ref.current;
    const anterior = document.activeElement;
    elemento.showModal();
    return () => { elemento.close(); anterior?.focus?.(); };
  }, []);
  return <dialog className="mf-dialogo" ref={ref} aria-labelledby="mf-dialogo-titulo" onCancel={e=>{e.preventDefault();fechar();}} onClick={e=>{if(e.target===ref.current)fechar();}}>
    <div className="mf-dialogo-interior"><div className="mf-flex"><h2 id="mf-dialogo-titulo">{titulo}</h2><button className="mf-icone" aria-label="Fechar" onClick={fechar}><Icone nome="fechar"/></button></div>{children}</div>
  </dialog>;
}
export const menus = {
  controle: "Controle de gastos", inicio: "Planejamento financeiro", calendario: "Calendário", planejamento: "Resumo do plano",
  orcamento: "Orçamento cotidiano", cartoes: "Faturas dos cartões", dividas: "Dívidas e parcelas",
  receitas: "Receitas e benefícios previstos", veiculo: "Veículo e impostos", simulador: "Simulador",
  reserva: "Patrimônio e reserva", integracoes: "ChatGPT e Dot", historico: "Histórico de gastos",
  configuracoes: "Configurações e backups",
};
export const moeda = valor => Number.isSafeInteger(valor) ? (valor/100).toLocaleString("pt-BR",{style:"currency",currency:"BRL"}) : "A confirmar";
const dt = iso => iso ? new Date(iso.slice(0,10)+"T12:00:00") : null;
export function dataCurta(iso, longo=false) {
  const d=dt(iso);
  if (!d || Number.isNaN(d.valueOf())) return "A confirmar";
  const texto=d.toLocaleDateString("pt-BR",{day:"2-digit",month:longo?"long":"short"});
  return longo ? texto : texto.replace(" de "," ").replace(".","");
}
export function nomeMes(mes,curto=false) {
  const d=dt(mes+"-01");
  if(!d || Number.isNaN(d.valueOf())) return mes;
  const texto=d.toLocaleDateString("pt-BR",{month:curto?"short":"long",year:"numeric"}).replace(".","");
  return curto ? texto.replace(" de "," ") : texto.charAt(0).toLocaleUpperCase("pt-BR")+texto.slice(1);
}
