# J.A.R.V.I.S. para Windows

Assistente local em português brasileiro para Windows 11, com chat, voz, visão, memória e automação por ferramentas autorizadas pelo usuário.

![Tela inicial do J.A.R.V.I.S.](docs/interface.png)

## Iniciar

Após a instalação, abra **J.A.R.V.I.S.** pelo menu Iniciar ou execute **Iniciar.cmd**. A tela inicial tem atalhos para consultar o estado do computador, criar um lembrete e analisar um arquivo. Use **Ctrl+L** para escrever na conversa. **/ajuda** mostra os comandos do chat. O botão **Recolher à bandeja** mantém a fila em execução. Encerrar o aplicativo suspende a execução até a próxima abertura. Lembretes vencidos voltam à fila quando o Windows e o aplicativo estiverem disponíveis.

Em outro Windows 11 x64, extraia o projeto e execute **Instalar.cmd**. A instalação usa Python 3.12, um ambiente virtual por versão e o catálogo WinGet quando os pré-requisitos estão ausentes. A preparação inicial precisa de internet, espaço para os modelos e um driver de vídeo atualizado. O instalador roda a suíte de testes antes de selecionar a nova versão. **Modelos.cmd** retoma a preparação e a calibração. Os modelos disponíveis para este perfil de hardware e a metodologia de medição estão em [Inferência local](INFERENCIA.md).

## Primeira conversa

O seletor ao lado do campo de mensagem oferece três destinos. **Local** usa o Ollama. **Internet** pesquisa termos no Bing ou lê o texto de uma página HTTPS pública. **Codex online** envia a mensagem atual ao Codex CLI autenticado, com pesquisa web ao vivo e consulta em pasta temporária. O primeiro envio pede autorização. O histórico, os arquivos do projeto e as memórias do J.A.R.V.I.S. ficam fora dessa consulta. O acesso online depende da conexão e, para o Codex, do plano e dos limites da conta.

