import assert from "node:assert/strict";
import {test} from "node:test";
import {centavosDigitados,dataValida,montarPedido,preverFatura,rascunhoDoPedido,reciboConfere,lerPendencia,chavePendencia} from "./operacao.js";
const carteira={id:"beneficio",nome:"Benefício fictício (teste)",tipo:"beneficio"};
const cartao={id:"cartao_exemplo",nome:"Cartão de teste",tipo:"cartao",melhor_dia_compra:5,dia_vencimento:12};
const rascunho={carteira:carteira.id,valor:"23,50",descricao:"Refeição fictícia",data_efetiva:"2026-11-26"};
const chave="00000000-0000-4000-8000-000000000001";

test("dinheiro digitado é convertido exatamente em centavos e valores inválidos são recusados",()=>{
  assert.equal(centavosDigitados("0,01"),1);
  assert.equal(centavosDigitados("12.50"),1250);
  assert.equal(centavosDigitados("99999999,99"),9999999999);
  for(const invalido of ["0","-1","1e3","NaN","1.000,00","2,001","100000000"," "]) assert.equal(centavosDigitados(invalido),null);
});

test("o pedido usa a data do gasto, sem pedir nem enviar a fatura",()=>{
  assert.equal(dataValida("2026-02-29","2026-11-26"),false);
  assert.equal(dataValida("2024-02-29","2026-11-26"),true);
  assert.equal(dataValida("2026-11-27","2026-11-26"),false);
  const pedido=montarPedido({...rascunho,competencia_fatura:"2026-12"},carteira,chave,"2026-11-26");
  assert.ok(!Object.hasOwn(pedido,"competencia_fatura"));
  assert.equal(pedido.valor_centavos,2350);
  assert.ok(!Object.hasOwn(montarPedido(rascunho,cartao,chave,"2026-11-26"),"competencia_fatura"));
  assert.throws(()=>montarPedido(rascunho,{...cartao,melhor_dia_compra:null},chave,"2026-11-26"),/ciclo/);
  assert.throws(()=>montarPedido({...rascunho,descricao:"x".repeat(201)},carteira,chave,"2026-11-26"),/200/);
});

test("cada cartão vira no próprio melhor dia, inclusive na mudança de ano",()=>{
  for(const [melhorDia,vencimento] of [[4,10],[5,12]]) {
    const c={...cartao,melhor_dia_compra:melhorDia,dia_vencimento:vencimento};
    for(const [diaEsperado,mesEsperado] of [[melhorDia-1,"2026-12"],[melhorDia,"2027-01"],[31,"2027-01"]]){
      const dia=String(diaEsperado).padStart(2,"0");
      assert.deepEqual(preverFatura(c,"2026-12-"+dia),
        {competencia_fatura:mesEsperado,vencimento_fatura:mesEsperado+"-"+vencimento});
    }
  }
  assert.equal(preverFatura(cartao,"2026-02-30"),null);
  assert.equal(preverFatura(carteira,"2026-12-04"),null);
});

test("restaurar confirmação mantém chave e campos para retry e correção após 422",()=>{
  const pedido=montarPedido(rascunho,carteira,chave,"2026-11-26");
  const pendencia={ambiente:"teste",pedido,carteira};
  const armazenamento=new Map([[chavePendencia("teste"),JSON.stringify(pendencia)]]);
  const anterior=globalThis.sessionStorage;
  globalThis.sessionStorage={getItem:k=>armazenamento.get(k)||null};
  try {
    const restaurada=lerPendencia("teste");
    assert.deepEqual(restaurada,pendencia);
    assert.equal(lerPendencia("real"),null);
    const campos=rascunhoDoPedido(restaurada.pedido);
    assert.equal(campos.valor,"23,50");
    assert.deepEqual(montarPedido(campos,carteira,restaurada.pedido.chave_operacao,"2026-11-26"),pedido);
  } finally { if(anterior===undefined)delete globalThis.sessionStorage;else globalThis.sessionStorage=anterior; }
});

test("confirmação só é aceita se ambiente, chave e todos os dados corresponderem",()=>{
  const tentativa={ambiente:"teste",pedido:montarPedido(rascunho,carteira,chave,"2026-11-26"),carteira};
  const resposta={...tentativa.pedido,id:"gasto-teste",ambiente:"teste",tipo:"beneficio",competencia_fatura:null,vencimento_fatura:null};
  assert.equal(reciboConfere(resposta,tentativa),true);
  for(const alteracao of [{ambiente:"real"},{valor_centavos:2351},{carteira_id:"dinheiro"},{data_efetiva:"2026-11-25"},{competencia_fatura:"2026-12"}]){
    assert.equal(reciboConfere({...resposta,...alteracao},tentativa),false);
  }
});

test("recibo automático traz fatura e vencimento do servidor e replay legado conserva o mês original",()=>{
  const pedido=montarPedido(rascunho,cartao,chave,"2026-11-26");
  const tentativa={ambiente:"teste",pedido,carteira:cartao};
  const recibo={...pedido,id:"recibo",ambiente:"teste",tipo:"cartao",competencia_fatura:"2026-12",vencimento_fatura:"2026-12-12"};
  assert.ok(reciboConfere(recibo,tentativa));
  assert.equal(reciboConfere({...recibo,vencimento_fatura:"2027-01-12"},tentativa),false);
  assert.equal(reciboConfere({...recibo,vencimento_fatura:null},tentativa),false);
  const antiga={...tentativa,pedido:{...pedido,competencia_fatura:"2026-10"}};
  assert.equal(reciboConfere(recibo,antiga),false);
  assert.ok(reciboConfere({...recibo,competencia_fatura:"2026-10",vencimento_fatura:null},antiga));
});
