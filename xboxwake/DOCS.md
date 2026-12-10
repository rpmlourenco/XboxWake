# XboxWake · configuração e remoção

## Requisitos

- Home Assistant OS aarch64 ou amd64.
- Recetor USB Xbox dedicado `045e:02fe`, driver nativo `mt76x2u`. O recetor do PC permanece no PC.
- Wake-on-LAN funcional no PC, com alimentação standby e rede Ethernet adequadas.
- Canal Xbox Wireless confirmado. O endereço do comando pode ser descoberto pelo assistente; o endereço Bluetooth não serve.

Não necessita de MQTT, token HA fornecido pelo utilizador, comandos de shutdown/sleep, scripts nem automações. A interface usa a sessão ingress do Home Assistant e o token interno do Supervisor apenas para consultar/gravar as opções do próprio add-on e obter a porta ingress. Não pede acesso à API do Core nem permissões gerais da API do Supervisor. O add-on pede apenas `host_network`, `NET_ADMIN` para a interface de monitorização e `NET_RAW` para captura. Não monta `/config`, não altera perfis de rede, não instala drivers nem usa Docker/D-Bus/serviços HA.

## Configurar

1. Adiciona `https://github.com/rpmlourenco/XboxWake` à loja e instala XboxWake.
2. Inicia e abre **Interface web**. A sessão é autenticada pelo Home Assistant; não existe uma interface pública na LAN.
3. Em **Computadores**, escolhe **Adicionar computador**: nome e MAC Ethernet. Broadcast e porta estão nas opções avançadas, normalmente `255.255.255.255` e `9`. O ID é criado automaticamente.
4. Escolhe **Adicionar comando** e o computador que este deve acordar.
5. Mantém o comando desligado e o PC desligado/em sleep. Inicia a descoberta, espera que a interface peça e liga o comando pelo botão Xbox. Não primes o botão de emparelhamento.
6. Seleciona o sinal encontrado. O assistente pede para desligar o comando, aguardar silêncio e voltar a ligá-lo. Isto confirma o mesmo endereço numa segunda ligação.
7. Dá um nome e guarda. O comando só pode enviar WOL depois desta confirmação e gravação.

O assistente remove da lista os endereços já presentes nos primeiros 3 segundos. A procura inicial dura até 42 segundos e a sessão completa até 120 segundos; podes cancelar em qualquer momento. Até 16 candidatos são apresentados. Tráfego semelhante pode pertencer a outros dispositivos: a confirmação desligar/ligar reduz enganos, mas não é uma identificação autenticada da marca/modelo.

A descoberta usa **apenas o canal configurado**, sem varrimento de canais. No GamerSFF foi validado **165, 20 MHz**, recetor `045e:02fe` com `mt76x2u`. Em **Definições**, `auto` seleciona um único recetor suportado; se existirem vários, indica o MAC do recetor dedicado. Não altera o domínio regulatório nem contorna canais proibidos. O emparelhamento existente com o PC mantém-se.

Podes editar nomes, trocar o computador associado, pausar ou remover comandos. Um computador com comandos associados só pode ser removido depois de os moveres/removeres. As alterações da interface são persistidas nas opções privadas do add-on e aplicadas sem reinício. Alterações na configuração nativa do Supervisor exigem guardar e reiniciar apenas XboxWake. Essa configuração permite também introduzir manualmente um MAC já confirmado; exemplo em `examples/gamersff-options.json`.

Sem comandos ativos ou com **Ativar XboxWake** desativado, fica em pausa, sem captura nem disparos. A interface continua disponível para configurar e iniciar uma descoberta quando ativado. Comandos já registados continuam a funcionar durante a descoberta.

## Regra de ativação

Cada nova tentativa reconhecida envia um Magic Packet, mesmo com o PC ligado. Não consulta disponibilidade dos botões do agente nem espera 90 segundos após o envio anterior.

O primeiro pedido do comando envia WOL imediatamente. Os pedidos seguintes podem voltar a enviar após `minimum_wol_interval_seconds` (1 s por defeito). Os pedidos típicos separados por cerca de 3,4 s deixam de ser suprimidos. Os pacotes muito próximos são agrupados sem adiar o próximo envio elegível. Não precisa de 12 s de silêncio, não acrescenta timers nem envia após o comando deixar de transmitir. Vários comandos podem apontar para o mesmo PC. Todos são escutados no mesmo canal; canais diferentes exigem uma evolução futura ou outro recetor/instância.

