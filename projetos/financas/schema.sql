CREATE TABLE IF NOT EXISTS gastos_demo (
    chave uuid PRIMARY KEY,
    carteira text NOT NULL,
    centavos bigint NOT NULL CHECK (centavos > 0),
    descricao text NOT NULL,
    dia date NOT NULL,
    competencia text
);
