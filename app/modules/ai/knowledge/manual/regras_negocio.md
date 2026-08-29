# ⚖️ Regras de Negócio e Cálculos - NEXUS Gestão Comercial

Este documento contém todas as regras operacionais e fórmulas matemáticas utilizadas na plataforma NEXUS.

---

## 1. Cálculos de Vendas e Faturamento

### 1.1. Valor Bruto dos Itens
Para cada item da venda:
$$\text{Subtotal do Item} = \text{Quantidade} \times \text{Preço Unitário}$$
$$\text{Valor Sem Desconto} = \sum (\text{Subtotal dos Itens})$$

### 1.2. Desconto Global
O desconto pode ser concedido diretamente no total da venda ou rateado nos itens. O sistema valida que:
$$\text{Desconto} \le \text{Valor Sem Desconto}$$

### 1.3. Taxas de Formas de Pagamento
Cada forma de pagamento cadastrada pode ter taxa percentual e/ou fixa:
$$\text{Taxa de Pagamento} = (\text{Valor do Pagamento} \times \frac{\text{Taxa Percentual}}{100}) + \text{Taxa Fixa}$$

### 1.4. Valor Líquido Final da Venda
$$\text{Valor Líquido} = \text{Valor Sem Desconto} - \text{Desconto} - \text{Total de Taxas de Pagamento}$$

---

## 2. Regras de Transição de Status da Venda

* **`prospecto` $\rightarrow$ `concluida`:**
  1. Verifica se há saldo suficiente no estoque para todos os itens da venda.
  2. Subtrai a quantidade vendida do `saldo_atual` de cada produto.
  3. Para cada parcela/pagamento associado, gera automaticamente um `FinanceiroTitulo` com:
     - `tipo = receita`
     - `referencia_tipo = venda`, `referencia_id = venda.id`
     - `status = pago` (se dias de recebimento for 0, ex: PIX/Dinheiro) ou `status = pendente` (se dias > 0, ex: Cartão/Boleto).
     - `data_vencimento = data_venda + dias_recebimento`.

* **`concluida` $\rightarrow$ `cancelada`:**
  1. Estorna o saldo dos produtos no estoque somando as quantidades vendidas de volta.
  2. Cancela os títulos financeiros associados que ainda não foram liquidados.

---

## 3. Regras de Estoque Crítico e Reposição

* **Status Crítico:** Um produto é considerado em situação crítica quando:
  $$\text{Saldo Atual} \le \text{Estoque Mínimo}$$
* **Status de Alerta:** Um produto entra em nível de atenção para compra quando:
  $$\text{Estoque Mínimo} < \text{Saldo Atual} \le \text{Estoque Mínimo} \times 1.5$$

---

## 4. Classificação e Ciclo de Vida de Títulos Financeiros

* **`tipo`:**
  - `receita`: Valores a entrar na empresa (vendas, aportes, rendimentos).
  - `despesa`: Valores a sair da empresa (fornecedores, salários, contas operacionais).
* **`status`:**
  - `pendente`: Título em aberto cuja data de vencimento ainda não passou.
  - `atrasado`: Título em aberto cuja `data_vencimento < hoje` e `status != pago`.
  - `pago`: Título liquidado com data de pagamento registrada.
  - `cancelado`: Título anulado por estorno ou cancelamento de venda.

---

## 5. Regras de Autenticação, Usuários e Gestão de Senhas

* **Login Multi-Tenant:**
  - Requer obrigatoriamente 3 parâmetros: `identificador` (empresa/tenant), `email` e `senha`.
* **Segurança de Credenciais:**
  - As senhas são protegidas por hash irreversível Bcrypt.
* **Política de Redefinição e Esquecimento de Senhas:**
  - O sistema **não implementa recuperação automática de senha** por e-mail ou SMS (não há botão "Esqueceu a Senha?" na tela de login nem endpoints de auto-recuperação).
  - Toda alteração de senha deve ser efetuada manualmente pelo **Administrador da empresa (tenant)** por meio da atualização do registro do usuário (`PUT /usuarios/{usuario_id}`).

