# 📘 Módulos do Sistema NEXUS Gestão Comercial

Este documento descreve a finalidade e capacidade de cada módulo do sistema ERP NEXUS.

---

## 🏢 1. Módulo: Empresa (`/empresa`)
* **Finalidade:** Armazena os dados cadastrais e fiscais da empresa ativa (tenant).
* **Campos principais:** Razão Social, Nome Fantasia, CNPJ/CPF, Inscrição Estadual, Telefone, E-mail, Logradouro, Número, Bairro, Cidade, UF, CEP e URL da Logomarca (`logo_url`).
* **Uso:** Utilizado em cabeçalhos de pedidos de venda, relatórios gerenciais e identificação da empresa.

---

## 👥 2. Módulo: Pessoas, Cargos & Usuários (`/pessoas`, `/roles`, `/usuarios`)
* **Finalidade:** Gestão unificada de todos os agentes que interagem com o sistema.
* **Cargos / Roles (`/roles`):** Define os papéis organizacionais (ex: Administrador, Gerente, Vendedor, Operador de Caixa, Estoquista).
* **Pessoas (`/pessoas`):** Cadastro único de pessoas físicas ou jurídicas com nome, CPF/CNPJ, e-mail e telefone. Possui flags booleanas combináveis:
  * `is_cliente`: Habilita a pessoa como compradora em vendas e ordens de serviço.
  * `is_fornecedor`: Habilita a pessoa como emissora de produtos e contas a pagar.
  * `is_funcionario`: Habilita a pessoa como colaboradora interna vinculada a um cargo (`role_id`).
* **Usuários (`/usuarios`):** Credenciais de acesso (e-mail + senha criptografada com Bcrypt) vinculadas a uma pessoa com status ativo/inativo.
  * **Gestão e Redefinição de Senhas:** O NEXUS **não** possui mecanismo de autoatendimento ("Esqueceu sua senha?") por e-mail/SMS na tela de login. Em caso de esquecimento ou necessidade de troca, um usuário com perfil **Administrador** deve acessar o módulo de Usuários e atualizar a senha diretamente no cadastro (`PUT /usuarios/{id}`).

---

## 📦 3. Módulo: Produtos, Fornecedores & Estoque (`/produtos`)
* **Finalidade:** Cadastro completo do catálogo de itens, precificação e controle de saldo físico.
* **Catálogo de Produtos:**
  * Nome, Descrição, Código de Barras (EAN), SKU, Unidade de Medida (`un`, `kg`, `cx`, `lt`), Fornecedor Principal e Status (`ativo`).
  * **Precificação:** Preço de Custo (`preco_custo`) e Preço de Venda (`preco_venda`).
  * **Níveis de Segurança:** Saldo Atual (`saldo_atual`) e Estoque Mínimo (`estoque_minimo`).
* **Vínculo Produto-Fornecedor (`/produtos/fornecedores`):** Permite associar múltiplos fornecedores a um produto com custo acordado e prazo de entrega (em dias).
* **Movimentações Manuais de Estoque (`/produtos/movimentacoes`):** Entradas (compras/devoluções) e Saídas (avarias/perdas/consumo interno).

---

## 🛒 4. Módulo: Vendas & Pedidos (`/vendas`)
* **Finalidade:** Emissão e controle do ciclo de vida comercial das ordens de venda.
* **Status do Pedido:**
  * `prospecto`: Orçamento ou proposta em negociação (não altera estoque e não gera financeiro).
  * `concluida`: Venda finalizada com sucesso. Dá baixa automática no estoque dos itens e gera títulos a receber no financeiro.
  * `cancelada`: Venda cancelada. Estorna movimentações se necessário.
* **Composição da Venda:**
  * Vendedor responsável e Cliente associado.
  * Itens da venda (produto, quantidade, preço unitário negociado, subtotal).
  * Pagamentos associados (formas de pagamento, parcelas, valores e prazos).
* **Cálculos Automáticos:** Valor total bruto, descontos concedidos, taxas das formas de pagamento e valor líquido final.

---

## 💰 5. Módulo: Financeiro (`/financeiros`)
* **Finalidade:** Gestão completa do fluxo de caixa, contas a pagar e contas a receber.
* **Formas de Pagamento (`/formas-pagamento`):**
  * Dinheiro, PIX, Cartão de Crédito, Cartão de Débito, Boleto Bancário, etc.
  * Configuração de taxas percentuais (`taxa_percentual`), taxas fixas (`taxa_fixa`) e dias de compensação (`dias_recebimento`).
* **Categorias Financeiras (`/categorias-financeiras`):** Classificação do plano de contas para receitas (ex: Vendas de Produtos, Serviços) e despesas (ex: Fornecedores, Aluguel, Salários, Energia).
* **Títulos Financeiros (`/titulos`):**
  * Tipo: `receita` (contas a receber) ou `despesa` (contas a pagar).
  * Status: `pendente`, `pago`, `atrasado` ou `cancelado`.
  * Vencimento, data de liquidação, juros, multa e valor original.

---

## 🤖 6. Módulo: Inteligência Artificial (`/ai`)
* **Finalidade:** Copiloto comercial e consultor analítico com integração em tempo real aos dados da empresa.
* **Arquitetura:** Suporte a múltiplos provedores (Google Gemini na nuvem e IBM Granite 3.2 local via Ollama).
* **Capacidades:** Tool calling para consultas SQL em tempo real, geração de relatórios estratégicos e consulta ao manual do sistema.
