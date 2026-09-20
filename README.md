# 🚀 IntelliData - API de Gestão Comercial Multi-Tenant

Backend RESTful para a plataforma de **Gestão Comercial IntelliData**, desenvolvido com **FastAPI**, **SQLAlchemy 2.0**, **MySQL** e integração com **Inteligência Artificial Local (Ollama)**.

---

## 📋 Sumário
- [Pré-requisitos](#-pré-requisitos)
- [Passo a Passo de Instalação](#-passo-a-passo-de-instalação-e-execução)
- [Dados de Acesso Padrão (Ambiente Demo)](#-dados-de-acesso-padrão-ambiente-demo)
- [Como Testar a API](#-como-testar-a-api)
- [Migrações de Banco (Alembic)](#-migrações-de-banco-alembic)
- [Inteligência Artificial (Ollama Local)](#-inteligência-artificial-ollama-local)
- [Estrutura do Projeto](#-estrutura-do-projeto)

---

## 🛠️ Pré-requisitos

Antes de iniciar, certifique-se de ter instalado em sua máquina:
* **Python** (versão 3.10 ou superior)
* **MySQL Server** (rodando na porta padrão `3306`)
* **Git**
* ** **Ollama** (para executar o modelo de IA local)

---

## 🚀 Passo a Passo de Instalação e Execução

Siga o guia abaixo no seu terminal (PowerShell, Command Prompt ou Bash):

### 1. Clonar o Repositório e Acessar a Pasta
```bash
git clone https://github.com/Pettrius/nexus.git
cd gestao-comercial-api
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
```bash
pip install -r requirements.txt
```

### 4. Configurar as Variáveis de Ambiente (`.env`)
Copie o arquivo `.env.example` para `.env`:
* **Windows (PowerShell):**
  ```powershell
  copy .env.example .env
  ```
* **Linux / macOS:**
  ```bash
  cp .env.example .env
  ```

> ⚠️ **Atenção:** Abra o arquivo `.env` gerado e ajuste o usuário e a senha do seu MySQL local, se necessário:
> ```env
> CATALOG_DATABASE_URL=mysql+pymysql://root:sua_senha@localhost:3306/gestao_comercial_catalogo
> TENANT_DB_USER=root
> TENANT_DB_PASSWORD=sua_senha
> ```

### 5. Criar os Bancos de Dados e Popular com Dados Fictícios (Seed)
Execute o script de seed automatizado. Ele recriará a estrutura do banco e gerará dados de demonstração (clientes, vendedores, produtos, vendas e finanças):
```bash
python -m app.database.seed_mock
```

### 6. Iniciar a API (Servidor Uvicorn)
```bash
uvicorn app.main:app --reload
```

A API estará rodando em: **`http://localhost:8000`**

---

## 🔑 Dados de Acesso Padrão (Ambiente Demo)

Para fazer login e gerar o token de acesso (`POST /auth/login`):

* **Identificador da Empresa (Tenant):** `demo`
* **Usuário Administrador:** `admin@demo.com` | **Senha:** `admin123`
* **Usuário Vendedor:** `vendedor1@demo.com` | **Senha:** `vend123`

---

## 🧪 Como Testar a API

### Opção A: Insomnia (Recomendado)
1. Abra o **Insomnia**.
2. Clique em **Create ➔ Import From File**.
3. Escolha o arquivo **`docs/insomnia_gestao_comercial.json`**.
4. Execute primeiro o `POST /auth/login`, copie a chave `access_token` e insira na aba **Auth ➔ Bearer Token** das demais requisições.

### Opção B: Swagger UI (Navegador)
Acesse a documentação interativa pelo navegador:
* **Swagger:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 🤖 Inteligência Artificial (Agente com Skills & Tool Calling)

A API possui um agente de IA especializado que combina **Google Gemini (Nuvem)** e **Ollama com IBM Granite 3.2 (Local)** com **Tool Calling nativo** e base de conhecimento estruturada:

1. **Ollama Local (Recomendado: `granite3.2` ou `granite3.2:8b`):**
   ```bash
   ollama pull granite3.2
   ```
2. **Google Gemini (BYOK ou Servidor):**
   Configure `GEMINI_API_KEY` no seu `.env` ou configure por empresa na rota `PUT /ai/configuracao`.

---

## 🗃️ Migrações de Banco (Alembic)

Cada empresa tem o seu próprio banco, e todos precisam receber a mesma mudança
de schema. O Alembic está configurado em duas frentes, cada uma com o seu
histórico de revisões:

| Config | Bancos | Revisões em |
| --- | --- | --- |
| `alembic.ini` (padrão) | um por empresa, lidos do catálogo | `migrations/tenant/versions/` |
| `alembic-catalogo.ini` | o catálogo (tabela `tenants`) | `migrations/catalogo/versions/` |

**Aplicar as migrações pendentes em todas as empresas:**
```bash
alembic upgrade head
```

**Trabalhar em uma empresa só** (útil para testar antes de rodar em todas):
```bash
alembic -x tenant=demo upgrade head
alembic -x tenant=demo current
```

**Criar uma revisão nova** depois de alterar um model. O autogenerate precisa
comparar com um banco que esteja na revisão atual — use uma empresa qualquer:
```bash
alembic -x tenant=demo revision --autogenerate -m "descrição da mudança"
```
Sempre leia o arquivo gerado antes de aplicar: o autogenerate acerta colunas e
índices, mas não sabe migrar dados.

**Catálogo:**
```bash
alembic -c alembic-catalogo.ini upgrade head
```

**Banco avulso** (fora do catálogo), por URL:
```bash
alembic -x url=mysql+pymysql://usuario:senha@localhost/nome_do_banco upgrade head
```

> Bancos criados pelo sistema (auto-cadastro e seed) já nascem marcados na
> revisão mais nova — não é preciso rodar `upgrade` neles.

---

## 📂 Estrutura do Projeto

```text
nexus-api/
├── docs/                # Documentações e Coleções de Teste
│   ├── api_docs.md      # Documentação técnica completa da API
│   ├── manual_do_sistema.md # Manual de regras funcionais e de negócio
│   └── insomnia_gestao_comercial.json # Coleção do Insomnia pronta para teste
├── migrations/          # Migrações Alembic (tenant/ e catalogo/)
├── app/
│   ├── catalog/         # Gerenciamento de Tenants no Banco de Catálogo
│   ├── core/            # Segurança (JWT, Bcrypt, Criptografia) e Dependências
│   ├── database/        # Conexões dinâmicas de banco e Provisionamento
│   ├── modules/         # Módulos de domínio de negócio
│   │   ├── ai/          # Módulo de Inteligência Artificial (Skills & Knowledge Base)
│   │   ├── auth/        # Autenticação e Emissão de Tokens
│   │   ├── empresa/     # Cadastro da Empresa / Tenant
│   │   ├── financeiros/ # Contas a Pagar/Receber e Formas de Pagamento
│   │   ├── pessoas/     # Clientes, Fornecedores e Colaboradores
│   │   ├── produtos/    # Produtos, Fornecedores e Movimentações de Estoque
│   │   └── vendas/      # Emissão e Gestão de Ordens de Venda
│   └── main.py          # Ponto de entrada da aplicação FastAPI
├── alembic.ini          # Migrações dos bancos de empresa
├── alembic-catalogo.ini # Migrações do banco de catálogo
├── requirements.txt     # Dependências Python do projeto
└── README.md            # Este arquivo de instruções
```
