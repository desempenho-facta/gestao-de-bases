# Histórico de versões

Uma entrada por envio ao GitHub, a mais nova em cima. A versão é a mesma de `VERSAO` em `core/comum.py`
e aparece na barra lateral do sistema, para conferir o que está no ar.

Numeração `X.Y.Z`: **Z** = correção, **Y** = funcionalidade nova, **X** = mudança que exige ação
(ex.: nova coluna na planilha, novo campo no Secrets).

## 1.5.3 — 16/12/2026
- **Login e transferência para loja sem clientes na base**: nova aba **Administração → Lojas**, com o cadastro vindo da
  Hierarquia Matriz (código, nome, coordenador e regional). A loja cadastrada aparece em Criar login e, com login ativo,
  como destino em Transferir clientes, respeitando a coordenação e a regional. A aba mostra as lojas sem login.
- **Correção importante**: em Criar login, o campo **Login** não acompanhava a loja escolhida e um código não encontrado
  deixava outra loja selecionada (risco de uma loja ver os clientes de outra). Agora a loja começa vazia, e o login da
  loja é sempre o código dela.
- **Planilha**: aba nova `lojas` (criada sozinha). Secrets não muda.
- Muda `core/storage.py`, `core/repo.py`, `core/comum.py` (versão), `paginas/admin.py`, `paginas/transferencias.py` e
  este arquivo.

## 1.5.2 — 15/12/2026
- **Troca de clientes entre lojas** (nova página **Transferir clientes**): o Coordenador transfere entre as lojas da
  coordenação dele, o Regional entre as da regional e o Admin em toda a Rede. A Diretoria só acompanha.
  - Escolha por loja de origem, status, marcação na lista ou quantidade; uma ou mais lojas de destino; motivo
    obrigatório; resumo antes de confirmar; dá para desfazer enquanto a loja nova não registrar nada.
  - Pode: não trabalhado, SEM CONTATO, NÃO LOCALIZADO, SEM INTERESSE. Só com retorno vencido: AGENDAMENTO, RETORNO
    CONTATO, EM NEGOCIAÇÃO. Não pode: FECHADO, POLITICA INTERNA, SEM OPERAÇÕES DISPONÍVEIS e grupo PRÓXIMO MÊS.
    A regra muda em Administração → Status → **Permite transferir**. Limite de 2 trocas por cliente em cada base.
- **Medição antes × depois**: tentativas, contatos e vendas ficam com a loja que fez. Na loja nova o cliente entra como
  RECEBIDO (A TRABALHAR). Por coordenação, regional e Rede cada cliente conta uma vez só.
  - Painéis ganham **Recebidos**, **Cedidos** e **Cedidos sem trabalhar**.
- Loja: lista **Recebidos**, coluna "Recebido da loja" e histórico anterior na ficha, com a loja de cada registro.
- **Correção importante**: com duas pessoas da mesma loja na tela ao mesmo tempo, a tratativa podia ser gravada em
  **outro cliente** (a lista mudava de ordem enquanto a pessoa preenchia). Agora a lista fica parada até salvar.
- **Correção**: em Meu painel, "Por consultor" mostrava consultores de todas as lojas da base; agora só os da loja.
- **Planilha**: aba nova `transferencias` e coluna `permite_transferir` em `status` (criadas sozinhas). Secrets não muda.
- Muda `app.py`, `core/` (`storage.py`, `repo.py`, `metricas.py`, `comum.py`), `paginas/` (todas, menos
  `carregar_base.py`), nova `paginas/transferencias.py`, e este arquivo.

## 1.5.1 — 09/12/2026
- **Novo grupo de status PRÓXIMO MÊS** (ex.: APTO PARA REFIN FIM DO MÊS), para cliente que só pode ser
  trabalhado no mês seguinte. Registrar esse status não soma tentativa nem conta o cliente como trabalhado
  (tentativas anteriores continuam valendo); fica fora de perdas e da carteira em aberto.
- Loja: nova lista **Próximo mês**; esses clientes saem de "Não trabalhados" e "Em andamento".
- Diretoria: o grupo aparece no gráfico "Situação dos clientes".
- Call Center: "Só clientes em aberto" também tira os marcados para o próximo mês.
- **Extração só para o ADMIN**: Coordenador, Regional e Diretoria (e Loja) não veem mais os botões de Excel
  (Painel das lojas, Clientes, Visão estratégica) nem o arquivo do discador; o botão "baixar CSV" da barra
  das tabelas fica escondido para quem não é ADMIN.

## 1.5.0 — 04/12/2026
- **Observação "não salvava"**: em cliente com retorno vencido (agendamento/negociação), incluir só a
  observação exigia data nova e o erro aparecia embaixo da tabela. Agora a data vencida só é barrada se a
  pessoa mudar a data ou o status; e as mensagens do salvar aparecem **em cima** da tabela.
- Coluna **Observação** mostra a última observação registrada; escrever por cima grava uma nova.
- Botão **Salvar tratativas** também em cima da tabela.
- **CPF** logo depois do nome do cliente (antes ficava na última coluna).
- Administração → Bases → **Corrigir coluna de uma base já carregada**: move para CPF/telefone uma
  coluna que não foi reconhecida na carga, sem recarregar a base e sem perder tratativas.
- Nova página **Clientes** (Coordenador, Regional, Diretoria e Admin): lista cliente a cliente, só leitura,
  com filtros por base, regional, coordenador, loja, status e busca; ficha com histórico; Excel da lista
  (download registrado em Administração → Sistema).
