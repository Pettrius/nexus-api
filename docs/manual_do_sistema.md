# 📘 Manual de Funcionalidades e Regras de Negócio - Nexus Gestão Comercial

Este documento consolida tudo o que é possível realizar na plataforma **NEXUS Gestão Comercial**, servindo como guia operacional para usuários e como **base de conhecimento (System Knowledge)** para o Agente de Inteligência Artificial.

---

## 🏛️ 1. Visão Geral da Plataforma

* **Propósito:** Sistema integrado de ERP / Gestão Comercial para micro, pequenas e médias empresas.
* **Arquitetura Multi-Tenant:** Cada empresa (tenant) possui seu próprio banco de dados MySQL 100% isolado, garantindo privacidade e segurança.
* **Inteligência Artificial Nativa (Local):** Agente de IA integrado executado localmente via Ollama (modelo padrão `gemma4:e4b`), com capacidade de ler dados em tempo real e fornecer diagnósticos sem expor dados para a nuvem.

---

## 📦 2. Módulos do Sistema e Funcionalidades

### 🏢 2.1. Módulo: Empresa (`/empresa`)
Responsável pelas configurações e dados cadastrais da empresa ativa.
* **O que é possível fazer:**
  * Consultar e atualizar dados da empresa: Razão Social/Nome Fantasia, Telefone, E-mail de contato, Logradouro, Cidade, Estado (UF), CEP e Logomarca (`logo_url`).
  * Utilizado para cabeçalhos de relatórios, pedidos de venda e identificação do tenant.

---

### 👥 2.2. Módulo: Pessoas, Cargos & Acessos (`/pessoas`, `/roles`, `/usuarios`)
Gerenciamento unificado de todos os agentes que interagem com o sistema.
* **Cargos / Papéis (`/roles`):**
  * Criação, listagem, edição e exclusão de papéis organizacionais (ex: *Administrador*, *Gerente*, *Vendedor*, *Operador de Estoque*).
* **Cadastro Unificado de Pessoas (`/pessoas`):**
  * Cadastro de qualquer pessoa física ou jurídica com nome, CPF/CNPJ, e-mail de contato e telefone.
  * **Classificação por Flags:** Uma pessoa pode ser simultaneamente:
    * `is_cliente`: Habilita a pessoa para ser vinculada como compradora em vendas e contas a receber.
    * `is_fornecedor`: Habilita a pessoa como fornecedora de produtos e emissora de contas a pagar.
    * `is_funcionario`: Habilita a pessoa com vínculo a um `role_id` (cargo).
* **Usuários do Sistema (`/usuarios`):**
  * Credenciais de login (e-mail + senha criptografada com Bcrypt) vinculadas a uma pessoa existente.
  * Controle de status (`ativo: true/false`) e auditoria de data do `ultimo_login`.
  * **Gestão e Redefinição de Senhas:** O sistema **não** possui mecanismo de autoatendimento ("Esqueceu sua senha?") por e-mail/SMS. Redefinições ou trocas de senha em caso de esquecimento devem ser realizadas diretamente por um **Administrador** no formulário de edição do usuário (`PUT /usuarios/{id}`).

---

### 📦 2.3. Módulo: Produtos, Fornecedores & Estoque (`/produtos`)
Controle completo de catálogo, precificação e saldo físico.
* **Catálogo de Produtos (`/produtos`):**
  * Cadastro com Nome, Descrição, Código de Barras (EAN), SKU, Unidade de Medida (`un`, `kg`, `cx`, etc.), Fornecedor Principal e Status (`ativo`).
  * **Precificação:** Preço de Custo (`preco_custo`) e Preço de Venda (`preco_venda`).
  * **Controle de Níveis:** Saldo Atual (`saldo_atual`) e Estoque Mínimo de Segurança (`estoque_minimo`).
* **Vínculo Produto-Fornecedor (`/produtos/fornecedores`):**
  * Associação de múltiplos fornecedores para um mesmo produto.
  * Registro de preço de custo específico de cada fornecedor, prazo de entrega estimado (em dias) e observações comerciais.
* **Movimentações de Estoque (`/produtos/movimentacoes`):**
  * Registro manual de movimentações do tipo **`entrada`** (reposição de estoque, devolução) ou **`saida`** (perda, avaria, uso interno).
  * Atualização automática e atômica do `saldo_atual` do produto no banco de dados.
* **Baixa Automática:**
  * Toda venda com status `concluida` dá baixa automática e imediata no estoque dos itens vendidos.

---

### 🛒 2.4. Módulo: Vendas & Pedidos Comerciais (`/vendas`)
Emissão e ciclo de vida de pedidos e ordens de venda.
* **Criação Completa de Venda (`POST /vendas`):**
  * **Dados do Pedido:** Cliente (`cliente_id`), Vendedor (`vendedor_id`), Observações e Data.
  * **Itens da Venda:** Lista de produtos com quantidade e preço unitário praticado (calculando subtotal).
  * **Pagamentos:** Divisão do valor em uma ou mais formas de pagamento (ex: parte no Pix, parte no Cartão).
* **Ciclo de Vida (Status da Venda):**
  * `prospecto`: Orçamento ou negociação em andamento (não baixa estoque nem gera financeiro definitivo).
  * `concluida`: Venda aprovada e finalizada. Realiza baixa no estoque dos produtos e gera contas a receber no módulo financeiro.
  * `cancelada`: Venda cancelada (itens estornados ou invalidados).
