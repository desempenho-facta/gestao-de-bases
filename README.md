# Gestão de Bases das Lojas

Sistema simples em Streamlit para as lojas registrarem o trabalho feito sobre as bases enviadas
(tentativas de contato, status de cada cliente) e para a Monitoria e Desempenho acompanhar tudo em tempo real.
Não usa banco de dados: grava em **Google Sheets** (produção) ou em **CSV** numa pasta (teste local).

## Como funciona

| Quem | Entra com | Vê |
|---|---|---|
| Loja | código da loja + senha fixa | **Minha base**: só os clientes dela, registra o status de cada um. **Meu painel**: o próprio trabalho. |
| Coordenador / Regional | login próprio | **Painel das lojas** filtrado pelas lojas dele. |
| Diretoria | login próprio (perfil DIRETORIA) | **Visão estratégica** e **Painel das lojas** de todas as lojas. Só visualiza. |
| Monitoria (ADMIN) | `admin` | Painel de todas as lojas, **Visão estratégica**, **Carregar base**, **Administração**. |

1. A Monitoria sobe **um arquivo único** (Excel/CSV) com loja, coordenador, regional e dados do cliente.
   O sistema sugere qual coluna é o quê, confere a base e publica. Cada loja passa a ver só os seus clientes.
2. Na publicação, ele cria o login das lojas que ainda não têm e gera um Excel com as senhas (só aparece uma vez).
3. O consultor informa o **código de consultor** (só números). A lista sugere os consultores da loja com o nome,
   a partir do cadastro em Administração → Consultores. Código fora do cadastro é aceito, com aviso para conferir
   (o cadastro é atualizado semanalmente; consultor novo pode levar até 5 dias para entrar). Depois ele escolhe o **Novo status** nas linhas que tratou (com observação e data de retorno,
   quando o status exige) e clica em **Salvar tratativas**. Cada registro conta como uma tentativa.
4. O painel mostra por loja, coordenador e regional: % da base trabalhada, tentativas por cliente, % de contato,
   vendas declaradas, retornos vencidos, registros do dia e **lojas paradas** (dias sem registro).
   Exporta tudo em Excel para cruzar com a conversão real.

**Call Center**: na carga, marque o canal **Call Center**. A distribuição e os logins são iguais aos de loja;
a diferença é que Coordenador e Regional (e Admin) podem baixar, no Painel das lojas, o Excel para o discador
(nome, CPF, telefones, status atual). Cada download fica registrado em Administração → Sistema.

Várias bases podem ficar ativas ao mesmo tempo. Encerrar uma base (Administração → Bases) tira ela da tela da loja,
mas o histórico continua no painel. Para apagar de vez (teste, base errada), use **Excluir base ou zerar histórico**
na mesma tela: baixa a cópia de segurança, digita o nome da base e confirma. Não precisa mexer na planilha.

## Rodar no computador (teste)

Jeito mais fácil: dois cliques em **`rodar_local.bat`**. Antes de abrir o sistema ele confere
(com `verificar_ambiente.py`) se a máquina tem Python 3.11+, as bibliotecas do `requirements.txt` e o
`secrets.toml` de teste. Se faltar algo, pergunta se quer baixar e instalar (Python pelo winget, bibliotecas
pelo pip). Não roda se o `secrets.toml` apontar para uma planilha sem `ambiente = "teste"`.

Pelo PowerShell:

