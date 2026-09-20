# Acessos, Papéis e Permissões no IntelliData ERP

Como funciona o controle de acesso: quem pode fazer o quê, como dar login a um funcionário e o que fazer quando alguém esquece a senha.

---

## 1. Como o controle de acesso funciona
* Cada **colaborador** tem **um papel** (ex.: Administrador, Vendedor, Caixa).
* Cada papel tem uma lista de **permissões** (ex.: *Visualizar vendas*, *Cancelar venda*, *Visualizar financeiro*).
* Todos os colaboradores do mesmo papel têm exatamente as mesmas permissões.
* O menu, os botões e o assistente de IA mostram apenas o que o papel permite. Tentativas fora do permitido são bloqueadas com a mensagem "Acesso negado".
* Mudanças de papel ou de permissões valem **na próxima ação do usuário**, sem precisar sair e entrar de novo.

## 2. Papéis padrão
Toda empresa nova começa com três papéis. O administrador pode ajustar as permissões de *Vendedor* e *Caixa* e criar outros papéis.
* **Administrador:** acesso total, inclusive a funções adicionadas em versões futuras. Não pode ser editado nem excluído.
* **Vendedor:** vendas (visualizar, registrar e editar), consulta de produtos, cadastro de pessoas, consulta dos dados da empresa e uso do assistente de IA.
* **Caixa:** registro e consulta de vendas, consulta de produtos, consulta de pessoas e dos dados da empresa.

## 3. Criar um papel e definir permissões
1. No menu, abra **Papéis & Acessos** e clique em **Novo papel**.
2. Informe o nome (ex.: "Gerente de Estoque") e, se quiser, uma descrição.
3. Com o papel selecionado, marque as permissões desejadas. Elas são agrupadas por módulo, e cada grupo tem a opção *Marcar todas*.
4. Clique em **Salvar permissões**.
* Um papel só pode ser excluído quando nenhuma pessoa estiver usando ele.
* Exige a permissão *Gerenciar papéis*.

## 4. Atribuir um papel a um colaborador
1. Em **Pessoas**, edite o cadastro da pessoa e marque *Colaborador* em **Classificação Comercial**.
2. No campo **Papel de acesso**, escolha o papel e salve.
* Somente quem tem a permissão *Gerenciar papéis* (normalmente o Administrador) pode definir ou trocar o papel de alguém, inclusive o próprio. Para os demais, o papel aparece apenas para leitura.

## 5. Dar acesso ao sistema (criar o login) de um funcionário
1. Garanta que a pessoa está marcada como *Colaborador* e tem um **Papel de acesso** definido. Sem papel, o login não pode ser criado.
2. Em **Pessoas**, clique no botão com ícone de **chave** na linha do colaborador.
3. Informe o **E-mail de login** e uma **Senha inicial** com no mínimo 8 caracteres.
4. Clique em **Criar acesso** e repasse o e-mail e a senha ao funcionário.
5. No primeiro acesso, o funcionário é obrigado a criar uma senha pessoal antes de usar o sistema.
* Exige a permissão *Gerenciar acessos*.

## 6. Como o funcionário entra no sistema
Na tela de login são necessários três dados:
* **Empresa:** o identificador (código) da empresa, informado pelo administrador.
* **E-mail** de login.
* **Senha.**

## 7. Esqueci minha senha
* O IntelliData **não tem** recuperação de senha por e-mail ou SMS, nem botão "Esqueceu a senha?" na tela de login.
* O funcionário deve pedir ao **administrador da empresa**, que faz assim:
  1. Em **Pessoas**, clica na **chave** do colaborador.
  2. Digita uma nova senha temporária em **Redefinir senha** e confirma.
  3. Repassa a senha ao funcionário, que será obrigado a trocá-la no próximo acesso.
* Se quem esqueceu a senha é o único administrador da empresa, é preciso contatar o suporte da plataforma IntelliData.

## 8. Bloquear ou remover o acesso de um funcionário
1. Em **Pessoas**, clique na **chave** do colaborador.
2. Use **Bloquear acesso** para suspender o login (pode ser liberado depois com **Liberar acesso**) ou **Remover acesso** para excluir o login.
* O bloqueio vale na hora: o funcionário perde o acesso já na próxima ação, mesmo que esteja com o sistema aberto.
* Desativar o cadastro da pessoa também impede o login.

## 9. Proteções automáticas
* A empresa **nunca fica sem administrador**. O sistema impede tirar o papel, bloquear o acesso, desativar ou excluir o último administrador ativo.
* O papel *Administrador* não pode ser alterado nem excluído.
* Um funcionário não consegue aumentar o próprio nível de acesso: definir papéis é exclusivo de quem tem *Gerenciar papéis*.
