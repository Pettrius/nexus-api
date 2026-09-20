# 🚀 Documentação Técnica da API - IntelliData ERP

Esta documentação foi elaborada para orientar o desenvolvimento e integração da interface Frontend (React, Next.js, Vue, etc.).

---

## 🔑 1. Autenticação & Cabeçalhos

### Fluxo de Autenticação Multi-Tenant
1. O usuário faz login enviando `identificador` (código da empresa/tenant), `email` e `senha`.
2. A API retorna `access_token` e `refresh_token` (JWT).
3. Todas as requisições protegidas devem enviar o token no cabeçalho HTTP:
   ```http
   Authorization: Bearer <access_token>
   Content-Type: application/json
   ```

---

## 🔐 2. Módulo: Autenticação (`/auth`)

### 🔹 `POST /auth/login`
Autentica o usuário e retorna os tokens JWT.

* **Request Body:**
  ```json
  {
    "identificador": "demo",
    "email": "admin@demo.com",
    "senha": "admin123"
  }
  ```
* **Response (200 OK):**
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "refresh_token": "eyJhbGciOi...",
    "token_type": "bearer"
  }
  ```
* **Erros Comuns:** `401 Unauthorized` (Empresa inválida ou credenciais incorretas).

---

### 🔹 `POST /auth/refresh`
Renova o `access_token` utilizando um `refresh_token` válido.

* **Request Body:**
  ```json
  {
    "refresh_token": "eyJhbGciOi..."
  }
  ```
* **Response (200 OK):** TokenResponse idêntico ao login.

---

## 🏢 3. Módulo: Empresa (`/empresa`)

### 🔹 `GET /empresa/`
Retorna as informações do perfil da empresa ativa.

* **Response (200 OK):**
  ```json
  {
    "id": 1,
    "nome": "INTELLIDATA INFORMATICA LTDA",
    "telefone": "11999999999",
    "email": "contato@intellidata.com.br",
    "logradouro": "Rua Exemplo, 123",
    "cidade": "Sao Paulo",
    "estado": "SP",
    "cep": "01000-000",
    "logo_url": null,
    "data_cadastro": "2026-07-28T21:00:00"
  }
  ```

### 🔹 `POST /empresa/`
Cadastra os dados da empresa (geralmente executado na inicialização).

* **Request Body:**
  ```json
  {
    "nome": "INTELLIDATA INFORMATICA LTDA",
    "telefone": "11999999999",
    "email": "contato@intellidata.com.br",
    "logradouro": "Rua Exemplo, 123",
    "cidade": "Sao Paulo",
    "estado": "SP",
    "cep": "01000-000",
    "logo_url": null
  }
  ```

### 🔹 `PUT /empresa/`
Atualização parcial dos dados da empresa do tenant logado (sem necessidade de passar ID na URL).

---


## 📄 Paginação das listagens

Todas as listagens aceitam `skip` e `limit` e devolvem, no cabeçalho
`X-Total-Count`, quantos registros o filtro encontrou ao todo — é esse número
que as telas usam para desenhar o paginador. O cabeçalho é exposto via CORS.

```http
GET /pessoas?skip=20&limit=10&busca=ana
X-Total-Count: 137
```

O filtro `busca` procura em vários campos de uma vez:

| Listagem | `busca` cobre |
| --- | --- |
| `/pessoas` | nome, e-mail, cidade, bairro, CPF/CNPJ e telefone (com ou sem máscara) |
| `/produtos` | nome, SKU e código de barras |
| `/vendas` | número da venda, nome do cliente, status e observações |
| `/titulos` | descrição, observações, nome da pessoa, nome da categoria e `#id` |

---

## 👥 4. Módulo: Pessoas, Roles e Usuários

### 🔹 Pessoas (`/pessoas`)
Gerencia Clientes, Fornecedores e Colaboradores.

* **`GET /pessoas?skip=0&limit=50&busca=ana`**: Lista pessoas cadastradas.
* **`POST /pessoas`**: Cadastra nova pessoa.
  ```json
  {
    "nome": "Ana Silva",
    "cpf_cnpj": "12345678901",
    "email": "ana.silva@email.com",
    "telefone": "11988887777",
    "is_cliente": true,
    "is_fornecedor": false,
    "is_funcionario": false,
    "role_id": null
  }
  ```