```powershell
cd M:\DESEMPENHO_COMERCIAL\AUTOMACOES_RELATORIOS\APLICATIVOS\GESTAO_BASES_LOJAS
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Os comandos acima são para o **PowerShell**. No **Prompt de Comando (cmd)**, troque a primeira linha por
`cd /d M:\DESEMPENHO_COMERCIAL\AUTOMACOES_RELATORIOS\APLICATIVOS\GESTAO_BASES_LOJAS`: sem o `/d`, o cmd não muda de unidade (C: → M:).

Primeiro acesso: login `admin`, senha `admin123` (troque em Administração → Usuários).
Os dados ficam em `dados\*.csv`. Para testar, use `exemplo\base_exemplo.xlsx` (dados inventados; gere de novo com
`python gerar_base_exemplo.py`).

## Colocar no Google Sheets

1. No Google Cloud Console, crie um projeto, ative a **Google Sheets API** e a **Google Drive API**
   e crie uma **conta de serviço**. Baixe a chave JSON.
2. Crie uma planilha vazia e **compartilhe com o e-mail da conta de serviço** como Editor.
3. Copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha `spreadsheet_key`
   e os campos da chave JSON. No Streamlit Cloud, cole o mesmo conteúdo em *Settings → Secrets*.
4. Na primeira execução o sistema cria as abas `usuarios`, `status`, `campanhas`, `clientes` e `tratativas`.

5. **Teste local já gravando no Sheets** antes de publicar: rode `python -m streamlit run app.py` com o
   `secrets.toml` preenchido, carregue a base de exemplo, registre algumas tratativas e confira as abas da planilha.
   (Essa conexão ainda não foi testada com credenciais reais.)

## Publicar online (Streamlit Community Cloud)

1. **Criar o repositório na conta da empresa** (no site do GitHub):
   - dentro da organização da empresa: *New repository* → nome sugerido `gestao-bases-lojas`;
   - visibilidade **Private**; **não** marque "Add a README" nem ".gitignore" (já existem na pasta);
   - em *Settings → Collaborators and teams*, dê acesso a quem mais vai manter o sistema.
   Tudo é feito **pelo site do GitHub**: não é preciso instalar nem usar o Git no computador.
2. **Separar os arquivos que podem subir**. Pelo site, o `.gitignore` **não** protege nada: tudo o que for
   arrastado sobe. Por isso o envio sai sempre de uma pasta limpa, montada por este comando:
   ```powershell
   cd M:\DESEMPENHO_COMERCIAL\AUTOMACOES_RELATORIOS\APLICATIVOS\GESTAO_BASES_LOJAS; python preparar_envio.py
   ```
   Ele cria a pasta `envio_github` só com o código, o visual e a base de exemplo (dados inventados).
   **Nunca** entram `secrets.toml`, a pasta `dados` ou bases reais de clientes. Envie sempre a partir dela.
3. **Enviar pelo navegador**: no repositório, *Add file → Upload files*. Abra a pasta `envio_github` no Windows
   Explorer, selecione **tudo o que está dentro dela** (Ctrl+A) e arraste para a página. As subpastas
   (`core`, `paginas`, `assets`, `.streamlit`, `exemplo`) sobem junto, com a mesma estrutura.
   Em *Commit changes*, escreva o que mudou e mantenha *Commit directly to the main branch*.
   Confira na lista de arquivos do repositório que aparecem `app.py`, as pastas acima e o arquivo
   `.streamlit/config.toml`. Se a pasta `.streamlit` não tiver subido, crie o arquivo à mão:
   *Add file → Create new file*, digite o nome `.streamlit/config.toml` e cole o conteúdo do arquivo local.

   **Alterações futuras**: siga a seção *Testar e publicar uma nova versão*, mais abaixo. Em resumo: rode
   `python preparar_envio.py` de novo e repita o *Upload files* com o conteúdo da pasta. Arquivos com o mesmo nome são substituídos. Arquivo apagado no projeto não some sozinho do GitHub:
   apague-o pelo site (abrir o arquivo → ícone de lixeira → *Commit changes*).
   Para pequenos ajustes dá para editar direto no site (abrir o arquivo → ícone de lápis), mas aí copie a mudança
   também para a pasta do `M:`, senão o próximo envio desfaz a edição.
4. **Streamlit Cloud**: entre em <https://share.streamlit.io> com a conta do GitHub da empresa.
   - Na primeira vez, o Streamlit pede permissão para ler os repositórios. Como o repositório é **privado e de uma
     organização**, um **administrador da organização** no GitHub precisa aprovar o app "Streamlit"
     (*Organization settings → Third-party access / GitHub Apps*). Sem isso o repositório não aparece na lista.
   - *Create app* → escolha o repositório, a branch `main` e o arquivo `app.py`.
     Em *Advanced settings*, escolha Python 3.12.
5. **Secrets**: em *Advanced settings → Secrets* (ou depois em *Settings → Secrets*), cole o conteúdo do seu
   `secrets.toml` (planilha, conta de serviço e `admin_senha_inicial`). Sugestão: inclua também
   `chave_sessao = "<texto aleatório longo>"`, para o login por F5 continuar valendo depois que o app reinicia.
6. **Deploy**. O endereço fica no formato `https://<nome>.streamlit.app`; dá para escolher o nome.
7. **Primeiro uso**:
   - entre como `admin` e troque a senha (Administração → Usuários);
   - suba o cadastro de consultores (Administração → Consultores);
   - carregue a primeira base e baixe o Excel com os logins das lojas;
   - (opcional) crie logins de coordenadores e regionais;
   - envie link + login + senha para cada loja.
