# 🚀 IntelliData - API de Gestão Comercial Multi-Tenant & IA

Backend RESTful de alta performance para a plataforma de **Gestão Comercial IntelliData**. Desenvolvido com **FastAPI**, **SQLAlchemy 2.0**, **MySQL** e **Alembic**, conta com arquitetura **Multi-Tenant com isolamento físico de banco de dados**, controle de acesso baseado em papéis (**RBAC**), pool dinâmico de conexões e um agente autônomo de **Inteligência Artificial Híbrida** (**Google Gemini** e **Ollama Local / IBM Granite 3.2**) com **Tool Calling nativo**.

---

## 📋 Sumário
- [Funcionalidades Principais](#-funcionalidades-principais)
- [Tecnologias Utilizadas](#-tecnologias-utilizadas)
- [Pré-requisitos](#-pré-requisitos)
- [Passo a Passo de Instalação e Execução](#-passo-a-passo-de-instalação-e-execução)
- [Configurações de Ambiente (.env)](#-configurações-de-ambiente-env)
- [Dados de Acesso Padrão (Ambiente Demo)](#-dados-de-acesso-padrão-ambiente-demo)
- [Arquitetura Multi-Tenant & Bancos de Dados](#-arquitetura-multi-tenant--bancos-de-dados)
- [Segurança & Controle de Acesso (RBAC)](#-segurança--controle-de-acesso-rbac)
- [Catálogo de Endpoints da API](#-catálogo-de-endpoints-da-api)
- [Agente de Inteligência Artificial (Skills & Tool Calling)](#-agente-de-inteligência-artificial-skills--tool-calling)
- [Como Testar a API (Swagger, ReDoc e Insomnia)](#-como-testar-a-api)
- [Testes Automatizados & Qualidade de Código](#-testes-automatizados--qualidade-de-código)
- [Migrações de Banco (Alembic)](#-migrações-de-banco-alembic)
- [Estrutura do Projeto](#-estrutura-do-projeto)
- [Integração com o Frontend](#-integração-com-o-frontend)

---

## ✨ Funcionalidades Principais

* **Arquitetura Multi-Tenant Nativa (Database-per-Tenant)**:
  * Banco de catálogo central (`gestao_comercial_catalogo`) para provisionamento, controle de inquilinos e status.
  * Banco dedicado e isolado para cada empresa/inquilino (`empresa_demo`, etc.), eliminando riscos de vazamento de dados (*data leak*).
  * Auto-cadastro público de empresas (`POST /tenants/registro`) com provisionamento automático de schema e seed inicial de papéis.
* **Pool Dinâmico de Conexões & Engine Caching**:
  * Gerenciamento otimizado de instâncias de `Engine` do SQLAlchemy com cache limitado (`TENANT_ENGINE_CACHE_MAX`), evitando exaustão de conexões no MySQL.
* **Autenticação Segura & Gestão de Sessões**:
  * Autenticação contextualizada com identificador de tenant, e-mail e senha com criptografia **Bcrypt**.
  * Tokens de acesso **JWT** de curta duração (`access_token`) combinados com tokens de renovação (`refresh_token`).
  * Revalidação ativa do usuário no banco a cada refresh, garantindo revogação instantânea de acessos bloqueados.
  * Política de **troca obrigatória de senha** no primeiro acesso para contas criadas por administradores (`deve_trocar_senha`).
* **Controle de Acessos Baseado em Papéis (RBAC Granular)**:
  * Catálogo centralizado e imutável de permissões (`Permissao`), versionado no código-fonte.
  * Configuração flexível de papéis por tenant (`roles` e `role_permissoes`), com perfil de `Administrador` superusuário (`is_admin=True`).
  * Endpoint de autodescoberta de permissões (`GET /permissoes`) agrupadas por domínio para o frontend.
* **Módulo de Vendas & Faturamento**:
  * Emissão completa de ordens de venda com validação de itens, cálculo de descontos, acréscimos e total líquido.
  * Geração automática de títulos a receber integrados ao módulo financeiro conforme a condição e forma de pagamento.
  * Cancelamento seguro de vendas com estorno automático de movimentações de estoque e títulos financeiros vinculados.
* **Catálogo de Produtos & Controle de Estoque**:
  * Gestão de itens com preços de custo, margem de lucro e preço de venda.
  * Histórico e auditoria de movimentações de estoque (entradas por compra, saídas por venda e ajustes manuais).
  * Vínculo dinâmico entre produtos e múltiplos fornecedores com prazos e cotações.
* **Gestão Unificada de Pessoas**:
  * Cadastro unificado de Clientes (PF/PJ com CPF/CNPJ), Fornecedores e Colaboradores.
  * Associação de funcionários a papéis RBAC e criação de usuários de acesso ao sistema.
* **Módulo Financeiro Consolidado**:
  * Gestão de Contas a Pagar e Contas a Receber com status (`ABERTO`, `PAGO`, `CANCELADO`).
  * Baixa e liquidação de títulos com suporte a cálculo de juros, multas e descontos.
  * Configuração flexível de Formas de Pagamento (Dinheiro, PIX, Boleto, Cartões) e Categorias Financeiras (Plano de Contas).
* **Agente de IA com Tool Calling Nativo & Base de Conhecimento**:
  * Suporte híbrido: **Google Gemini** (Nuvem) e **Ollama / IBM Granite 3.2** (Local).
  * Execução autônoma de ferramentas (*Skills*) pelo modelo para consulta a bancos de dados, relatórios e métricas de negócio.
  * Criptografia simétrica **Fernet** para chaves de API individuais por empresa (*Bring Your Own Key - BYOK*).
* **Paginação Eficiente com Header Padrão**:
  * Paginação de alta performance baseada em `skip` e `limit`, expondo o total de registros no cabeçalho HTTP `X-Total-Count`.
* **Suíte Completa de Testes**:
  * 14 arquivos de testes unitários e de integração utilizando `pytest` com SQLite in-memory, executáveis sem dependência do MySQL.

---

## 🛠️ Tecnologias Utilizadas

| Tecnologia | Versão | Finalidade |
| :--- | :--- | :--- |
| **Python** | `3.10+` / `3.11+` | Linguagem de desenvolvimento principal |
| **FastAPI** | `0.136+` | Framework web assíncrono de alta performance para APIs RESTful |
| **SQLAlchemy** | `2.0+` | ORM robusto com suporte a conexões dinâmicas e tipagem estática |
| **Uvicorn** | `0.49+` | Servidor ASGI veloz para execução da aplicação em produção e dev |
| **PyMySQL** | `1.2+` | Driver de conexão em Python puro para servidores MySQL |
| **Alembic** | `1.18+` | Ferramenta de versionamento e execução de migrações de banco de dados |
| **Pydantic v2 & Settings** | `2.13+` / `2.14+` | Validação de esquemas, parsing e gerenciamento de variáveis de ambiente |
| **PyJWT** | `2.13+` | Criação, assinatura e decodificação segura de tokens JWT |
| **Bcrypt** | `5.0+` | Hashing seguro de senhas com salting contra ataques de dicionário |
| **Cryptography (Fernet)** | `48.0+` | Criptografia simétrica autenticada para chaves de API de terceiros |
| **HTTPX** | `0.28+` | Cliente HTTP assíncrono para integração com provedores de IA |
| **Pytest** | `9.1+` | Framework de testes unitários e de integração |
| **Ruff** | `0.16+` | Linter e formatador de código Python ultrarrápido |
| **Ollama / Gemini** | N/A | Provedores de Inteligência Artificial com Tool Calling (Local e Nuvem) |

---

## 📦 Pré-requisitos

Antes de iniciar, certifique-se de ter instalado em sua máquina:
* **Python** (versão `3.10` ou superior — recomendado `3.11` ou `3.12`)
* **MySQL Server** (versão `8.0` ou superior, rodando na porta padrão `3306`)
* **Git**
* **Ollama** *(Opcional)*: Necessário apenas se for utilizar o modelo de IA local (`granite3.2` ou `granite3.2:8b`)
* **Frontend**: Projeto [nexus-frontent](https://github.com/joaovsfaria/nexus-frontent) para a interface gráfica

---

## 🚀 Passo a Passo de Instalação e Execução

Siga o roteiro abaixo no seu terminal (PowerShell, Command Prompt ou Bash):

### 1. Clonar o Repositório e Acessar o Diretório
```bash
git clone https://github.com/joaovsfaria/nexus-api.git
cd nexus-api
```

### 2. Criar e Ativar o Ambiente Virtual (`venv`)
* **Windows (PowerShell):**
  ```powershell
  python -m venv venv
  .\venv\Scripts\Activate.ps1
  ```
* **Linux / macOS:**
  ```bash
  python3 -m venv venv
  source venv/bin/activate
  ```

### 3. Instalar as Dependências do Projeto
* **Para desenvolvimento e testes (Recomendado):**
  ```bash
  pip install -r requirements-dev.txt
  ```
* **Apenas dependências essenciais de execução:**
  ```bash
  pip install -r requirements.txt
  ```

### 4. Configurar as Variáveis de Ambiente (`.env`)
Copie o arquivo de exemplo `.env.example` para gerar o `.env`:
* **Windows (PowerShell):**
  ```powershell
  copy .env.example .env
  ```
* **Linux / macOS:**
  ```bash
  cp .env.example .env
  ```

> ⚠️ **Atenção:** Abra o arquivo `.env` gerado e ajuste o usuário e a senha do seu MySQL local, além do segredo JWT:
> ```env
> CATALOG_DATABASE_URL=mysql+pymysql://root:sua_senha@localhost:3306/gestao_comercial_catalogo
> TENANT_DB_USER=root
> TENANT_DB_PASSWORD=sua_senha
> JWT_SECRET=sua-chave-secreta-longa-e-aleatoria
> ```

### 5. Criar os Bancos de Dados e Popular com Dados Fictícios (Seed)
Execute o script de seed automatizado. Ele cria o banco de catálogo, o banco da empresa demo, aplica as estruturas e insere um conjunto completo e realista de dados de demonstração (clientes, vendedores, produtos, movimentações de estoque, vendas e fluxo financeiro):
```bash
python -m app.database.seed_mock
```

### 6. Iniciar o Servidor da API (Uvicorn)
```bash
uvicorn app.main:app --reload
```

A API estará pronta e respondendo em:
👉 **`http://localhost:8000`**

Verifique o status da aplicação acessando `http://localhost:8000/health`.

---

## ⚙️ Configurações de Ambiente (.env)

| Variável | Obrigatória | Padrão | Descrição |
| :--- | :---: | :---: | :--- |
| `JWT_SECRET` | **Sim** | — | Chave secreta usada para assinar e validar tokens JWT |
| `JWT_ALGORITHM` | Não | `HS256` | Algoritmo de assinatura do JWT |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Não | `30` | Tempo de vida (minutos) do token de acesso |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Não | `7` | Tempo de vida (dias) do token de renovação |
| `CATALOG_DATABASE_URL` | **Sim** | — | URI do banco central de catálogo (ex: `mysql+pymysql://user:pass@localhost:3306/gestao_comercial_catalogo`) |
| `TENANT_DB_USER` | **Sim** | — | Usuário compartilhado para conexão com os bancos dos inquilinos |
| `TENANT_DB_PASSWORD` | **Sim** | — | Senha compartilhada para os bancos dos inquilinos |
| `TENANT_POOL_SIZE` | Não | `3` | Tamanho do pool de conexões por banco de tenant |
| `TENANT_MAX_OVERFLOW` | Não | `2` | Limite de conexões extras além do pool padrão por tenant |
| `TENANT_ENGINE_CACHE_MAX` | Não | `25` | Quantidade máxima de engines de tenants mantidas abertas simultaneamente na memória |
| `FERNET_KEY` | Não | `None` | Chave de 32 bytes URL-safe base64 para criptografar chaves de IA (BYOK) das empresas |
| `OLLAMA_BASE_URL` | Não | `http://localhost:11434` | Endpoint base do serviço Ollama local |
| `OLLAMA_MODEL` | Não | `granite3.2` | Modelo padrão do Ollama a ser acionado |
| `GEMINI_API_KEY` | Não | `None` | Chave global da Google AI Studio para fallback do agente Gemini |
| `GEMINI_MODEL` | Não | `gemini-3.5-flash` | Modelo padrão do Google Gemini a ser utilizado |

---

## 🔑 Dados de Acesso Padrão (Ambiente Demo)

Ao executar o script `seed_mock`, os seguintes usuários são gerados para o tenant de demonstração:

| Campo | Usuário Administrador | Usuário Vendedor |
| :--- | :--- | :--- |
| **Identificador (Tenant)** | `demo` | `demo` |
| **E-mail** | `admin@demo.com` | `vendedor1@demo.com` |
| **Senha** | `admin123` | `vend123` |
| **Perfil (Role)** | Administrador (`is_admin=True`) | Vendedor |
| **Permissões** | Acesso irrestrito a todos os endpoints | Vendas, Catálogo de Produtos, Clientes e IA |

Para autenticar via API (`POST /auth/login`), envie:
```json
{
  "identificador": "demo",
  "email": "admin@demo.com",
  "senha": "admin123"
}
```

---

## 🏛️ Arquitetura Multi-Tenant & Bancos de Dados

O sistema adota uma estratégia estrita de **isolamento por banco de dados físico**:

```text
                     ┌───────────────────────────────────────────────┐
                     │           FastAPI Request Pipeline            │
                     └───────────────────────┬───────────────────────┘
                                             │
                       Resolve Tenant via JWT / Identificador
                                             │
                 ┌───────────────────────────┴───────────────────────────┐
                 ▼                                                       ▼
  ┌─────────────────────────────┐                         ┌─────────────────────────────┐
  │      Banco de Catálogo      │                         │       Bancos de Tenant      │
  │ (gestao_comercial_catalogo) │                         │    (empresa_demo, etc.)     │
  ├─────────────────────────────┤                         ├─────────────────────────────┤
  │ • Tabela `tenants`          │                         │ • Usuários, Roles, Pessoas  │
  │ • Status e Conexões         │                         │ • Produtos, Estoque, Vendas │
  │ • Migrações independentes   │                         │ • Títulos e Movimentações   │
  └─────────────────────────────┘                         └─────────────────────────────┘
```

1. **Catálogo Central**: Armazena metadados dos inquilinos (`id`, `identificador`, `nome`, `db_name`, `db_host`, `ativo`, `is_platform_admin`).
2. **Resolução Dinâmica**: A dependência FastAPI `get_tenant_session` extrai o `tenant_id` do token JWT do usuário, busca as credenciais no catálogo e fornece uma sessão transacional isolada para a requisição.
3. **Engine Pool Caching**: Para evitar criar conexões novas a cada requisição, as engines do SQLAlchemy são cacheadas em memória (`TenantEnginePool`) com controle estrito de capacidade máxima para não esgotar as portas do MySQL.

---

## 🛡️ Segurança & Controle de Acesso (RBAC)

O sistema conta com um motor declarativo de permissões:

* **Papel Administrador (`is_admin=True`)**: Bypassa qualquer conferência de permissões e possui acesso integral a todos os recursos.
* **Dependência Declarativa nos Endpoints**:
  ```python
  @router.post("/produtos", response_model=ProdutoRead)
  def create_produto(
      body: ProdutoCreate,
      db: Session = Depends(get_tenant_session),
      _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_CRIAR)),
  ):
      ...
  ```
* **Grupos de Permissões Disponíveis**:
  * **Vendas**: `vendas:ler`, `vendas:criar`, `vendas:editar`, `vendas:cancelar`, `vendas:excluir`
  * **Produtos & Estoque**: `produtos:ler`, `produtos:criar`, `produtos:editar`, `produtos:excluir`, `estoque:movimentar`
  * **Pessoas**: `pessoas:ler`, `pessoas:criar`, `pessoas:editar`, `pessoas:excluir`
  * **Financeiro**: `financeiro:ler`, `financeiro:criar`, `financeiro:editar`, `financeiro:excluir`, `financeiro:configurar`
  * **Empresa**: `empresa:ler`, `empresa:editar`
  * **Inteligência Artificial**: `ia:usar`, `ia:configurar`
  * **Administração**: `papeis:gerenciar`, `usuarios:ler`, `usuarios:gerenciar`

---

## 🗺️ Catálogo de Endpoints da API

Abaixo estão os principais grupos de rotas disponíveis na aplicação:

| Módulo / Tag | Rota Base | Principais Operações |
| :--- | :--- | :--- |
| **Autenticação** | `/auth` | `POST /login`, `POST /refresh`, `GET /me`, `POST /alterar-senha` |
| **Tenants (Catálogo)** | `/tenants` | `POST /registro` (auto-cadastro público), `GET /` (Super-Tenant), `PUT /{id}/status` |
| **Empresa** | `/empresa` | `GET /` (dados da empresa logada), `PUT /` (atualização cadastral) |
| **Pessoas & Acessos**| `/pessoas` | `GET /` e `POST /pessoas`, `POST /pessoas/{id}/usuario`, `GET /permissoes`, `GET/POST /roles` |
| **Produtos & Estoque**| `/produtos` | `GET /` e `POST /produtos`, `POST /{id}/movimentacoes`, `GET /{id}/movimentacoes` |
| **Vendas** | `/vendas` | `GET /` e `POST /vendas`, `GET /{id}`, `PUT /{id}/cancelar` (com estorno completo) |
| **Financeiro** | `/` (Financeiro) | `GET/POST /titulos`, `PUT /titulos/{id}/baixar`, `GET/POST /formas-pagamento`, `/categorias-financeiras` |
| **Inteligência Artificial**| `/ai` | `POST /chat`, `GET /conversas`, `GET/PUT /configuracao`, `POST /testar-chave`, `POST /testar-ollama` |
| **Saúde** | `/health` | `GET /health` (status da API) |

---

## 🤖 Agente de Inteligência Artificial (Skills & Tool Calling)

O módulo de IA opera como um **agente autônomo** capaz de tomar decisões e executar ferramentas em tempo de execução:

### Provedores Suportados
1. **Google Gemini (Nuvem)**:
   * Alta velocidade, contexto estendido e excelente capacidade de orquestração de ferramentas.
   * Suporte a chaves próprias da empresa (*BYOK*) armazenadas com criptografia simétrica Fernet.
2. **Ollama Local (Privacidade Total)**:
   * Recomendado com o modelo `granite3.2` ou `granite3.2:8b` da IBM.
   * Execução 100% on-premises com suporte nativo a chamadas de função (*Tool Calling*).
   * Para baixar o modelo recomendado no Ollama:
     ```bash
     ollama pull granite3.2
     ```

### Habilidades (Skills) do Agente
O agente possui um catálogo de funções que pode invocar automaticamente conforme a pergunta do usuário:
* `consultar_produtos_estoque`: Consulta saldo, preços, produtos em ruptura e estoque baixo.
* `consultar_vendas`: Relatório de faturamento, volume de pedidos, ticket médio e clientes de destaque.
* `analise_clientes_rfv`: Análise de Recorrência, Frequência e Valor (RFV) de clientes.
* `analise_financeira_dre`: Demonstrativo simplificado de receitas, despesas, margem e inadimplência.
* `consultar_contas_financeiras`: Relação de títulos a pagar e a receber com vencimentos.
* `consultar_base_conhecimento`: Consulta às regras de negócio e manuais da empresa.

---

## 🧪 Como Testar a API

### Opção A: Swagger UI (Documentação Interativa)
Com o servidor rodando, abra o navegador em:
* **Swagger:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

> 💡 **Como autenticar no Swagger:**
> 1. Execute o endpoint `POST /auth/login`.
> 2. Copie o valor do `access_token`.
> 3. Clique no botão verde **Authorize** no topo do Swagger e cole o token no formato: `Bearer SEU_TOKEN_AQUI`.

### Opção B: Insomnia / Postman
O projeto acompanha uma coleção completa pronta para importação com todas as rotas e variáveis pré-configuradas:
1. Abra o **Insomnia**.
2. Clique em **Create ➔ Import From File**.
3. Selecione o arquivo **[`docs/insomnia_gestao_comercial.json`](file:///c:/Users/Pettrius%20Desktop/Documents/Projetos/nexus-api/docs/insomnia_gestao_comercial.json)**.
4. Execute primeiro o `POST /auth/login` para popular o token de autenticação.

---

## 🔬 Testes Automatizados & Qualidade de Código

### Executar Testes Unitários e de Integração (Pytest)
A suíte de testes utiliza um banco de dados **SQLite em memória**, permitindo rodar todos os testes de forma instantânea sem precisar de uma instância do MySQL ativa:

```bash
# Executar toda a suíte de testes
pytest

# Executar com saída detalhada
pytest -v

# Executar testes de um domínio específico (ex: autenticação ou IA)
pytest tests/test_auth.py -v
pytest tests/test_ia.py -v
```

### Análise Estática & Formatação de Código (Ruff)
O projeto adota o **Ruff** para garantir conformidade com as PEPs, organização automática de imports e boas práticas:

```bash
# Verificar erros de linting
ruff check .

# Corrigir automaticamente problemas identificados
ruff check --fix .

# Formatar o código de acordo com o padrão do projeto
ruff format .
```

---

## 🗃️ Migrações de Banco (Alembic)

O sistema possui dois ambientes independentes de migração:

| Configuração | Escopo | Diretório de Versões |
| :--- | :--- | :--- |
| `alembic.ini` (Padrão) | Bancos de Inquilinos (um por empresa) | `migrations/tenant/versions/` |
| `alembic-catalogo.ini` | Banco de Catálogo (`tenants`) | `migrations/catalogo/versions/` |

### Comandos Essenciais

* **Aplicar migrações pendentes em todas as empresas registradas:**
  ```bash
  alembic upgrade head
  ```

* **Trabalhar em uma empresa específica (ex: testar no ambiente `demo`):**
  ```bash
  alembic -x tenant=demo upgrade head
  alembic -x tenant=demo current
  ```

* **Criar uma nova revisão após alterar um model SQLAlchemy:**
  ```bash
  alembic -x tenant=demo revision --autogenerate -m "nome_da_alteracao"
  ```
  *(Sempre revise o arquivo gerado em `migrations/tenant/versions/` antes de aplicar).*

* **Aplicar migrações no Banco de Catálogo:**
  ```bash
  alembic -c alembic-catalogo.ini upgrade head
  ```

* **Aplicar em um banco avulso por URL de conexão direta:**
  ```bash
  alembic -x url=mysql+pymysql://root:senha@localhost:3306/nome_do_banco upgrade head
  ```

> 💡 **Nota:** Bancos provisionados automaticamente pelo auto-cadastro (`POST /tenants/registro`) ou criados pelo script `seed_mock` já nascem com o schema atualizado na última revisão.

---

## 📂 Estrutura do Projeto

```text
nexus-api/
├── app/
│   ├── catalog/                  # Gerenciamento de Tenants no Banco de Catálogo
│   │   ├── models.py             # Model Tenant (identificador, status, conexões)
│   │   ├── router.py             # Rotas de cadastro e consulta de tenants
│   │   ├── schemas.py            # Validações Pydantic de tenants
│   │   └── service.py            # Regras de provisionamento e busca de tenants
│   ├── core/                     # Núcleo de segurança, infraestrutura e dependências
│   │   ├── authz.py              # Verificação de permissões e controle de acesso
│   │   ├── deps.py               # Injeção de dependências (Current User, Tenant Session)
│   │   ├── paginacao.py          # Utilitário de paginação e cabeçalho X-Total-Count
│   │   ├── permissions.py        # Catálogo imutável de permissões e papéis padrão
│   │   ├── security.py           # Funções criptográficas (Bcrypt, JWT e Fernet)
│   │   └── validators.py         # Validadores utilitários (CPF, CNPJ, etc.)
│   ├── database/                 # Camada de banco de dados e provisionamento
│   │   ├── catalog.py            # Sessão e engine do Banco de Catálogo
│   │   ├── provisioning.py       # Criação dinâmica de schemas e tabelas
│   │   ├── registry.py           # Registro consolidado de models para SQLAlchemy
│   │   ├── seed_mock.py          # Script completo de seed com dados realistas
│   │   └── tenant.py             # Conexões dinâmicas e cache de engines por tenant
│   ├── modules/                  # Módulos de domínio de negócio da aplicação
│   │   ├── ai/                   # Agente de Inteligência Artificial Híbrido
│   │   │   ├── knowledge/        # Base de conhecimento e manuais em formato estruturado
│   │   │   ├── providers/        # Provedores de IA (Google Gemini e Ollama)
│   │   │   ├── skills/           # Ferramentas autônomas (Vendas, Estoque, DRE, Clientes)
│   │   │   ├── models.py         # Sessões de conversa e configurações de IA por tenant
│   │   │   ├── router.py         # Endpoints de chat, histórico e testes de conexão
│   │   │   └── service.py        # Orquestrador de chamadas e histórico conversacional
│   │   ├── auth/                 # Autenticação, emissão e renovação de tokens JWT
│   │   ├── empresa/              # Cadastro e configurações da empresa inquilina
│   │   ├── financeiros/          # Títulos a pagar/receber, conciliação e formas de pgto
│   │   ├── pessoas/              # Clientes, fornecedores, colaboradores e roles RBAC
│   │   ├── produtos/             # Produtos, categorias e movimentações de estoque
│   │   └── vendas/               # Ordens de venda, itens, parcelamento e estornos
│   ├── config.py                 # Configurações globais centralizadas via Pydantic Settings
│   └── main.py                   # Ponto de entrada FastAPI, Middlewares (CORS) e Handlers
├── docs/                         # Documentações e coleções auxiliares
│   ├── api_docs.md               # Documentação técnica detalhada das rotas
│   ├── manual_do_sistema.md      # Manual de regras funcionais de negócio
│   └── insomnia_gestao_comercial.json # Coleção do Insomnia pronta para testes
├── migrations/                   # Histórico de revisões Alembic
│   ├── catalogo/versions/        # Versões do banco de catálogo
│   └── tenant/versions/          # Versões dos bancos de empresas
├── tests/                        # Suíte de testes automatizados (Pytest + SQLite)
│   ├── conftest.py               # Fixtures e infraestrutura de banco in-memory
│   ├── test_auth.py              # Testes de autenticação e tokens
│   ├── test_cache_conexoes.py    # Testes do pool de conexões por tenant
│   ├── test_catalog.py           # Testes de inquilinos e auto-cadastro
│   ├── test_empresa.py           # Testes cadastrais da empresa
│   ├── test_endpoints_permissao.py # Testes de validação de rotas RBAC
│   ├── test_estoque.py           # Testes de regras de movimentação de estoque
│   ├── test_financeiro.py        # Testes de títulos, conciliação e baixas
│   ├── test_ia.py                # Testes do agente conversacional e provedores
│   ├── test_paginacao.py         # Testes de headers e paginação
│   ├── test_permissoes.py        # Testes de matriz e catálogo de permissões
│   ├── test_skills_analise*.py   # Testes de ferramentas e relatórios de IA
│   └── test_vendas.py            # Testes de vendas, itens e estorno
├── .env.example                  # Modelo de variáveis de ambiente
├── alembic.ini                   # Configuração de migração dos tenants
├── alembic-catalogo.ini          # Configuração de migração do catálogo
├── pytest.ini                    # Configuração de descoberta do Pytest
├── requirements.txt              # Dependências de execução da aplicação
├── requirements-dev.txt          # Dependências completas para testes e desenvolvimento
├── ruff.toml                     # Configuração do linter e formatador Ruff
└── README.md                     # Documentação oficial do backend
```

---

## 🔗 Integração com o Frontend

Para operar o ecossistema completo do **IntelliData**:

1. Inicie a API no terminal atual:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
2. Em outro terminal, acesse o diretório do frontend **[nexus-frontent](https://github.com/joaovsfaria/nexus-frontent)** e execute:
   ```bash
   npm run dev
   ```
3. Acesse **`http://localhost:3000`** e conecte-se com as credenciais do inquilino `demo`. As requisições serão roteadas transparentemente para a porta `8000`.