* **`GET /pessoas/{id}`**: Detalhes da pessoa.
* **`PUT /pessoas/{id}`**: Atualiza pessoa.
* **`DELETE /pessoas/{id}`**: Remove pessoa.

---

### 🔹 Permissões / Roles (`/roles`)
* **`GET /roles`**: Lista papéis de acesso (ex: Administrador, Vendedor).
* **`POST /roles`**:
  ```json
  {
    "nome": "Vendedor",
    "descricao": "Acesso a emissao de vendas e cadastro de clientes"
  }
  ```
* **`PUT /roles/{id}`** | **`DELETE /roles/{id}`**

---

### 🔹 Usuários (`/usuarios`)
* **`GET /usuarios?skip=0&limit=50`**: Lista credenciais de acesso ao sistema.
* **`POST /usuarios`**: Vincula um login a uma Pessoa cadastrada.
  ```json
  {
    "pessoa_id": 2,
    "email": "vendedor1@demo.com",
    "senha": "vend123"
  }
  ```

---

## 📦 5. Módulo: Produtos & Estoque (`/produtos`)

### 🔹 Catálogo de Produtos (`/produtos`)
* **`GET /produtos?skip=0&limit=50&fornecedor_id=1&busca=caneta`**: Lista produtos e seus saldos em estoque (filtros opcionais por `fornecedor_id` e `busca`).
* **`GET /produtos/fornecedor/{fornecedor_id}`**: Lista todos os produtos associados a um fornecedor específico (seja como fornecedor principal ou vinculado na tabela de cotações).
* **`POST /produtos`**:
  ```json
  {
    "nome": "Mouse Sem Fio Logitech",
    "descricao": "Mouse optico USB 2.4GHz",
    "codigo_barras": "7891234567890",
    "sku": "SKU-LOGI-01",
    "unidade_medida": "un",
    "preco_custo": 50.00,
    "preco_venda": 120.00,
    "estoque_minimo": 5.0,
    "fornecedor_id": 1
  }
  ```
* **`GET /produtos/{id}`** | **`PUT /produtos/{id}`** | **`DELETE /produtos/{id}`**


---

### 🔹 Movimentações de Estoque (`/produtos/movimentacoes`)
* **`GET /produtos/{produto_id}/movimentacoes?skip=0&limit=50`**: Histórico de entradas/saídas do produto.
* **`POST /produtos/movimentacoes`**: Registra entrada ou saída manual de estoque.
  ```json
  {
    "produto_id": 1,
    "tipo_movimentacao": "entrada",
    "quantidade": 20.0,
    "preco_unitario": 50.00,
    "motivo": "Compra de lote reposicao",
    "referencia_tipo": "nota_fiscal",
    "referencia_id": 1050
  }
  ```

---

## 🛒 6. Módulo: Vendas (`/vendas`)

### 🔹 `POST /vendas/`
Emite uma nova venda com múltiplos itens e pagamentos (atualiza o estoque e gera valores líquidos).

* **Request Body:**
  ```json
  {
    "cliente_id": 1,
    "vendedor_id": 2,
    "percentual_desconto": 5.0,
    "observacoes": "Venda realizada com desconto promocional",
    "itens": [
      {
        "produto_id": 1,
        "quantidade": 2.0,
        "preco_unitario": 120.00
      }
    ],
    "pagamentos": [
      {
        "forma_pagamento_id": 2,
        "valor": 228.00
      }
    ]
  }
  ```
* **Response (201 Created):**
  ```json
  {
    "id": 1,
    "numero_venda": 101,
    "cliente_id": 1,
    "vendedor_id": 2,
    "valor_sem_desconto": 240.00,
    "percentual_desconto": 5.0,
    "valor_com_desconto": 228.00,
    "valor_taxa_pagamento": 0.00,
    "valor_liquido": 228.00,
    "status": "concluida",
    "observacoes": "Venda realizada com desconto promocional",
    "data_venda": "2026-07-28T21:30:00"
  }
  ```

