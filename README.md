# 🚀 Nexus - API de Gestão Comercial Multi-Tenant

Backend RESTful para a plataforma de **Gestão Comercial Nexus**, desenvolvido com **FastAPI**, **SQLAlchemy 2.0**, **MySQL** e integração com **Inteligência Artificial Local (Ollama)**.

---

## 📋 Sumário
- [Pré-requisitos](#-pré-requisitos)
- [Passo a Passo de Instalação](#-passo-a-passo-de-instalação-e-execução)
- [Dados de Acesso Padrão (Ambiente Demo)](#-dados-de-acesso-padrão-ambiente-demo)
- [Como Testar a API](#-como-testar-a-api)
- [Inteligência Artificial (Ollama Local)](#-inteligência-artificial-ollama-local)
- [Estrutura do Projeto](#-estrutura-do-projeto)

---

## 🛠️ Pré-requisitos

Antes de iniciar, certifique-se de ter instalado em sua máquina:
* **Python** (versão 3.10 ou superior)
* **MySQL Server** (rodando na porta padrão `3306`)
* **Git**
* *(Opcional)* **Ollama** (para executar o modelo de IA local)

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
3. Escolha o arquivo **`insomnia_gestao_comercial.json`** presente na raiz do projeto.
4. Execute primeiro o `POST /auth/login`, copie a chave `access_token` e insira na aba **Auth ➔ Bearer Token** das demais requisições.

### Opção B: Swagger UI (Navegador)
Acesse a documentação interativa pelo navegador:
* **Swagger:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 🤖 Inteligência Artificial (Ollama Local)

A API possui um módulo de IA para gerar relatórios preditivos de estoque, análises financeiras e responder dúvidas de negócios.

1. Baixe e instale o Ollama em [ollama.com](https://ollama.com).
2. Abra o terminal e baixe o modelo recomendado (`gemma4:e4b`):
   ```bash
   ollama pull gemma4:e4b
   ```
3. Garanta que o Ollama esteja rodando em segundo plano. As rotas `/ai/chat`, `/ai/insights-vendas` e `/ai/sugestoes-estoque` responderão automaticamente!

---

## 📂 Estrutura do Projeto

```text
gestao-comercial-api/
├── app/
│   ├── catalog/         # Gerenciamento de Tenants no Banco de Catálogo
│   ├── core/            # Segurança (JWT, Bcrypt) e Dependências (Deps)
│   ├── database/        # Conexões dinâmicas de banco e Provisionamento
│   ├── modules/         # Módulos de domínio de negócio
│   │   ├── ai/          # Módulo de Inteligência Artificial (Ollama)
│   │   ├── auth/        # Autenticação e Emissão de Tokens
│   │   ├── empresa/     # Cadastro da Empresa / Tenant
│   │   ├── financeiros/ # Contas a Pagar/Receber e Formas de Pagamento
│   │   ├── pessoas/     # Clientes, Fornecedores e Colaboradores
│   │   ├── produtos/    # Produtos, Categorias e Movimentações de Estoque
│   │   └── vendas/      # Emissão e Gestão de Ordens de Venda
│   └── main.py          # Ponto de entrada da aplicação FastAPI
├── api_docs.md          # Documentação técnica completa da API para o Frontend
├── insomnia_gestao_comercial.json # Coleção do Insomnia pronta para teste
├── requirements.txt     # Dependências Python do projeto
└── README.md            # Este arquivo de instruções
```
