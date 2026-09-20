# Manual do Sistema — IntelliData ERP

A documentação funcional do sistema (telas, passo a passo das operações, regras
de negócio e controle de acesso) fica em:

```
app/modules/ai/knowledge/manual/
├── modulos_sistema.md        # o que é cada tela e qual permissão exige
├── fluxos_operacionais.md    # passo a passo das operações do dia a dia
├── regras_negocio.md         # fórmulas e efeitos de cada status
└── acessos_e_permissoes.md   # papéis, permissões, logins e senhas
```

Essa é a **fonte única de verdade**: são os mesmos arquivos que o assistente de
IA lê em tempo real para responder aos usuários. Manter só uma cópia evita que a
documentação e as respostas da IA divirjam.

Ao mudar uma regra ou uma tela, atualize o arquivo correspondente — a IA passa a
usar o novo conteúdo na mesma hora, sem precisar de reinício ou reindexação.

Para a referência técnica dos endpoints da API, veja [api_docs.md](api_docs.md).
