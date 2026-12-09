// Valores digitados nunca passam por ponto flutuante antes de virar centavos.
export function centavosDigitados(valor, aceitarZero = false) {
  const partes = /^(\d{1,8})(?:[,.](\d{1,2}))?$/.exec(valor.trim());
  if (!partes) return null;
  const centavos = Number(partes[1]) * 100 + Number((partes[2] || "").padEnd(2, "0"));
  return centavos > 0 || aceitarZero ? centavos : null;
}

export function dataValida(data, hoje) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(data) || data < "1900-01-01" || (hoje && data > hoje)) return false;
  const instante = new Date(data + "T12:00:00Z");
  return !Number.isNaN(instante.valueOf()) && instante.toISOString().slice(0, 10) === data;
}

export function preverFatura(carteira, dataCompra) {
  if (carteira?.tipo !== "cartao" || !dataValida(dataCompra)) return null;
  const { melhor_dia_compra, dia_vencimento } = carteira;
  if (!Number.isInteger(melhor_dia_compra) || !Number.isInteger(dia_vencimento)
    || melhor_dia_compra < 1 || melhor_dia_compra > dia_vencimento || dia_vencimento > 28) return null;
  const [ano, mes, dia] = dataCompra.split("-").map(Number);
  const mesDaFatura = dia >= melhor_dia_compra ? mes : mes - 1; // Mês de Date.UTC começa em zero.
  const vencimento = new Date(Date.UTC(ano, mesDaFatura, dia_vencimento)).toISOString().slice(0, 10);
  return {competencia_fatura:vencimento.slice(0, 7), vencimento_fatura:vencimento};
}

export function montarPedido(rascunho, carteira, chave, hoje) {
  const valor = centavosDigitados(rascunho.valor);
  if (valor === null) throw new Error("Informe um valor maior que zero, sem separador de milhar e com até duas casas decimais.");
  if (!carteira) throw new Error("Escolha uma carteira disponível.");
  const descricao = rascunho.descricao.trim();
  if (!descricao || descricao.length > 200) throw new Error("Informe uma descrição de até 200 caracteres.");
  if (!dataValida(rascunho.data_efetiva, hoje)) throw new Error("Informe uma data válida para o gasto, de 1900 até hoje.");
  if (carteira.tipo === "cartao" && !preverFatura(carteira, rascunho.data_efetiva)) {
    throw new Error("Os dias do ciclo deste cartão estão indisponíveis. Atualize a página e tente novamente.");
  }
  return { chave_operacao: chave, carteira_id: carteira.id, valor_centavos: valor, descricao,
    data_efetiva: rascunho.data_efetiva };
}

export function efeitoGasto(tipo, carteiraId) {
  if (carteiraId === "conta_bancaria") return "Saída da conta bancária";
  return tipo === "dinheiro" ? "Saída do caixa em dinheiro" : tipo === "beneficio"
    ? "Consumo somente desta carteira de benefício" : "Compra na fatura; sem saída do caixa agora";
}

export function chavePendencia(ambiente) { return "demo-confirmacao-" + ambiente; }

export function rascunhoDoPedido(pedido) {
  if (!pedido) return {carteira:"",valor:"",descricao:"",data_efetiva:""};
  return {carteira:pedido.carteira_id, valor:Math.floor(pedido.valor_centavos / 100) + "," + String(pedido.valor_centavos % 100).padStart(2, "0"),
    descricao:pedido.descricao, data_efetiva:pedido.data_efetiva};
}

export function reciboConfere(recibo, tentativa) {
  const {pedido, carteira} = tentativa;
  if (typeof recibo?.id !== "string" || !recibo.id || recibo.ambiente !== tentativa.ambiente
    || recibo.tipo !== carteira.tipo) return false;
  const campos = ["chave_operacao", "carteira_id", "valor_centavos", "descricao", "data_efetiva"];
  if (!campos.every(campo => recibo[campo] === pedido[campo])) return false;
  if (carteira.tipo !== "cartao") return recibo.competencia_fatura == null && recibo.vencimento_fatura == null;
  // Um pedido antigo tinha fatura explícita. Seu reenvio conserva o mês já confirmado.
  if (pedido.competencia_fatura) return recibo.competencia_fatura === pedido.competencia_fatura;
  return dataValida(recibo.vencimento_fatura) && recibo.competencia_fatura === recibo.vencimento_fatura.slice(0, 7);
}

export function lerPendencia(ambiente) {
  try {
    const dado = JSON.parse(sessionStorage.getItem(chavePendencia(ambiente)) || "null");
    if (dado?.ambiente === ambiente && typeof dado.pedido?.chave_operacao === "string"
      && Number.isSafeInteger(dado.pedido?.valor_centavos) && dado.pedido.valor_centavos > 0
      && dado.carteira?.id === dado.pedido.carteira_id) return dado;
  } catch { /* A ausência de uma confirmação pendente não impede abrir o formulário. */ }
  return null;
}