8. **Atualizações**: cada envio (*Commit changes*) na branch `main` republica o app sozinho em 1 a 2 minutos. Os dados não se perdem
   (estão na planilha); só as tratativas dos últimos 5 segundos antes do reinício, se houver.

### Pontos de atenção do plano gratuito

- **Link público**: qualquer um com o endereço chega à tela de login, mas só entra com usuário e senha.
  O modo "app privado" exige convidar cada pessoa por e-mail; não serve para ~255 lojas.
- **Hibernação**: sem acessos por um tempo, o app dorme. O primeiro acesso depois disso leva de 30 s a 1 min.
  Nada se perde.
- **Recursos**: ~1 GB de memória. Atende centenas de milhares de clientes; acima disso, divida por planilha/trimestre.
- **Um processo só**: não publique duas cópias do app apontando para a mesma planilha.
- **TI/LGPD**: CPF e telefone ficam no Google Sheets e passam pelo servidor do Streamlit. Tenha o aval antes de usar
  base real. Se não for aprovado, o mesmo sistema roda num servidor interno
  (`python -m streamlit run app.py --server.port 8501`) com dados em CSV ou na mesma planilha Google.

## Cadastro de consultores (semanal)

Administração → Consultores → subir Excel ou CSV com **uma linha por consultor** (modelo em
`exemplo\modelo_consultores.xlsx`):

| COD_CONSULTOR | NOME_CONSULTOR | COD_LOJA |
|---|---|---|
| 8701 | MARIA SILVA | 9001 |

- `COD_LOJA` no **mesmo formato** da base de clientes (com ou sem zero à esquerda, igual). A tela avisa
  códigos de loja que não existem nas bases.
- O arquivo **substitui o cadastro inteiro**: suba sempre a lista completa, não só os novos.
- Consultor que atende mais de uma loja: uma linha para cada loja.
- Os nomes das colunas podem variar; o sistema sugere e você confirma antes de salvar.

**Rotina semanal a partir do D-1** (só no computador da Monitoria, não vai para o GitHub):
```powershell
cd M:\DESEMPENHO_COMERCIAL\AUTOMACOES_RELATORIOS\APLICATIVOS\GESTAO_BASES_LOJAS; python gerar_consultores_d1.py
```
Pega o `analitico_lojas_*.csv` mais recente de `AUTOMACOES_RELATORIOS\D-1\historico`, tira vagas (`V-xx`),
`SUPERVISOR`, "sem consultor" e vendas de transferidos, e grava `cadastros\consultores_D1_<data>.xlsx`.
Suba esse arquivo em Administração → Consultores.

## Ambiente de teste (planilha separada)

Testes de funcionalidade nova **nunca** usam a planilha de produção. A separação é feita só pelo Secrets:
o mesmo código roda nos dois lugares, cada um com a sua planilha.

| Onde | Secrets | Planilha |
|---|---|---|
| Seu computador | `.streamlit\secrets.toml` com `ambiente = "teste"` | **gestao-bases-lojas-TESTE** |
| Streamlit Cloud | *Settings → Secrets* do app (sem a linha `ambiente`) | planilha de produção |

Montar uma vez (com **conta de serviço própria de teste**, que não enxerga a produção):
1. **Guarde o Secrets de produção**: copie o conteúdo de *Settings → Secrets* do app para um lugar seguro
   (fora do projeto e fora do GitHub). É a sua cópia de segurança.
