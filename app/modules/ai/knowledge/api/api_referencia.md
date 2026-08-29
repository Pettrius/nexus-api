# 🔌 Referência Rápida de Endpoints da API NEXUS

Este documento serve como referência de rotas HTTP para o assistente de IA.

---

## 🏢 1. Empresa
* `GET /empresa`: Consulta os dados cadastrais da empresa/tenant.
* `PUT /empresa`: Atualiza razão social, nome fantasia, endereço e contatos.

---

## 👥 2. Pessoas, Cargos & Autenticação
* `POST /auth/login`: Autenticação (retorna JWT `access_token` e `refresh_token`).
* `GET /pessoas`: Lista pessoas cadastradas (filtros: `tipo=cliente|fornecedor|funcionario`).
* `POST /pessoas`: Cadastra nova pessoa.
* `GET /roles`: Lista papéis e permissões de acesso.
* `GET /usuarios`: Lista usuários com credenciais de login.

---

## 📦 3. Produtos e Estoque
* `GET /produtos`: Lista catálogo de produtos (filtros: `nome`, `sku`, `apenas_ativos`).
* `POST /produtos`: Cadastra novo produto com preço de custo, venda e estoque mínimo.
* `GET /produtos/{id}`: Detalhes do produto e estoque.
* `POST /produtos/movimentacoes`: Registra entrada ou saída manual de estoque.
* `POST /produtos/fornecedores`: Vincula fornecedor com preço acordado e prazo.

---

## 🛒 4. Vendas
* `GET /vendas`: Lista ordens de venda emitidas.
* `POST /vendas`: Emite nova ordem com itens e parcelas de pagamento.
* `GET /vendas/{id}`: Detalhes completos da venda com itens e pagamentos.
* `PATCH /vendas/{id}/status`: Atualiza status (`prospecto`, `concluida`, `cancelada`).

---

## 💰 5. Financeiro
* `GET /financeiros/titulos`: Lista contas a pagar e receber (filtros: `tipo`, `status`, `data_inicio`, `data_fim`).
* `POST /financeiros/titulos`: Lança manualmente um novo título financeiro.
* `PATCH /financeiros/titulos/{id}/liquidar`: Registra a quitação/pagamento de um título.
* `GET /financeiros/formas-pagamento`: Lista formas de pagamento cadastradas e taxas.

---

## 🤖 6. Inteligência Artificial
* `POST /ai/chat`: Chat síncrono com o copiloto comercial e acionamento de Skills.
* `POST /ai/chat/stream`: Chat com streaming em tempo real via Server-Sent Events (SSE).
* `POST /ai/insights-vendas`: Relatório estratégico executivo de vendas e finanças.
* `POST /ai/sugestoes-estoque`: Análise preditiva e plano de reposição de itens críticos.
* `GET /ai/configuracao`: Configuração de provedor e BYOK do tenant.
