# Regras de Negócio e Cálculos do IntelliData ERP

Regras e fórmulas que o sistema aplica automaticamente. Use este documento para explicar ao usuário de onde vem cada valor.

---

## 1. Cálculo de uma venda

### 1.1. Subtotal
Para cada item: **Subtotal do item = Quantidade × Preço unitário**.
**Subtotal da venda** = soma dos subtotais dos itens.

### 1.2. Desconto
O desconto é informado no fechamento da venda, no resumo financeiro, e pode ser de dois tipos:
* **Em percentual (%):** Desconto = Subtotal × Percentual ÷ 100, arredondado ao centavo.
* **Em reais (R$):** o valor digitado é aplicado exatamente como informado.

**Total da venda = Subtotal − Desconto.** É esse total que o cliente paga, e a soma
dos pagamentos precisa ser igual a ele para concluir a venda.

O desconto não pode ser maior que o total dos itens. Quando informado em reais, o
sistema também guarda o percentual equivalente, que é o exibido nas listagens.

### 1.3. Taxas das formas de pagamento
Cada forma de pagamento pode ter uma taxa percentual e uma taxa fixa, cobradas pela operadora:
**Taxa de um pagamento = (Valor pago × Taxa% ÷ 100) + Taxa fixa**.
Exemplo: R$ 100,00 no cartão de crédito com taxa de 3% e sem taxa fixa gera R$ 3,00 de taxa.

### 1.4. Valor líquido
**Valor líquido da venda = Total da venda − soma das taxas dos pagamentos**.
É o que efetivamente fica para a empresa. Nos detalhes da venda aparecem *Subtotal Bruto*, *Taxas Financeiras / Operadora* e *Valor Líquido da Venda*.

---

## 2. Status da venda e seus efeitos

| Status | Estoque | Financeiro |
|---|---|---|
| **Em Aberto** (orçamento) | Não altera | Não gera lançamentos |
| **Concluída** | Baixa a quantidade vendida de cada produto | Gera um lançamento de receita por forma de pagamento |
| **Cancelada** | Devolve ao estoque o que tinha sido baixado | Cancela todos os lançamentos gerados pela venda |

### 2.1. Ao concluir uma venda
* O saldo de cada produto diminui na quantidade vendida, e o histórico de movimentações registra uma saída com o motivo "Venda #número".
* Cada pagamento vira um ou mais lançamentos de **receita** no Financeiro, conforme o parcelamento da forma de pagamento:
  * **Valor total:** o valor pago menos a taxa da forma de pagamento.
  * **Quantidade de lançamentos:** o número de parcelas da forma (1 quando não é parcelada).
  * **Vencimento da 1ª parcela:** data da venda + prazo de compensação.
  * **Demais parcelas:** somam o intervalo configurado (normalmente 30 dias) a cada uma.
  * **Status:** *pago* apenas quando o prazo é 0 dias (ex.: dinheiro, PIX). Parcelas com prazo ficam *pendentes*.
  * A descrição indica a parcela: "Recebimento Venda #12 (2/4)".
* **O sistema não permite concluir uma venda com estoque insuficiente.** A verificação é feita ao concluir, somando as quantidades do mesmo produto, e a venda inteira é recusada indicando os produtos em falta e o saldo disponível. Orçamentos em aberto não são afetados, porque não baixam estoque.

**Exemplo:** R$ 400,00 numa forma "Cartão 4x" com D+30 e intervalo de 30 dias gera
4 lançamentos de R$ 100,00, vencendo em 30, 60, 90 e 120 dias.

### 2.1.1. Divisão das parcelas
O valor é dividido em centavos exatos e a sobra do arredondamento vai na **primeira**
parcela: R$ 100,00 em 3x = R$ 33,34 + R$ 33,33 + R$ 33,33. A soma das parcelas sempre
fecha com o valor recebido.

### 2.2. Ao cancelar uma venda concluída
* Os produtos voltam ao estoque (o histórico registra uma entrada com o motivo "Estorno por cancelamento da Venda #número").
* **Todos** os lançamentos financeiros da venda passam a *cancelado*, inclusive os que já estavam pagos. Se o dinheiro já tinha sido recebido e precisa ser devolvido ao cliente, lance a devolução como uma despesa no Financeiro.

### 2.3. Numeração
Cada venda recebe um número sequencial (ex.: #15), usado nas buscas e nos motivos de movimentação.

---

## 3. Estoque
* **Estoque crítico:** um produto é crítico quando **Saldo atual ≤ Estoque mínimo**. Ele fica destacado na tela de produtos e é priorizado pelo assistente nas análises de reposição.
* **Entradas** somam ao saldo; **saídas** subtraem. As vendas geram movimentações automaticamente, e ajustes manuais são feitos em *Movimentar Estoque*.

---

## 4. Lançamentos financeiros (títulos)
* **Tipo:**
  * *Receita:* valor a receber (vendas, outras entradas).
  * *Despesa:* valor a pagar (fornecedores, aluguel, salários, contas).
* **Status:**
  * *Pendente:* em aberto, ainda não pago ou recebido.
  * *Pago:* liquidado (baixa feita em *Quitar Parcela*).
  * *Cancelado:* anulado manualmente ou pelo cancelamento da venda de origem.
* **Vencido:** um lançamento pendente cuja data de vencimento já passou. O status continua *pendente*; "vencido" é uma situação calculada, exibida no filtro **Vencidos** da tela de Financeiro.
* **Saldo realizado** = receitas pagas − despesas pagas.
* **Saldo projetado** = (receitas pagas + receitas pendentes) − (despesas pagas + despesas pendentes).

---

## 5. Lucro Bruto e Lucro Líquido
* **Lucro Bruto (Operação de Vendas):** Faturamento líquido das vendas − Custo das Mercadorias Vendidas (CMV).
  * Margem Bruta = (Lucro Bruto ÷ Faturamento) × 100.
  * Obtido pela ferramenta `analisar_lucratividade`.
* **Lucro Líquido (Resultado Geral da Empresa):** Lucro Bruto das vendas − Despesas Pagas no período (aluguel, salários, contas operacionais/financeiras quitadas).
  * Margem Líquida = (Lucro Líquido ÷ Faturamento) × 100.
  * Para calcular o Lucro Líquido, cruze o Lucro Bruto de `analisar_lucratividade` com as `despesas_pagas` de `obter_kpis_financeiros`.
  * Se as despesas pagas superarem o lucro bruto, o lucro líquido fica negativo (prejuízo contábil no período).
