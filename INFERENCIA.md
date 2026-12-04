# Inferência local

O J.A.R.V.I.S. envia conversas, imagens e entradas para vetorização a `127.0.0.1:11434`. O cliente usa conexões HTTP diretas para o endereço literal, ignora proxies e rejeita redirecionamentos. Respostas dos especialistas entram na conversa como texto. O módulo de inferência não recebe credenciais nem um interpretador de comandos.

## Modelos e calibração

O instalador prepara Qwen2.5 3B para linguagem, Gemma 3 4B para linguagem e visão e EmbeddingGemma 300M para busca semântica. Os modelos ocupam aproximadamente 6 GB e ficam no repositório local do Ollama. A primeira instalação exige internet. Downloads interrompidos podem ser retomados com `Modelos.cmd`. Consulte os termos de cada modelo nas respectivas páginas. [Qwen2.5](https://ollama.com/library/qwen2.5) · [Gemma 3](https://ollama.com/library/gemma3) · [EmbeddingGemma](https://ollama.com/library/embeddinggemma).

A RX 6750 XT não consta da lista ROCm do Ollama para Windows. O inicializador solicita o backend Vulkan quando inicia seu próprio servidor. Um serviço já aberto conserva as configurações de seu processo. O uso efetivo da GPU depende do driver e é conferido por modelo na API de processos do Ollama. [Suporte a hardware](https://docs.ollama.com/gpu) · [Métricas dos modelos carregados](https://docs.ollama.com/api/ps).

A preparação pede duas gerações limitadas a 40 tokens por modelo e por configuração, primeiro com seleção automática de dispositivo e depois com CPU solicitada. O perfil registra tokens por segundo, VRAM alocada e erros por tentativa. O chat adota a combinação de maior velocidade mediana observada. Essa medição estima velocidade de geração e não avalia a qualidade semântica. É possível recalibrar com `python intelligence.py benchmark` após trocar driver ou GPU. O perfil padrão fica em `%LOCALAPPDATA%\JARVIS\data\inference-profile.json`. Um erro de execução associado a GPU, memória ou carregador aciona uma tentativa com CPU.

O modo econômico reduz o contexto e a saída, limita as threads de CPU e solicita a liberação do modelo depois da resposta. O modo desempenho conserva o modelo carregado por até dez minutos. O horário de liberação depende do serviço. Imagens são transmitidas sob demanda ao Gemma 3. O vetor para cada memória é gerado pelo EmbeddingGemma. [Chat e métricas](https://docs.ollama.com/api/chat) · [Embeddings](https://docs.ollama.com/api/embed).

## Coordenação e pesquisa

O roteador seleciona até dois especialistas por termos da solicitação. No modo econômico, consulta apenas o primeiro. Quando há dois, o segundo recebe somente o pedido atual e produz um parecer curto. O primeiro recebe esse parecer, até seis mensagens recentes e até cinco memórias pertinentes e produz a resposta. Os papéis são perfis do mesmo modelo. O desenho limita o custo e o compartilhamento de dados entre agentes.

A pesquisa envia apenas os termos da consulta à API da Wikipédia em português ou inglês e retorna até cinco títulos, trechos e links. Abrir a fonte permite verificar o contexto. Os trechos seguem para a interface como dados. [API de pesquisa MediaWiki](https://www.mediawiki.org/wiki/API:Search).

## Contrato do módulo

`Intelligence(data_dir)` é síncrona. Execute operações de rede fora da thread gráfica. Compartilhe a instância entre tarefas de inferência do mesmo processo para serializar o uso dos modelos.

| Método | Resultado |
| --- | --- |
| `chat(prompt, history=(), memories=(), agent="AUTO", mode="balanced")` | Resposta textual. O histórico recebe dicionários com `role` e `content`. |
| `vision(image_bytes, prompt)` | Descrição local de uma imagem codificada em PNG ou JPEG. |
| `plan_steps(objective, mode="balanced")` | Etapas para revisão, geradas sob esquema JSON e validadas contra o catálogo fechado. |
| `embed(texts)` | Um vetor por entrada, na ordem enviada. |
| `research(query, language="pt")` | Lista de dicionários com `title`, `summary` e `url`. |
| `status()` | Disponibilidade do servidor, modelos instalados/carregados e último perfil. |
| `benchmark()` | Perfil medido e salvo atomicamente. |
| `prepare()` | Download pelo Ollama e calibração. |
| `interrupt()` | Interrompe os sockets de inferência ativos e invalida aguardantes da instância atual. |

Os erros de serviço geram `ModelError`; entradas inválidas geram `ValueError`. A seleção automática de modelos ocorre entre os candidatos preparados pelo instalador.
