"""Confirmação explícita, histórico e efeitos por carteira no PostgreSQL local."""

import re
import unicodedata
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import os

# Cada ambiente tem o próprio banco. Não há alternativa quando o escolhido falhar.
AMBIENTES = {"teste": "demonstracao"}
CAMPOS = {"chave_operacao", "carteira_id", "valor_centavos", "descricao", "data_efetiva",
          "competencia_fatura"}
LIMITE_DESCRICAO = 200
VALOR_MAXIMO = 9_999_999_999
# Controles, separadores de linha/parágrafo e substitutos isolados não chegam ao banco.
CATEGORIAS_RECUSADAS = {"Cc", "Cs", "Zl", "Zp"}


class DadosInvalidos(ValueError):
    """Pedido recusado antes de qualquer gravação. A mensagem pode ser exibida."""


class Conflito(ValueError):
    """O valor informado conflita com um registro já confirmado."""


class Indisponivel(Exception):
    """Banco, configuração ou resposta indisponíveis. O resultado deve ser verificado."""


def hoje_local():
    return datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "UTC"))).date()


def validar_ambiente(ambiente):
    if ambiente not in AMBIENTES:
        raise DadosInvalidos("Ambiente desconhecido. Use teste.")
    return ambiente


def data_operacional(texto, hoje=None):
    if not isinstance(texto, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", texto):
        raise DadosInvalidos("Informe a data no formato AAAA-MM-DD.")
    try:
        dia = date.fromisoformat(texto)
    except ValueError:
        dia = None
    if dia is None or not date(1900, 1, 1) <= dia <= (hoje or hoje_local()):
        raise DadosInvalidos("Informe uma data válida, que não esteja no futuro.")
    return dia


def id_carteira(ident):
    if not isinstance(ident, str) or not re.fullmatch(r"[a-z_]{1,40}", ident):
        raise DadosInvalidos("Carteira inválida.")
    return ident


def validar_gasto(dados, hoje=None):
    obrigatorios = CAMPOS - {"competencia_fatura"}
    if not isinstance(dados, dict) or not obrigatorios <= dados.keys() or dados.keys() - CAMPOS:
        raise DadosInvalidos("Informe carteira, valor, descrição, data e a chave de confirmação.")
    for campo in ("chave_operacao", "carteira_id", "descricao", "data_efetiva"):
        if not isinstance(dados[campo], str):
            raise DadosInvalidos("Carteira, descrição, data e chave de confirmação devem ser texto.")
    valor = dados["valor_centavos"]
    if type(valor) is not int or not 1 <= valor <= VALOR_MAXIMO:
        raise DadosInvalidos("Informe um valor positivo de até R$ 99.999.999,99, em centavos inteiros.")
    descricao = dados["descricao"].strip()
    if not 1 <= len(descricao) <= LIMITE_DESCRICAO:
        raise DadosInvalidos(f"A descrição deve conter entre 1 e {LIMITE_DESCRICAO} caracteres.")
    if any(unicodedata.category(c) in CATEGORIAS_RECUSADAS for c in descricao):
        raise DadosInvalidos("Remova quebras de linha e caracteres de controle da descrição.")
    try:
        chave = str(UUID(dados["chave_operacao"]))
    except ValueError:
        chave = None
    if chave != dados["chave_operacao"]:
        raise DadosInvalidos("Chave de confirmação inválida.")
    efetiva = data_operacional(dados["data_efetiva"], hoje)
    competencia = dados.get("competencia_fatura")
    if competencia is not None and (not isinstance(competencia, str)
                                    or not re.fullmatch(r"[12][0-9]{3}-(0[1-9]|1[0-2])", competencia)):
        raise DadosInvalidos("Informe a competência da fatura no formato AAAA-MM.")
    return {"chave_operacao": chave, "carteira_id": id_carteira(dados["carteira_id"]), "valor_centavos": valor,
            "descricao": descricao, "data_efetiva": efetiva, "competencia_fatura": competencia}