---

### 🔹 Outras Rotas de Venda
* **`GET /vendas?skip=0&limit=50`**: Lista historico de vendas. Filtros: `cliente_id`, `status`, `busca`, `data_inicio` e `data_fim`. Cada venda já vem com `cliente_nome` e `vendedor_nome`.
* **`GET /vendas/{id}`**: Detalhes da venda.
* **`GET /vendas/{id}/itens`**: Lista apenas os itens pertencentes a esta venda.
* **`GET /vendas/{id}/pagamentos`**: Lista as parcelas/pagamentos da venda.
* **`PUT /vendas/{id}`**: Atualiza o status (`"prospecto"`, `"concluida"`, `"cancelada"`).

---

## 💰 7. Módulo: Financeiro

### 🔹 Títulos (Contas a Pagar / Contas a Receber) (`/titulos`)
* **`GET /titulos?skip=0&limit=50`**: Lista todos os títulos financeiros. Filtros: `tipo`, `status` (incluindo `vencido`, que é pendente fora do prazo), `pessoa_id`, `categoria_id`, `data_inicio`, `data_fim`, `data_tipo` (`vencimento`, `pagamento` ou `qualquer`), `busca` e `ordem`. Cada título já vem com `pessoa_nome` e `categoria_nome`.
* Títulos gerados por uma venda (`venda_id` preenchido) não aceitam alteração de valor, vencimento ou forma de pagamento, nem exclusão: esses dados pertencem à venda.
* **`POST /titulos`**:
  ```json
  {
    "tipo": "despesa",
    "descricao": "Pagamento de Aluguel",
    "categoria_id": 2,
    "valor": 2500.00,
    "data_vencimento": "2026-08-10",
    "forma_pagamento_id": 5,
    "pessoa_id": null,
    "venda_id": null,
    "observacoes": "Conta referente a agosto"
  }
  ```
* **`PUT /titulos/{id}`**: Atualiza status do título (ex: `status: "pago"`, `data_pagamento: "2026-08-10"`).

---

### 🔹 Formas de Pagamento (`/formas-pagamento`)
* **`GET /formas-pagamento`**: Lista cartões, PIX, dinheiro, boleto.
* **`POST /formas-pagamento`**:
  ```json
  {
    "nome": "Cartao de Credito 1x",
    "taxa_percentual": 2.5,
    "taxa_fixa": 0.00,
    "dias_recebimento": 30
  }
  ```

---

### 🔹 Categorias Financeiras (`/categorias-financeiras`)
* **`GET /categorias-financeiras`**: Lista centros de custo / categorias.
* **`POST /categorias-financeiras`**:
  ```json
  {
    "nome": "Vendas de Produtos",
    "tipo": "receita",
    "descricao": "Receitas provenientes de vendas diretas"
  }
  ```

---

## 🤖 8. Módulo: Inteligência Artificial Local (Ollama) (`/ai`)

### 🔹 `POST /ai/chat`
Conversa com o assistente virtual do sistema para dúvidas comerciais/operacionais e **consultas diretas aos dados reais da empresa (clientes, produtos, estoque, vendas e financeiro)** com suporte a histórico multi-turn.

* **Headers:** `Authorization: Bearer <access_token>`
* **Request Body:**
  ```json
  {
    "prompt": "Quantos produtos temos com estoque abaixo do mínimo e quais são eles?",
    "contexto_adicional": "Opcional: contexto da tela atual ou notas extras",
    "historico": [
      { "role": "user", "content": "Olá, quem é você?" },
      { "role": "assistant", "content": "Sou o assistente oficial do IntelliData ERP!" }
    ]
  }
  ```
* **Response (200 OK):**
  ```json
  {
    "resposta": "Atualmente temos 2 produtos com estoque crítico: Monitor LG (saldo 2 un, mínimo 5) e Teclado Mecânico...",
    "modelo": "gemma4:e4b",
    "status": "sucesso"
  }
  ```
