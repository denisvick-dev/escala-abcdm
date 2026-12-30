# escala-abcdm
Portal que mostra as folgas dos colaboradores da Operação ABCDM.

## Editar a escala dos técnicos

Com um perfil administrativo, abra **Escala da Equipe → Editar escala**.
Escolha o mês, o técnico (por nome ou RE) e a data. Confira a marcação atual,
selecione a nova e clique em **Salvar alteração**.

A edição afeta apenas o dia escolhido na planilha dos técnicos. A conta de
serviço do portal precisa ter permissão de edição nessa planilha do Google Sheets.
Monitores e usuários IQ continuam com acesso somente para consulta.

Se o editor não carregar após atualizar o projeto, confirme que a página e os
módulos estão na mesma revisão do Git. Encerre o servidor com `Ctrl+C` e inicie-o
novamente na raiz do projeto com `python -m streamlit run streamlit_app.py`.
Recarregar só a página no navegador não reinicia o processo do Python.

### Testes

Com as dependências do portal instaladas, execute `python -m unittest discover -s tests -v`.
Os testes usam planilhas simuladas e não acessam o Google Sheets.
