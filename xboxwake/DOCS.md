# XboxWake · configuração e remoção

## Requisitos

- Home Assistant OS aarch64 ou amd64.
- Recetor USB Xbox dedicado `045e:02fe`, driver nativo `mt76x2u`. O recetor do PC permanece no PC.
- Wake-on-LAN funcional no PC, com alimentação standby e rede Ethernet adequadas.
- MAC Xbox Wireless do comando e canal confirmados. O endereço Bluetooth não serve.

Não necessita de MQTT, token HA, comandos de shutdown/sleep, scripts nem automações. O add-on pede apenas `host_network`, `NET_ADMIN` para a interface de monitorização e `NET_RAW` para captura. Não monta `/config`, não altera perfis de rede, não instala drivers nem usa Docker/D-Bus/serviços HA.

## Configurar

1. Adiciona `https://github.com/rpmlourenco/XboxWake` à loja e instala XboxWake.
2. Em **Os teus computadores**, adiciona ID (ex.: `gamersff`), nome, MAC Ethernet, broadcast e porta UDP (normalmente 9).
3. Em **Os teus comandos**, adiciona nome, MAC Xbox Wireless, ID do computador e ativa o comando.
4. Recetor `auto` seleciona um único recetor suportado; se existirem vários, indica o MAC do recetor dedicado ligado ao HA.
5. Usa o canal confirmado. No GamerSFF foi validado **165, 20 MHz**. Não altera o domínio regulatório nem contorna canais proibidos.
6. Guarda e reinicia apenas este add-on.

O exemplo completo está em `examples/gamersff-options.json`. O MAC Ethernet GamerSFF foi lido do dispositivo Wake-on-LAN existente e o MAC do comando foi confirmado na prova de conceito.

Sem comandos ativos ou com **Ativar XboxWake** desativado, fica em pausa, sem captura nem disparos. Para aplicar alterações, guarda e reinicia o add-on.

## Regra de ativação

Cada nova tentativa reconhecida envia um Magic Packet, mesmo com o PC ligado. Não consulta disponibilidade dos botões do agente nem espera 90 segundos após o envio anterior.

O primeiro pedido do comando envia WOL imediatamente. Os pedidos seguintes podem voltar a enviar após `minimum_wol_interval_seconds` (1 s por defeito). Os pedidos típicos separados por cerca de 3,4 s deixam de ser suprimidos. Os pacotes muito próximos são agrupados sem adiar o próximo envio elegível. Não precisa de 12 s de silêncio, não acrescenta timers nem envia após o comando deixar de transmitir. Vários comandos podem apontar para o mesmo PC. Todos são escutados no mesmo canal; canais diferentes exigem uma evolução futura ou outro recetor/instância.

Não descobre automaticamente novos MACs, não altera emparelhamentos nem faz shutdown.

## Logs com data e hora

Abre o separador **Log** do add-on. Cada linha contém data, hora e offset UTC do fuso configurado no Home Assistant, incluindo horário de verão. A imagem inclui tzdata e usa `TZ` fornecido pelo Supervisor. Sem TZ, usa o fuso do contentor (UTC por defeito).

Exemplo de formato:

```text
2026-12-10T21:40:15+0100 INFO Comando Xbox → gamersff: wake_sent
```

`wake_sent` confirma o envio UDP local, não a receção pela placa de rede nem o arranque do Windows. `send_failed` indica falha de envio e `cancelled` um cancelamento durante paragem. Se faltarem deteções, verifica o estado do recetor e o canal. Retransmissões suprimidas não enchem os logs.

Os logs são encaminhados para stdout/stderr e geridos pelo Supervisor. Não são criados ficheiros de log no HA nem serviços de logging adicionais. Em nível warning/error, as linhas informativas de tentativas ficam ocultas; usa **Info** para analisar o funcionamento.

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
