# 🔄 Fluxos Operacionais Passo a Passo - NEXUS Gestão Comercial

Este documento serve como guia para a IA instruir o usuário sobre como realizar operações práticas no sistema NEXUS.

---

## 🛒 Fluxo 1: Realizar uma Venda Completa
1. **Identificar o Cliente e Vendedor:**
   - Selecione o cliente cadastrado (ou cadastre rapidamente em Pessoas marcando `is_cliente: true`).
   - Defina o vendedor responsável pela ordem.
2. **Adicionar Itens ao Pedido:**
   - Para cada produto desejado, selecione o item no Catálogo de Produtos.
   - O sistema preenche o preço unitário padrão de venda (`preco_venda`), permitindo aplicar desconto se autorizado.
3. **Definir Condições de Pagamento:**
   - Selecione uma ou mais formas de pagamento (ex: 50% no PIX à vista + 50% em 30 dias no Boleto).
   - O sistema calcula automaticamente as taxas financeiras e os dias de vencimento.
4. **Finalizar Venda (`status = concluida`):**
   - Ao concluir a venda:
     - O estoque de cada produto é baixado automaticamente.
     - Títulos de contas a receber são gerados no módulo Financeiro com os prazos acordados.

---

## 📦 Fluxo 2: Reposição de Estoque e Entrada de Mercadorias
1. **Verificar Níveis de Estoque:**
   - Consulte os produtos com saldo abaixo do estoque mínimo.
2. **Identificar Fornecedor e Custo:**
   - Consulte os fornecedores vinculados ao produto para ver o melhor custo e menor prazo de entrega.
3. **Registrar Entrada de Estoque:**
   - Acesse Movimentações de Estoque (`POST /produtos/movimentacoes`).
   - Crie uma movimentação com `tipo = entrada`, indicando o `produto_id`, a `quantidade` recebida e o `motivo` (ex: "Compra Fornecedor NF 1234").
   - O saldo atual é somado imediatamente no catálogo.
4. **Registrar Contas a Pagar (Opcional):**
   - No módulo Financeiro, lance o título de despesa correspondente à compra realizada para controle de fluxo de caixa.

---

## 🤝 Fluxo 3: Vincular Fornecedor a um Produto
1. Acesse o Catálogo de Produtos e selecione o produto desejado.
2. Acesse a seção de Fornecedores do Produto (`POST /produtos/fornecedores`).
3. Informe:
   - `fornecedor_id`: ID da pessoa/empresa cadastrada como fornecedora.
   - `preco_custo`: Valor cobrado por esse fornecedor.
   - `prazo_entrega_dias`: Prazo médio de entrega em dias corridos.
   - `observacoes`: Detalhes como lote mínimo de compra ou condições especiais.

---

## 💳 Fluxo 4: Baixa de Títulos Financeiros (Contas a Pagar e Receber)
1. Acesse a lista de Títulos Financeiros (`GET /financeiros/titulos`).
2. Filtre por status (`pendente` ou `atrasado`) e tipo (`receita` ou `despesa`).
3. Ao receber um pagamento de cliente ou quitar uma dívida de fornecedor:
   - Atualize o título para `status = pago` e preencha a `data_pagamento`.
   - Lance juros ou descontos se houver divergência no valor recebido/pago.

---

## 🔑 Fluxo 5: Esquecimento, Redefinição ou Troca de Senha de Usuário
1. **Aviso Importante:** A plataforma NEXUS **não possui** botão de autoatendimento ("Esqueceu a Senha?") nem envio automático de links ou códigos por e-mail/SMS na tela de login.
2. **Solicitação ao Administrador:** O usuário deve contatar diretamente um Administrador da sua empresa (tenant).
3. **Acesso do Administrador:**
   - O Administrador faz login no sistema e navega até o menu de **Usuários** (`/usuarios`).
   - Localiza o usuário que precisa da nova senha e abre o formulário de edição (`PUT /usuarios/{id}`).
4. **Definição da Nova Senha:**
   - O Administrador digita a nova senha desejada no campo correspondente e salva as alterações.
5. **Novo Acesso:**
   - O usuário acessa a tela de login, informa o `identificador` da empresa, seu `email` e a nova `senha` configurada pelo Administrador.