2. **Criar a conta de teste** no Google Cloud Console, no mesmo projeto da produção:
   *IAM e administrador → Contas de serviço → Criar conta de serviço* → nome `gestao-bases-teste` →
   *Criar e continuar* → pule os papéis → *Concluir*. Abra a conta → aba *Chaves* → *Adicionar chave →
   Criar nova chave → JSON*. Salve o arquivo **fora** da pasta do projeto (ex.: `C:\Users\<você>\chaves\`).
3. **Criar a planilha** `gestao-bases-lojas-TESTE` no Google Drive e compartilhar **só com o e-mail da conta
   de teste** (está no JSON, campo `client_email`) como Editor. Não compartilhe a produção com ela.
4. **Montar o secrets local** (guarda o anterior como `secrets_anterior_<data>.toml`, testa a conexão e
   confirma que a conta de teste não abre a planilha anterior):
   ```powershell
   cd M:\DESEMPENHO_COMERCIAL\AUTOMACOES_RELATORIOS\APLICATIVOS\GESTAO_BASES_LOJAS; python configurar_teste.py "C:\caminho\chave-teste.json" "URL da planilha de teste"
   ```
5. Rode `python -m streamlit run app.py`. A faixa do topo mostra **AMBIENTE DE TESTE** em vermelho.
   Na primeira vez o sistema cria as abas; carregue `exemplo\base_exemplo.xlsx` e
   `exemplo\modelo_consultores.xlsx` para ter dados.

A chave da conta de **produção** fica só no Secrets do Streamlit Cloud (e na sua cópia de segurança).

Regras:
- Se a faixa vermelha **não** aparecer no seu computador, pare (Ctrl+C): você está gravando na produção.
- No Streamlit Cloud a faixa **nunca** deve aparecer. Se aparecer, o Secrets do app está com a linha `ambiente`.
- A planilha de teste pode ser apagada e recriada quando quiser.

## Testar e publicar uma nova versão

Correção urgente, melhoria ou voltar versão: veja o passo a passo em `GUIA_VERSOES.md` (só na pasta do `M:`).

O Secrets do Streamlit Cloud **não muda** numa atualização de código. Só mexa nele se a nova versão pedir
um campo novo (isso vem anotado em `VERSOES.md`).

1. **Desenvolver e testar no computador**, com a faixa *AMBIENTE DE TESTE* visível. Teste a funcionalidade nova
   e o básico: login de loja, salvar tratativa, painel geral.
2. **Numerar a versão**: em `core\comum.py`, aumente `VERSAO` (ex.: `1.1.0` → `1.1.1` correção,
   `1.2.0` funcionalidade nova) e escreva o que mudou no topo de `VERSOES.md`.
3. **Gerar o envio**: `python preparar_envio.py`. Ele monta `envio_github` e guarda uma cópia da versão em
   `versoes\gestao-bases-lojas_vX.Y.Z.zip` (para voltar atrás).
4. **Escolher o horário**: o app reinicia ao receber o envio e perde no máximo os registros dos últimos 5 segundos.
   Prefira horário de pouco uso (almoço, depois das 18h).
5. **Enviar**: GitHub → *Add file → Upload files* → arrastar o conteúdo de `envio_github`.
   Mensagem do commit: `v1.1.1 - o que mudou`.
   **Antes de clicar em *Commit changes***, confira na lista que aparecem caminhos com pasta
   (`core/comum.py`, `paginas/...`). Se só aparecerem arquivos soltos, as subpastas ficaram de fora e o app
   quebra com `ImportError`: nesse caso, entre em cada pasta no GitHub (`core`, `paginas`, `exemplo`) e envie
   os arquivos dela por lá.
6. **Conferir em 2 minutos**: abra o app online, veja na barra lateral se a versão é a nova,
   entre como uma loja de teste ou como admin e faça um teste rápido.
7. **Se deu problema, voltar atrás**: descompacte o zip da versão anterior (em `versoes\`) e envie o conteúdo
   dele do mesmo jeito (passo 5). O app volta como estava; os dados da planilha não são afetados.

Cuidados:
- **Mudança de estrutura da planilha** (coluna nova numa aba) precisa de atenção especial: teste com uma cópia
  da planilha de produção antes (Arquivo → Fazer uma cópia, compartilhar com a conta de serviço e apontar o teste
  para ela).
- **Não edite direto no site do GitHub** sem copiar a mudança para o `M:`; o próximo envio desfaria a edição.
- **Não edite à mão** as abas da planilha de produção com o app no ar, principalmente `tratativas`.

## Alternativa: rodar na máquina dedicada (se TI/LGPD não liberar o Streamlit Cloud)

Desenvolva e teste no seu computador; a máquina dedicada recebe o código sem precisar de Git.

1. Na máquina: instale Python 3.12.
2. Leve o código para lá, de um destes jeitos:
   - copie a pasta `envio_github` (gerada por `python preparar_envio.py`) para, por exemplo, `C:\Sistemas\gestao-bases-lojas`; ou
   - no site do GitHub, *Code → Download ZIP* e descompacte nessa pasta.

   Depois instale as dependências:
   ```powershell
   cd C:\Sistemas\gestao-bases-lojas; python -m pip install -r requirements.txt
   ```
3. Copie à parte o `.streamlit\secrets.toml` (ele não vai para o GitHub). **Não copie a pasta `dados`** do seu
   computador: ela tem só a base de teste.
4. Faça o sistema subir sozinho: Agendador de Tarefas → tarefa *Ao iniciar o computador*, executando
   `python -m streamlit run app.py --server.port 8501 --server.headless true` com *Iniciar em* = pasta do projeto.
5. Peça ao TI para liberar a porta 8501 e definir como as lojas acessam (rede interna/VPN ou acesso externo).
6. Atualizar depois de uma mudança: substitua os arquivos da pasta pelos da nova `envio_github` (ou de um novo
   *Download ZIP*), sem apagar o `secrets.toml` nem a pasta `dados` da máquina, e reinicie a tarefa.

Em qualquer caso, **só uma cópia do sistema rodando por planilha**: desligue o do seu computador quando o da
máquina dedicada (ou do Streamlit Cloud) estiver no ar.

### Por que dá certo sem banco

- Todas as sessões compartilham um único objeto em memória. A loja salva, o painel já mostra.
- A aba `tratativas` é **só de acréscimo** (um log). Ninguém sobrescreve linha de outra loja.
  O status atual do cliente é o último registro dele.
- As tratativas vão para a planilha **em lote a cada 5 segundos**, numa chamada só. O Google aceita
  ~60 gravações por minuto; com 250 lojas salvando ao mesmo tempo continuam sendo no máximo 12 chamadas por minuto.
  Se o Google recusar (cota, rede), a fila tenta de novo sozinha. A fila aparece em Administração → Sistema.
- Leitura completa da planilha só na partida e a cada 15 minutos (ou pelo botão *Recarregar*).

### Limites

- Uma planilha Google comporta 10 milhões de células. Ex.: 100 mil clientes × 12 colunas = 1,2 mi;
  300 mil tratativas × 10 colunas = 3 mi. O uso aparece em Administração → Sistema.
  Se chegar perto, comece uma planilha nova por trimestre.
- O app deve rodar em **um único processo** (é o padrão do Streamlit Cloud). Duas cópias rodando ao mesmo tempo
  não enxergariam os registros uma da outra até a próxima recarga.
- Se o servidor cair, perde no máximo os registros dos últimos 5 segundos.
- Atualizar a página (F5) mantém o login por 12 horas (token na URL). Fechar e abrir o navegador pede login de novo.

## Status

A lista vem com status de exemplo e é editável em Administração → Status. Cada status tem:
**conta contato** (falou com o cliente), **convertido** (venda), **final** (sai da fila),
**exige retorno** (obriga data). Não renomeie um status já usado: crie outro e desative o antigo.

## Estrutura

```
app.py                  login e menu por perfil
core/storage.py         CSV local ou Google Sheets (mesma interface)
core/repo.py            dados em memória, fila de gravação, campanhas, usuários
core/metricas.py        status atual por cliente e indicadores
core/auth.py            hash de senha (PBKDF2)
core/comum.py           conexão, escopo por perfil, token de sessão
paginas/                telas (loja, painel geral, carregar base, administração)
```
