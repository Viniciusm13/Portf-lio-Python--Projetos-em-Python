# Controle de gastos

Demonstração do fluxo de confirmação. Reutiliza a validação Python e as regras JavaScript de centavos, datas e ciclos de fatura. O modelo de persistência e a tela de demonstração foram adaptados para uma base PostgreSQL vazia.

## Execução

Configure DATABASE_URL no ambiente para uma base de demonstração. Aplique schema.sql nessa base e execute uvicorn api:app. Abra o endereço indicado.

O painel React reutiliza os componentes de confirmação e histórico. Com as dependências do package.json disponíveis, inicie a API na porta 8000 e rode npm run dev. Abra /painel.html no servidor de desenvolvimento.
