# Instalação, atualização e diagnóstico no Windows

Extraia o pacote em uma pasta local e abra **Instalar.cmd**. A instalação usa Python 3.12 x64, cria um ambiente virtual exclusivo da versão, instala as dependências e executa os testes. O WinGet instala Python ou Ollama caso sejam necessários. A primeira preparação exige acesso à internet para obter pacotes e modelos. Os componentes ficam no perfil do usuário. Inicie pelo atalho **J.A.R.V.I.S.** do menu Iniciar ou por **Iniciar.cmd**.

A preparação baixa os modelos pt/en e de identificação de locutor, verifica os pesos do Ollama e mede a velocidade de geração na máquina. O aplicativo e o acesso aos dados locais continuam disponíveis se uma etapa de download falhar. **Modelos.cmd** repete a preparação. O serviço usa o endereço de loopback `127.0.0.1:11434`; quando precisa iniciá-lo, o lançador solicita Vulkan e desativa as funções de nuvem no processo.

## Atualizar e reverter

Encerre o aplicativo na bandeja. Extraia uma nova distribuição de confiança em outra pasta e execute seu **Instalar.cmd**. A troca da versão ativa ocorre após testes bem-sucedidos. Cada versão possui seu próprio Python virtual. **Reverter.cmd** alterna para a versão anterior instalada. A reversão afeta o código e suas dependências. A base do usuário é compartilhada pelas versões. Faça um snapshot antes de atualizar, especialmente quando houver alteração de esquema.

No PowerShell, estes comandos selecionam a versão instalada e administram a base local. Substitua o último caminho pela cópia que deseja restaurar e feche o aplicativo antes da restauração.

```powershell
$appRoot = Join-Path $env:LOCALAPPDATA 'JARVIS'
$state = Get-Content (Join-Path $appRoot 'versions.json') -Raw | ConvertFrom-Json
$release = Join-Path $appRoot ("releases\" + $state.current)
$python = Join-Path $release '.venv\Scripts\python.exe'
& $python (Join-Path $release 'maintenance.py') check
& $python (Join-Path $release 'maintenance.py') snapshot
& $python (Join-Path $release 'maintenance.py') restore --from-file 'C:\caminho\snapshot.sqlite'
```

Para instalar somente o software e preparar os modelos depois, execute `.\python312.cmd install --skip-models` na pasta do pacote, com Python 3.12 x64 já instalado. A opção `--no-shortcut` omite o atalho do menu Iniciar. A instalação imprime as falhas de dependências, de testes ou de preparação. Um erro ao abrir a janela a partir do atalho também gera `%LOCALAPPDATA%\JARVIS\startup.log`.

## Ferramentas do Windows

| Recurso | Operação |
|---|---|
| Diagnóstico | Consulta CPU, RAM, espaço em disco e adaptadores de vídeo por APIs locais. |
| Segurança | Lê a situação e a atualização do Microsoft Defender. Restrições de acesso do Windows aparecem como erros de consulta. |
| GPU e temperatura | Consulta os contadores de utilização de motores do WDDM. A temperatura é da CPU quando o LibreHardwareMonitor expõe um sensor compatível ou da borda da GPU AMD via driver ADL. A origem aparece na interface. |
| Backup | Recebe um caminho relativo a Documentos, cria um ZIP em `%LOCALAPPDATA%\JARVIS\Backups` e verifica sua integridade antes de publicá-lo. Limites de 512 MiB e 10 mil itens por operação. A cópia usa a proteção de acesso da conta Windows e não cifra o conteúdo do ZIP. |
| Arquivos | Lista até 200 nomes e cria subpastas em Documentos. Recusa junções e caminhos de dispositivo. |
| Aplicativos | Solicita a abertura de Calculadora, Bloco de Notas, Explorador ou Configurações usando nomes predefinidos. |
| Áudio | Define e consulta o volume do dispositivo de saída padrão pela API de áudio do Windows. |

A rotina de temperatura usa a estrutura de métricas documentada no [AMD Display Library SDK](https://github.com/GPUOpen-LibrariesAndSDKs/display-library/blob/master/include/adl_structures.h) e o [sensor de borda em graus Celsius](https://github.com/GPUOpen-LibrariesAndSDKs/display-library/blob/master/include/adl_defines.h).
