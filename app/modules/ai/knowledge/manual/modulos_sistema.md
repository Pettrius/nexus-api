# Telas e Módulos do IntelliData ERP

Este documento descreve cada tela do menu lateral do IntelliData: para que serve, o que é possível fazer nela e qual permissão é necessária. Um usuário só enxerga no menu as telas que o papel dele permite.

---

## Assistente IA
* **Para que serve:** conversar com o IntelliData AI, que consulta os dados reais da empresa (vendas, estoque, clientes, financeiro) e o manual do sistema.
* **O que dá para fazer:** criar conversas, renomear, excluir e retomar conversas antigas. Cada usuário vê apenas as próprias conversas.
* **Análises disponíveis:**
  * **Vendas:** faturamento e ticket médio por período (já com comparação automática com o período anterior), comparação entre dois períodos, evolução por dia/semana/mês com tendência, e ranking de produtos.
  * **Lucro:** receita, custo, lucro bruto e margem por produto, incluindo quem vende muito com margem baixa.
  * **Clientes:** melhores clientes, ticket médio, curva ABC e clientes inativos.
  * **Equipe:** vendas, faturamento, ticket médio e desconto médio por vendedor.
  * **Estoque:** dias de cobertura, previsão de ruptura, sugestão de compra, capital parado e produtos encalhados.
  * **Financeiro:** contas a pagar e a receber, fluxo de caixa projetado por semana, aging dos vencidos e custo das formas de pagamento (quanto se perde em taxas).
* **Períodos aceitos:** hoje, ontem, últimos 7/30/90 dias, mês atual, mês passado, ano atual, todo o histórico, ou um intervalo de datas específico.
* **Provedores de IA:** Google Gemini (nuvem) ou Ollama (IA local, instalada no servidor da empresa).
* **Configuração:** quem tem a permissão *Configurar IA* define o provedor padrão, o modelo e a chave de API do Gemini da empresa.
* **Importante:** o assistente só consulta as áreas que o papel do usuário permite. Um vendedor sem acesso ao Financeiro também não recebe dados financeiros pelo assistente.
* **Permissão:** *Usar assistente*.

---

## Visão Geral
* **Para que serve:** painel inicial com os principais indicadores de vendas da empresa.
* **Permissão:** *Visualizar vendas*.

---

## Vendas (PDV)
* **Para que serve:** registrar vendas e orçamentos e acompanhar o histórico.
* **Lista de vendas:** busca por nome do cliente ou número da venda (ex.: `#123`), com filtro por período (data inicial e final).
* **Status exibidos:** *Em Aberto* (orçamento), *Concluída* e *Cancelada*.
* **Ações por venda:**
  * **Ver Detalhes:** itens, pagamentos, taxas e valor líquido.
  * **Editar:** disponível apenas para vendas *Em Aberto*.
  * **Cancelar Venda:** disponível para vendas que ainda não foram canceladas.
* **Botão principal:** **Iniciar Venda**.
* **Permissões:** *Visualizar vendas*, *Registrar venda*, *Editar venda* e *Cancelar venda*.

---

## Produtos & Estoque
* **Para que serve:** manter o catálogo de produtos, preços e saldo em estoque.
* **Dados do produto:** nome, SKU / código interno, código de barras, descrição, unidade de medida, preço de custo, preço de venda e estoque mínimo.
* **Lista:** busca por nome, SKU ou código de barras. Produtos com saldo igual ou abaixo do estoque mínimo aparecem como críticos.
* **Ações por produto:** Editar, Excluir, **Movimentar Estoque** (entrada ou saída manual) e **Histórico de Movimentações**.
* **Botão principal:** **Novo Produto**.
* **Permissões:** *Visualizar produtos*, *Cadastrar produto*, *Editar produto*, *Excluir produto* e *Movimentar estoque*.

---

## Pessoas
* **Para que serve:** cadastro único de clientes, fornecedores e colaboradores (funcionários).
* **Dados:** nome, CPF/CNPJ, e-mail, telefone e endereço completo. Ao digitar o CEP, o endereço é preenchido automaticamente.
* **Classificação:** uma mesma pessoa pode ser *Cliente*, *Fornecedor* e *Colaborador* ao mesmo tempo.
* **Colaboradores:** recebem um **papel de acesso**, que define o que podem fazer no sistema. Somente quem tem a permissão *Gerenciar papéis* pode definir ou trocar o papel de alguém.
* **Acesso ao sistema:** o botão com ícone de **chave**, na linha do colaborador, cria o login dele, redefine a senha ou bloqueia o acesso (permissão *Gerenciar acessos*).
* **Botão principal:** **Cadastrar Pessoa**.
* **Permissões:** *Visualizar pessoas*, *Cadastrar pessoa*, *Editar pessoa* e *Excluir pessoa*.

---

## Financeiro
* **Para que serve:** controlar contas a receber (receitas) e contas a pagar (despesas).
* **Filtros:** por status (*Todos*, *Pendentes*, *Pagos*, *Vencidos*, *Cancelados*) e por período, usando a data de vencimento ou a de pagamento.
* **Ações por lançamento:**
  * **Quitar Parcela:** marca como recebido (receita) ou pago (despesa). Disponível para lançamentos pendentes.
  * **Editar Lançamento**, **Cancelar Lançamento** e **Excluir Registro**.
* **Botões principais:**
  * **Novo Lançamento:** cria uma receita ou despesa manual.
  * **Configurações:** cadastra formas de pagamento (taxas, prazo de compensação e parcelamento) e categorias financeiras.
* **Vendas concluídas geram lançamentos de receita automaticamente**, um por parcela da forma de pagamento (veja o tópico de regras de negócio).
* **Permissões:** *Visualizar financeiro*, *Lançar título*, *Editar título*, *Excluir título* e *Configurar financeiro*.

---

## Empresa
* **Para que serve:** dados cadastrais da empresa: nome fantasia, razão social, CNPJ, contato e endereço.
* **Editar dados:** botão disponível para quem tem a permissão *Editar empresa*. O CEP preenche o endereço automaticamente.
* **Permissões:** *Visualizar empresa* e *Editar empresa*.

---

## Papéis & Acessos
* **Para que serve:** criar papéis (ex.: Gerente, Estoquista) e marcar as permissões de cada um.
* O papel **Administrador** tem acesso total, inclusive a funções que forem adicionadas no futuro, e não pode ser editado nem excluído.
* Detalhes no tópico de acessos e permissões.
* **Permissão:** *Gerenciar papéis*.

---

## Gestão de Tenants
* Tela exclusiva da equipe que administra a plataforma IntelliData (cadastro e suspensão de empresas clientes). Não aparece para as empresas usuárias.
