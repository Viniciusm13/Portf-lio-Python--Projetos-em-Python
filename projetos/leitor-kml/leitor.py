import argparse
import html
import json
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

class LeitorTabelaHTML(HTMLParser):

    def __init__(self):
        super().__init__()

        self.dentro_linha = False
        self.dentro_celula = False

        self.linha_atual = []
        self.celula_atual = []
        self.linhas = []

    def handle_starttag(self, tag, attrs):

        tag = tag.lower()

        if tag == "tr":
            self.dentro_linha = True
            self.linha_atual = []

        elif tag in ("td", "th") and self.dentro_linha:
            self.dentro_celula = True
            self.celula_atual = []

        elif tag == "br" and self.dentro_celula:
            self.celula_atual.append(" ")

    def handle_data(self, data):

        if self.dentro_celula:
            self.celula_atual.append(data)

    def handle_endtag(self, tag):

        tag = tag.lower()

        if tag in ("td", "th") and self.dentro_celula:

            texto = " ".join(self.celula_atual)
            texto = limpar_texto(texto)

            self.linha_atual.append(texto)

            self.dentro_celula = False
            self.celula_atual = []

        elif tag == "tr" and self.dentro_linha:

            if self.linha_atual:
                self.linhas.append(self.linha_atual)

            self.dentro_linha = False
            self.linha_atual = []


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================

def nome_tag(elemento):
    """
    Remove o namespace XML.
    """

    return elemento.tag.split("}")[-1]


def limpar_texto(valor):

    if valor is None:
        return ""

    valor = html.unescape(str(valor))
    valor = re.sub(r"\s+", " ", valor)

    return valor.strip()


def normalizar_campo(campo):
    """
    Exemplo:
    Nome do setor -> NOME_DO_SETOR
    codigo -> CODIGO
    """

    campo = limpar_texto(campo).upper()
    campo = re.sub(r"[^A-Z0-9]+", "_", campo)

    return campo.strip("_")


def texto_elemento(elemento):

    if elemento is None:
        return ""

    return limpar_texto(
        "".join(elemento.itertext())
    )


def ler_xml_kml(caminho):
    """
    Abre tanto KML quanto KMZ.
    """

    if caminho.suffix.lower() == ".kml":
        return caminho.read_bytes()

    if caminho.suffix.lower() == ".kmz":

        with zipfile.ZipFile(caminho, "r") as kmz:

            arquivos_kml = [
                nome
                for nome in kmz.namelist()
                if nome.lower().endswith(".kml")
            ]

            if not arquivos_kml:
                raise RuntimeError(
                    "Nenhum arquivo KML foi encontrado dentro do KMZ."
                )

            # Prioriza doc.kml
            nome_kml = next(
                (
                    nome
                    for nome in arquivos_kml
                    if Path(nome).name.lower() == "doc.kml"
                ),
                arquivos_kml[0]
            )

            print(f"KML interno encontrado: {nome_kml}")

            return kmz.read(nome_kml)

    raise ValueError(
        "O arquivo precisa ser KML ou KMZ."
    )


def identificar_geometria(placemark):

    tags = {
        nome_tag(elemento)
        for elemento in placemark.iter()
    }

    if "Polygon" in tags:
        return "POLIGONO"

    if "Point" in tags:
        return "PONTO"

    return "OUTRO"


# ============================================================
# EXTRAÇÃO DOS ATRIBUTOS
# ============================================================

def extrair_extended_data(placemark):
    """
    Extrai campos estruturados do KML.
    """

    atributos = {}

    for elemento in placemark.iter():

        tag = nome_tag(elemento)

        if tag == "Data":

            campo = elemento.attrib.get("name")

            if not campo:
                continue

            campo = normalizar_campo(campo)
            valor = ""

            for filho in elemento.iter():

                if nome_tag(filho) == "value":
                    valor = texto_elemento(filho)
                    break

            atributos[campo] = valor

        elif tag == "SimpleData":

            campo = elemento.attrib.get("name")

            if not campo:
                continue

            campo = normalizar_campo(campo)
            atributos[campo] = texto_elemento(elemento)

    return atributos


def extrair_tabela_description(placemark):
    """
    Extrai a tabela HTML exibida no popup.
    """

    atributos = {}
    descricao = None

    for filho in list(placemark):

        if nome_tag(filho) == "description":
            descricao = filho
            break

    if descricao is None:
        return atributos

    conteudo = "".join(descricao.itertext())

    if not conteudo:
        return atributos

    conteudo = html.unescape(conteudo)

    leitor = LeitorTabelaHTML()
    leitor.feed(conteudo)

    for linha in leitor.linhas:

        if len(linha) < 2:
            continue

        campo = normalizar_campo(linha[0])
        valor = limpar_texto(" ".join(linha[1:]))

        if campo:
            atributos[campo] = valor

    return atributos


def extrair_atributos(placemark):

    atributos = extrair_extended_data(placemark)
    atributos_description = extrair_tabela_description(placemark)

    for campo, valor in atributos_description.items():

        if campo not in atributos or not atributos[campo]:
            atributos[campo] = valor

    return atributos


def montar_registro(atributos, colunas):
    """
    Mantém apenas as colunas esperadas para cada geometria.
    """

    return {
        coluna: atributos.get(coluna, "")
        for coluna in colunas
    }


# ============================================================
# PROCESSAMENTO
# ============================================================


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arquivo", type=Path)
    args = parser.parse_args()
    raiz = ElementTree.fromstring(ler_xml_kml(args.arquivo))
    for elemento in raiz.iter():
        if nome_tag(elemento) == "Placemark":
            print(json.dumps({"tipo": identificar_geometria(elemento),
                              "atributos": extrair_atributos(elemento)}, ensure_ascii=False))