A descoberta é iniciada explicitamente na interface; não regista endereços em segundo plano, não altera emparelhamentos nem faz shutdown.

## Logs com data e hora

A interface mostra as últimas 32 atividades em memória, com data e hora. Para o histórico de execução, abre o separador **Log** do add-on. Cada linha contém data, hora e offset UTC do fuso configurado no Home Assistant, incluindo horário de verão. A imagem inclui tzdata e usa `TZ` fornecido pelo Supervisor. Sem TZ, usa o fuso do contentor (UTC por defeito).

Exemplo de formato:

```text
2026-12-10T21:40:15+0100 INFO Comando Xbox → gamersff: wake_sent
```

`wake_sent` confirma o envio UDP local, não a receção pela placa de rede nem o arranque do Windows. `send_failed` indica falha de envio e `cancelled` um cancelamento durante paragem. Se faltarem deteções, verifica o estado do recetor e o canal. Retransmissões suprimidas não enchem os logs.

Os logs são encaminhados para stdout/stderr e geridos pelo Supervisor. Não são criados ficheiros de log no HA nem serviços de logging adicionais. Em nível warning/error, as linhas informativas de tentativas ficam ocultas; usa **Info** para analisar o funcionamento.

## Migrar de 0.2.1

A atualização preserva computadores, comandos e o intervalo WOL de 1 segundo. Abre a nova interface depois de iniciar. Não cria entidades ou automações no HA. O armazenamento de atividade/descoberta é apenas temporário, em memória.

## Migrar de 0.2.0

Ao atualizar, remove `silence_seconds` das opções guardadas. O novo campo é `minimum_wol_interval_seconds`, por defeito 1. O runtime ignora o campo antigo para não repor o bloqueio de 12 segundos. Guarda e reinicia apenas o add-on.

## Migrar de 0.1.0 (MQTT)

1. Mantém HA e broker online e para a versão antiga normalmente.
2. Confirma `MQTT cleanup confirmed. Discovery and retained telemetry removed.` e a remoção do dispositivo/entidades MQTT XboxWake. A entidade de atualização do Supervisor permanece enquanto o add-on estiver instalado.
3. Atualiza para 0.2.0. Remove `cooldown_seconds` e `availability_entities` das opções guardadas; o exemplo e formulário novos já não têm estes campos. O runtime ignora esses campos antigos durante a transição.
4. Inicia o add-on e confirma a versão e `autonomous mode, no MQTT` no log.

Não remover o broker antes do passo de limpeza se outras integrações o utilizam. Este procedimento limpa apenas os tópicos XboxWake. Os pequenos ficheiros de identidade/manifesto deixados dentro do armazenamento privado da versão antiga não são usados pela nova versão e desaparecem ao desinstalar a aplicação. Não se elimina automaticamente o manifesto antes de confirmar a limpeza.

## Desinstalar

1. Para o add-on no Supervisor.
2. Confirma no log `Stopped; no receiver recovery pending`.
3. Desinstala no Supervisor. O armazenamento privado é removido com a aplicação.
4. Remove o repositório da loja se já não o quiseres listado.

A interface temporária `xboxwake0` é eliminada e o estado de link anterior do recetor dedicado é restaurado. Não existem entidades MQTT, ficheiros em `/config`, perfis de rede, drivers ou automações a remover nesta versão. A entidade de atualização do próprio add-on é gerida pelo Supervisor e deve desaparecer após desinstalar.

Após kill abrupto, volta a iniciar e para normalmente antes de desinstalar, para permitir a recuperação pelo diário privado. Se o recetor foi retirado, volta a ligá-lo primeiro. Logs históricos e backups anteriores ficam fora desta limpeza.

## Aceitação física

- Validar shutdown, sleep e nova tentativa com PC já ligado.
- Confirmar ligação automática do comando depois do boot; se desistir antes do Windows arrancar, pode ser necessário premir novamente.
- Verificar persistência de MAC/canal, hotplug e recuperação da interface.
- Medir CPU/memória no Raspberry Pi e confirmar a desinstalação completa.