- Muda `app.py`, `core/metricas.py`, `core/repo.py`, `core/comum.py`, `paginas/loja_base.py`,
  `paginas/admin.py`, nova `paginas/clientes.py`, e este arquivo. Planilha e Secrets não mudam.

## 1.4.0 — 04/12/2026
- **Canal da base**: Loja ou Call Center, escolhido na carga (e corrigível em Administração → Bases).
  Bases antigas contam como Loja. Logins seguem iguais.
- **Base para o discador**: em bases de Call Center, Coordenador, Regional e Admin têm no Painel das lojas
  o botão para baixar Excel com loja, nome, CPF, telefones, status atual e data de retorno, só das lojas que
  o login enxerga. Padrão: todos os clientes; opção "Só clientes em aberto".
- **Registro de downloads**: cada download fica gravado (quem, quando, base, quantidade, filtro) na aba
  nova `downloads`, visível em Administração → Sistema.
- **Planilha**: a aba `campanhas` ganha a coluna `canal` e é criada a aba `downloads`. O sistema faz isso
  sozinho na primeira vez que roda esta versão (testado na planilha de teste). Secrets não muda.
- Muda `core/storage.py`, `core/repo.py`, `core/comum.py`, `paginas/carregar_base.py`, `paginas/admin.py`,
  `paginas/painel_geral.py`, `README.md` e este arquivo.

## 1.3.2 — 04/12/2026
- Minha base: coluna **Último consultor** (código – nome do cadastro) depois de "Retornar em", com a
  **Última tratativa** ao lado. Só leitura.
- Rodar local: `rodar_local.bat` confere Python, bibliotecas e secrets de teste antes de abrir
  (`verificar_ambiente.py`); README atualizado.
- Muda `paginas/loja_base.py`, `core/comum.py`, `README.md` e este arquivo.

## 1.3.1 — 04/12/2026
- Minha base: **Retornar em** volta a ter o calendário (continua vindo preenchida com a data já marcada).
  Cliente sem data aparece com "None" em cinza nessa coluna (é como o Streamlit mostra data vazia).
- Muda `paginas/loja_base.py`, `core/comum.py` e este arquivo.

## 1.3.0 — 04/12/2026
- Administração → Bases → **Excluir base ou zerar histórico**: apaga direto da planilha
  (clientes + tratativas + a base, ou só as tratativas). Pede para baixar a cópia de segurança em Excel e
  digitar o nome da base. Os logins das lojas continuam.
- Regravação de abas mais segura: grava por cima e só depois corta as linhas que sobraram
  (a aba não fica vazia se a conexão cair no meio).
- Muda `core/repo.py`, `core/storage.py`, `paginas/admin.py`, `core/comum.py` e este arquivo.
  Sem mudança na estrutura da planilha nem no Secrets.

## 1.2.3 — 04/12/2026
- Colunas a mais da base (produto, margem etc., escolhidas na carga) aparecem na tabela **Minha base**,
  só leitura, depois de "Retornar em", e no Excel do **Painel das lojas** (aba status_clientes),
  uma coluna para cada.
- Muda `core/metricas.py`, `paginas/loja_base.py`, `paginas/painel_geral.py`, `core/comum.py` e este arquivo.

## 1.2.2 — 04/12/2026
- Minha base: uma coluna só, **Status**, já preenchida com o status atual (não aparece mais "None").
  Para tabular, clicar no Status e trocar. Coluna **Nova tent.** para registrar outra tentativa com o
  mesmo status. Só viram tentativa as linhas alteradas.
- **Retornar em** vem preenchida com a data marcada, digitada como DD/MM/AAAA; obrigatória nos status que
  exigem retorno e sem data passada.
- Inclui no README a rotina semanal de consultores pelo D-1.
- Só muda `paginas/loja_base.py`, `core/comum.py`, `README.md` e este arquivo.

## 1.2.1 — 03/12/2026
- Minha base: coluna **Status atual** passou para antes de **Novo status** (antes ficava fora da tela, à direita,
  e parecia que o status salvo não tinha ficado). Novo status volta vazio depois de salvar: é o campo do
  próximo registro.
- Só muda `paginas/loja_base.py`, `core/comum.py` (versão) e este arquivo.

## 1.2.0 — 03/12/2026
- Novo perfil **DIRETORIA** (criar em Administração → Usuários): só visualização, todas as lojas,
  sem Carregar base nem Administração.
- Nova página **Visão estratégica** (Diretoria e Admin): resumo com lojas ativas, consultores ativos,
  dias até o 1º contato e carteira em aberto; funil da base; situação dos clientes e motivos de perda;
  comparativo por regional, coordenação e loja; gráfico esforço × resultado; destaques (top/bottom);
  evolução semanal; comparação entre bases; produtividade por consultor; resumo em Excel (sem dados de clientes).
- `configurar_teste.py`: monta o secrets.toml local com a conta de serviço e a planilha de teste.
- Sem mudança na planilha nem no Secrets do Streamlit Cloud.

## 1.1.0 — 03/12/2026
- Cadastro de consultores atualizado semanalmente: prazo informado passou de 1–2 para até 5 dias.
- Tela de consultores mostra o formato do arquivo e avisa código de loja que não existe nas bases.
- Modelo `exemplo/modelo_consultores.xlsx`.
- Versão na barra lateral e faixa vermelha "AMBIENTE DE TESTE" quando o `secrets.toml` tem `ambiente = "teste"`.

## 1.0.0 — 03/12/2026
- Primeira publicação no Streamlit Cloud com Google Sheets.