Para desenvolver, editar arquivos e executar testes em um projeto, abra **Agentes → Abrir projeto no aplicativo Codex** e escolha a pasta. A sessão abre no aplicativo oficial, com os plugins, conectores e permissões disponíveis naquela conta. Para usar o modo integrado em outro computador, instale uma versão do Codex CLI com suporte a busca web, execução efêmera e sandbox, e faça login. [Referência do Codex CLI](https://developers.openai.com/codex/cli/features)

- Em **Conversa**, pergunte algo ou escolha um especialista no painel **Agentes**. Por exemplo, “@DEVELOPER explique este trecho de Python”. O chat aceita o contexto recente e recupera memórias pertinentes.
- Use “Me lembre em 10 minutos de revisar o backup”. Em **Tarefas → Executar**, escolha **Daqui a** para informar minutos ou **Data e hora** para marcar um horário local no calendário. A lista mostra o assunto de cada tarefa e permite buscar por texto ou número e filtrar por estado. Você também pode configurar prioridade, recorrência e cancelamento. A atividade mostra a execução e a bandeja exibe notificações quando a janela está recolhida.
- Registre “/projeto Oficina | aguardando orçamento” e consulte “/projetos”. Use “/feedback prefiro respostas curtas” para ajustar as próximas conversas. Para corrigir ou excluir um registro, abra **Memória**. “/hábitos” resume os tipos de tarefa agendados.
- Em **Ajustes**, autorize o microfone. Depois, em **Conversa**, selecione **Ativar escuta**, diga “Jarvis”, aguarde o indicador e faça a pergunta. Ative **Ler respostas** para a síntese local. Falar a palavra de ativação interrompe a fala em andamento. O botão **Interromper fala** oferece controle manual. O idioma de reconhecimento é selecionado em **Ajustes**.
- Use **Visão** para analisar uma imagem, um documento, a tela ou a webcam. A captura periódica exige autorização e ativação na sessão. PDFs com texto são lidos nas primeiras doze páginas. Documentos de texto são limitados a nove mil caracteres por análise. Para PDFs digitalizados, forneça a imagem da página.

## Rotinas e ações

Em **Ferramentas avançadas → Rotinas**, descreva um objetivo, clique em **Propor etapas**, revise a lista e dê um nome à rotina. Também é possível escrever as etapas diretamente. Salvar registra a definição. **Agendar tarefas da rotina** envia todas as etapas à fila numa única transação. As etapas são tarefas independentes. O resultado de cada uma fica em **Tarefas**.

~~~text
diagnostics
security
reminder Conferir os resultados
~~~

As ações agendáveis são lembretes, inventário de uma pasta em Documentos, diagnóstico, estado do Defender, pesquisa na Wikipédia e backup. A prioridade zero é a mais urgente. A recorrência mínima é de um minuto. A cópia de arquivos em Documentos produz um ZIP com CRC verificado em %LOCALAPPDATA%\JARVIS\Backups. O limite por operação é de 512 MiB e dez mil itens. O ZIP contém os arquivos de origem em seu formato original.

Abrir aplicativos, enviar uma tecla para uma janela, mover o ponteiro, controlar volume e monitores, iniciar jogos Steam, usar o WinGet, mover um arquivo para a Lixeira ou controlar luzes requer permissão para a ferramenta e confirmação da ação. A instalação de um pacote pode depender de autorização adicional do Windows. Os terminais PowerShell e CMD permitem entrada manual. O assistente também oferece comandos e scripts de diagnóstico predefinidos. A inspeção de janelas utiliza UI Automation e depende dos controles publicados por cada aplicativo.

Para luzes do Home Assistant, cadastre o endereço IP local e o token em **Ferramentas avançadas → Integrações**. Fora do loopback é necessário HTTPS com certificado válido para o endereço. Informe a entidade e o estado desejado, por exemplo “light.escritorio ligada”. O dispositivo precisa estar configurado no seu Home Assistant. [API oficial](https://developers.home-assistant.io/docs/api/rest/)

## Dados e permissões

O perfil fica em **%LOCALAPPDATA%\JARVIS\data**. SQLite mantém conversas, preferências, tarefas, histórico e definições de rotina. Texto pessoal, resultados, vetores e token de integração são protegidos por DPAPI para o usuário Windows. Metadados operacionais como horário, tipo e estado da tarefa ficam legíveis. Uma cópia do banco depende da conta Windows e de suas chaves para recuperação. O histórico de auditoria pode ser alterado por quem controla a conta e seus arquivos. [DPAPI da Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)

O modelo devolve texto e planos sujeitos a validação. A interface exige confirmação para comandos interativos e a fila aceita apenas ações cadastradas. Cada tarefa roda em processo separado com o token do usuário e prazo configurável. As tarefas controladas usam um Job Object para encerrar seus processos auxiliares. Aplicativos e terminais abertos explicitamente pelo usuário seguem o ciclo de vida normal do Windows.

**Interrupção de emergência** pausa a fila, interrompe inferências e solicita o encerramento das operações ativas. Uma ação já aceita pelo Windows ou por um dispositivo pode ter produzido efeitos antes da interrupção. A pausa sobrevive à reinicialização. Revogar uma permissão cancela tarefas pendentes daquela categoria. Um backup cuja execução foi interrompida fica para revisão. A interface permite consultar o resultado e agendar uma nova tentativa.

Os modelos Vosk ficam em **%LOCALAPPDATA%\JARVIS\voice**. O perfil vocal opcional usa uma representação numérica protegida por DPAPI. A identificação é experimental e varia com o microfone, a duração da amostra e o ambiente. A decisão de liberar ferramentas continua nas permissões da interface.

## Atualizar, verificar e recuperar

Execute **Instalar.cmd** a partir de uma nova cópia do código para criar uma versão separada e atualizar o atalho estável. **Reverter.cmd** seleciona a versão anterior. Os executáveis e ambientes virtuais ficam em **%LOCALAPPDATA%\JARVIS\releases**. As versões compartilham o perfil.

Na pasta do código, os seguintes comandos PowerShell usam o ambiente virtual da versão instalada.

~~~powershell
$jarvisRoot = Join-Path $env:LOCALAPPDATA 'JARVIS'
$release = (Get-Content -Raw (Join-Path $jarvisRoot 'versions.json') | ConvertFrom-Json).current
$code = Join-Path $jarvisRoot "releases\$release"
$python = Join-Path $code '.venv\Scripts\python.exe'
& $python (Join-Path $code 'maintenance.py') check
& $python (Join-Path $code 'maintenance.py') snapshot
~~~

O comando **snapshot** verifica integridade SQLite e descriptografia, e grava a cópia em **data\snapshots**. Para recuperar, encerre o aplicativo e execute o comando abaixo com o caminho da cópia. O utilitário preserva o estado anterior, inclusive um banco danificado.

~~~powershell
& $python (Join-Path $code 'maintenance.py') restore --from-file 'C:\caminho\jarvis-data-hora.sqlite'
~~~

Para repetir a suíte, entre na pasta da versão com **Push-Location $code**, execute **& $python -m unittest discover -s tests -v** e volte com **Pop-Location**. Se uma dependência tiver falhado, o instalador pode ser repetido. Para reconstruir apenas as dependências em um ambiente Python 3.12 ativo, execute **python -m pip install -r requirements.txt**. Logs de falha de inicialização pelo atalho ficam em **%LOCALAPPDATA%\JARVIS\startup.log**.

## Organização técnica

| Arquivos | Responsabilidade |
| --- | --- |
| main.py, ui.py, advanced_ui.py | Aplicativo PySide6, workers, navegação e revisão de ações |
| core.py, storage.py | Coordenação, busca de memórias, permissões, fila, auditoria e DPAPI |
| intelligence.py, runtime.py | Ollama local, roteamento de especialistas, planejamento, visão e vetores |
| voice.py, prepare_voice.py | Reconhecimento Vosk, palavra de ativação, perfil vocal e síntese do Windows |
| windows_tools.py, amd_sensor.py | Diagnóstico, ferramentas nativas e telemetria de hardware |
| advanced.py, job_worker.py | Despacho em processo separado, ações interativas e integração local |
| document_text.py | Extração de PDF, DOCX e texto |
| bootstrap.py, maintenance.py, tests/ | Instalação, versões, recuperação e testes |

Para acrescentar uma ferramenta, registre seus parâmetros no catálogo, defina o tipo de autorização em core.py, exponha uma ação identificável na interface e teste validação, revogação, cancelamento e resultado no Windows. Telemetria de temperatura depende de um sensor compatível. O painel identifica a origem quando há leitura disponível. O monitoramento evita trabalhos pesados em segundo plano quando o Windows informa apresentação ou jogo em tela cheia.