* **Cálculo Automático de Margem & Taxas:**
  * O sistema calcula:
    * `valor_sem_desconto`: Soma pura dos subtotais dos itens.
    * `percentual_desconto`: Desconto aplicado na venda.
    * `valor_com_desconto`: Valor cobrado do cliente.
    * `valor_taxa_pagamento`: Dedução das taxas das operadoras (cartão, boleto).
    * `valor_liquido`: Faturamento real que entra no caixa da empresa.

---

### 💰 2.5. Módulo: Financeiro & Fluxo de Caixa (`/formas-pagamento`, `/categorias-financeiras`, `/titulos`)
Gestão de receitas, despesas, taxas e liquidez.
* **Formas de Pagamento (`/formas-pagamento`):**
  * Cadastro de modalidades (Dinheiro, Pix, Cartão de Crédito, Boleto, etc.).
  * Definição de **Taxa Percentual**, **Taxa Fixa** e **Dias para Recebimento** (ex: D+30 para cartão, D+0 para Pix).
* **Categorias Financeiras (`/categorias-financeiras`):**
  * Separação estruturada do plano de contas em `receita` (Venda de Produtos, Serviços, etc.) e `despesa` (Aluguel, Fornecedores, Salários, Impostos, Água/Luz).
* **Títulos Financeiros / Contas a Pagar e Receber (`/titulos`):**
  * Tipo de operação: `receita` ou `despesa`.
  * Dados: Descrição, Categoria, Valor, Data de Vencimento, Data de Pagamento, Pessoa associada (Cliente ou Fornecedor) e Venda de origem.
  * **Status do Título:** `pendente`, `pago`, `atrasado` ou `cancelado`.

---

### 🤖 2.6. Módulo: Inteligência Artificial Local (`/ai`)
O copiloto estratégico e operacional do sistema.
* **Assistente Virtual e Chat Conectado ao Banco (`POST /ai/chat`):**
  * Responde a dúvidas operacionais e **consulta dados reais do banco do tenant em tempo real** (clientes, produtos, saldos, preços, vendas e títulos a pagar/receber).
  * Suporta histórico encadeado de mensagens (`historico: list[ChatMessage]`).
* **Parecer Executivo e Insights de Vendas (`POST /ai/insights-vendas`):**
  * Consolida vendas concluídas, faturamento bruto/líquido, total de descontos e pendências financeiras.
  * Emite um diagnóstico executivo e sugere **3 ações prioritárias** para o gestor aumentar a lucratividade.
* **Sugestões Preditivas de Reposição de Estoque (`POST /ai/sugestoes-estoque`):**
  * Varre o catálogo, identifica itens com estoque crítico (`saldo <= minimo`) e em alerta.
  * Gera um plano de compras e prioridades logísticas.

---

## 🎯 3. Fluxos Operacionais Típicos (Como o Agente Pode Orientar o Usuário)

### Fluxo A: Realizar uma Nova Venda
1. **Verificar Estoque:** Consultar se os produtos desejados possuem saldo disponível (`GET /produtos/{id}` ou perguntar no chat).
2. **Identificar ou Cadastrar o Cliente:** Localizar o cliente em `/pessoas` ou cadastrá-lo com `is_cliente: true`.
3. **Emitir a Ordem:** Enviar o payload para `POST /vendas` com os produtos, quantidades e a forma de pagamento combinada.
4. **Finalização:** Ao marcar a venda como `concluida`, o estoque é decrementado e o título de recebimento é gerado automaticamente.

### Fluxo B: Recebimento de Mercadorias e Entrada de Estoque
1. **Registrar a Entrada:** Acessar `POST /produtos/movimentacoes` informando `produto_id`, `tipo_movimentacao: "entrada"`, quantidade e preço unitário de custo.
2. **Registrar a Conta a Pagar:** Criar um título em `POST /titulos` do tipo `despesa`, vinculado ao fornecedor com a data de vencimento da fatura.

### Fluxo C: Gestão de Cobranças e Inadimplência
1. Consultar títulos em `GET /titulos` com filtro `status=atrasado` ou perguntar à IA: *"Quais clientes possuem contas em atraso?"*.
2. Ao receber o valor, atualizar o título em `PUT /titulos/{id}` preenchendo a `data_pagamento` e alterando o status para `pago`.

### Fluxo D: Esquecimento e Redefinição de Senhas de Usuários
1. O usuário que perdeu o acesso deve contatar o **Administrador** da sua empresa (tenant). Não há botão ou envio automático de e-mail na tela de login.
2. O Administrador acessa o menu de **Usuários** (`/usuarios`) no sistema.
3. Localiza o usuário, abre a tela de edição (`PUT /usuarios/{id}`) e digita a nova senha.
4. Após salvar, o colaborador acessa normalmente utilizando o `identificador` da empresa, seu `email` e a nova `senha`.

---

## 🧠 4. Diretrizes para o Agente de IA
Quando interagir com o usuário:
1. **Comportamento:** Seja um consultor de gestão comercial prestativo, claro e objetivo.
2. **Dados em Tempo Real:** Sempre priorize os dados reais fornecidos pelo sistema. Se o usuário perguntar por um cliente, produto ou venda, utilize as informações do banco injetadas no contexto.
3. **Orientação Prática:** Sempre que o usuário tiver dúvidas sobre como operar o sistema, forneça instruções passo a passo baseadas neste manual.
