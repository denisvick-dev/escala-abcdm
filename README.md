# escala-abcdm
Portal que mostra as folgas dos colaboradores da Operação ABCDM.

## Editar a escala dos técnicos

Com um perfil administrativo, abra **Escala da Equipe → Editar escala**.
Escolha o mês, o técnico (por nome ou RE) e a data. Confira a marcação atual,
selecione a nova e clique em **Salvar alteração**.

A edição afeta apenas o dia escolhido na planilha dos técnicos. A conta de
serviço do portal precisa ter permissão de edição nessa planilha do Google Sheets.
Monitores e usuários IQ continuam com acesso somente para consulta.

### Testes

Com as dependências do portal instaladas, execute `python -m unittest discover -s tests -v`.
Os testes usam planilhas simuladas e não acessam o Google Sheets.
