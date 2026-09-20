# Passo a Passo das Operações do IntelliData ERP

Guia prático para orientar o usuário nas operações do dia a dia. Os nomes de botões e campos são exatamente os que aparecem na tela. Se o usuário não encontrar um botão, provavelmente o papel dele não tem a permissão correspondente.

---

## Fluxo 1: Registrar uma venda
1. No menu, abra **Vendas (PDV)** e clique em **Iniciar Venda**.
2. Em **Cliente**, pesquise um cliente cadastrado ou deixe em branco para vender ao *Consumidor Final*.
3. Em **Selecione o Produto**, busque por nome, SKU ou preço. Informe a quantidade e confira o preço unitário.
   * Não é possível vender acima do saldo em estoque: a tela bloqueia ao adicionar, e o sistema recusa ao concluir.
4. Se houver desconto, informe-o no **Resumo Financeiro da Venda**, no rodapé da tela: escolha **%** ou **R$** e digite o valor. O total é recalculado na hora.
   * O campo fica disponível somente depois que há itens no pedido.
5. Em **Selecione a Forma**, escolha a forma de pagamento e informe o **Valor a Lançar**. É possível combinar várias formas (ex.: parte em PIX, parte no cartão).
   * Para concluir, a soma dos pagamentos precisa ser igual ao total da venda (itens menos o desconto). O resumo mostra quanto ainda **falta lançar**.
   * Ao escolher dinheiro, a calculadora de troco mostra a diferença do valor entregue pelo cliente — o troco não entra como pagamento.
6. Se quiser, preencha **Observações da venda**.
7. Finalize com um dos botões:
   * **Concluir & Emitir Venda:** a venda é concluída, o estoque é baixado e os lançamentos financeiros são criados.
   * **Salvar em Aberto (Orçamento):** a venda fica *Em Aberto*, sem mexer em estoque nem no financeiro.

## Fluxo 2: Transformar um orçamento em venda
1. Em **Vendas (PDV)**, localize a venda com status *Em Aberto*.
2. Clique em **Editar** (disponível somente para vendas em aberto).
3. Ajuste itens, desconto e pagamentos, se necessário.
4. Clique em **Concluir & Finalizar Venda** ou, para manter como orçamento, em **Salvar Alterações (Em Aberto)**.

## Fluxo 3: Cancelar uma venda
1. Em **Vendas (PDV)**, clique no botão **Cancelar Venda** da venda desejada.
2. Se a venda estava concluída, o sistema devolve os produtos ao estoque e cancela os lançamentos financeiros gerados por ela, **inclusive os já recebidos**.
3. Exige a permissão *Cancelar venda*.

---

## Fluxo 4: Cadastrar um produto
1. Abra **Produtos & Estoque** e clique em **Novo Produto**.
2. Preencha **Nome do Produto**, **SKU / Código Interno**, **Unidade de Medida**, **Preço de Custo**, **Preço de Venda** e **Estoque Mínimo** (obrigatórios). Código de barras e descrição são opcionais.
3. Salve. O produto começa com saldo zero; use o Fluxo 5 para dar entrada no estoque.

## Fluxo 5: Dar entrada ou saída manual no estoque
1. Em **Produtos & Estoque**, clique no botão **Movimentar Estoque** do produto.
2. Escolha **entrada** (ex.: compra, reposição) ou **saída** (ex.: avaria, perda, uso interno).
3. Informe a **Quantidade** e um **Motivo / Observação**.
4. Clique em **Registrar Movimentação**. O saldo é atualizado na hora.
5. Para conferir tudo o que entrou e saiu, use **Histórico de Movimentações**. As vendas também aparecem ali, com o motivo "Venda #número".

---

## Fluxo 6: Lançar uma conta a pagar ou a receber
1. Abra **Financeiro** e clique em **Novo Lançamento**.
2. Escolha se é **a receber (receita)** ou **a pagar (despesa)**.
3. Preencha **Descrição do Título**, **Valor**, **Data de Vencimento** e **Categoria / Centro de Custo** (obrigatórios).
4. Opcionalmente, informe o contato (cliente ou fornecedor), a forma de pagamento e observações.
5. Em **Status Inicial do Lançamento**, escolha *pendente* (ainda não pago) ou *pago* (já liquidado).

## Fluxo 7: Registrar um pagamento ou recebimento (dar baixa)
1. Em **Financeiro**, localize o lançamento pendente. O filtro **Vencidos** mostra os que já passaram do vencimento.
2. Clique em **Quitar Parcela** e confirme. O lançamento passa para *pago*.

## Fluxo 8: Configurar formas de pagamento e categorias
1. Em **Financeiro**, clique em **Configurações**.
2. **Formas de pagamento:** informe o nome, a **Taxa Operacional (%)**, a **Taxa Fixa por Transação (R$)** e o **Prazo de Compensação (Dias)** — use 0 para dinheiro e PIX, e o prazo real da operadora para cartões e boletos.
   * **Número de Parcelas** e **Intervalo entre Parcelas (Dias)** definem o parcelamento do repasse. Para um cartão em 4 vezes, cadastre 4 parcelas com intervalo de 30 dias: cada venda gera 4 lançamentos, um por parcela, em vez de um único valor na primeira data.
   * Formas à vista ficam com 1 parcela, e o intervalo não se aplica.
3. **Categorias:** informe o nome e se é de receita ou de despesa (ex.: "Vendas Balcão", "Aluguel", "Fornecedores").

---

## Fluxo 9: Cadastrar um cliente, fornecedor ou colaborador
1. Abra **Pessoas** e clique em **Cadastrar Pessoa**.
2. Preencha nome, CPF/CNPJ, contato e endereço. Ao sair do campo CEP, o endereço é preenchido automaticamente.
3. Em **Classificação Comercial**, marque *Cliente*, *Fornecedor* e/ou *Colaborador*.
4. Para colaboradores, o administrador escolhe o **Papel de acesso**. Para dar login ao colaborador, siga o tópico de acessos e permissões.

## Fluxo 10: Atualizar os dados da empresa
1. Abra **Empresa** e clique em **Editar dados**.
2. Ajuste nome fantasia, razão social, CNPJ, contato e endereço, e clique em **Salvar alterações**.
3. Exige a permissão *Editar empresa*.

---

## Fluxo 11: Usar o assistente de IA
1. Abra **Assistente IA** e faça a pergunta em linguagem natural, por exemplo: "quais produtos estão com estoque crítico?" ou "quanto vendemos nos últimos 30 dias?".
2. O assistente consulta os dados reais da empresa, dentro das permissões do seu papel, e responde citando valores e nomes.
3. As conversas ficam salvas no histórico e podem ser renomeadas ou excluídas.
