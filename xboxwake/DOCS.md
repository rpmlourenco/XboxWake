# XboxWake · configuração e remoção

## Antes de instalar

Esta versão ainda não foi instalada no HAOS. Testes locais não substituem a aceitação no rádio real. Requer:

- Home Assistant OS aarch64 ou amd64 e um broker MQTT disponibilizado pelo Supervisor.
- Um recetor USB Xbox **dedicado** `045e:02fe`, com driver nativo `mt76x2u`. O recetor do PC permanece no PC.
- Wake-on-LAN já funcional no PC, com alimentação standby e rede Ethernet adequadas.
- Botões de shutdown/sleep/hibernate de um agente que fiquem `unavailable` quando o PC está desligado.

Adicionar `https://github.com/rpmlourenco/XboxWake` aos repositórios de add-ons e instalar XboxWake quando o deploy for autorizado. Um repositório GitHub privado não é diretamente instalável pelo Supervisor sem acesso autenticado: nessa fase será necessário decidir entre publicar o repositório ou fornecer uma cópia local de forma autorizada. Nesta fase não foi feito deploy.

O add-on pede `host_network`, `NET_ADMIN` para a interface de monitorização e `NET_RAW` para captura. `homeassistant_api` é usado exclusivamente com GET para consultar configuração e estados; não existem chamadas a serviços. A permissão concedida pelo Supervisor é mais ampla do que essas leituras, mas o código não a usa para escrita. Não precisa de acesso bruto USB, Docker, módulos de kernel, D-Bus ou pastas do HA. Não desativar proteções automaticamente; qualquer incompatibilidade de permissões deverá ser investigada no teste real.

## Configuração guiada

1. Abre **Configuração** do add-on.
2. Em **Os teus computadores**, adiciona um ID estável (por exemplo `gamersff`), nome, MAC **Ethernet**, lista de botões de disponibilidade, broadcast e porta UDP (normalmente 9).
3. Em **Os teus comandos**, adiciona nome, MAC **Xbox Wireless**, ID do computador e ativa o comando.
4. Deixa o recetor em `auto` se existir apenas um recetor suportado. Se existirem vários, indica o MAC do recetor ligado ao HA, nunca o MAC do comando nem o MAC Ethernet do PC.
5. Usa o canal validado. Para a prova do GamerSFF: **165, 20 MHz**. O add-on não altera o domínio regulatório nem tenta contornar canais proibidos pelo driver.
6. Guarda e reinicia apenas o add-on para aplicar alterações.

O exemplo completo está em `examples/gamersff-options.json` no repositório. O MAC Ethernet `10:7c:61:1f:c5:97` foi obtido por leitura do dispositivo Wake-on-LAN existente. Os três botões são `button.gamersff_satellite_shutdown`, `button.gamersff_satellite_sleep` e `button.gamersff_satellite_hibernate`.

Os valores iniciais do add-on não incluem dispositivos pessoais: é necessário adicionar os teus computadores e comandos. Sem comandos ativos, não há captura nem disparos.

### Regra de disponibilidade

O estado dos botões **não é um booleano de energia**. Se qualquer botão existir com estado diferente de `unavailable`, o PC é considerado disponível e o disparo é bloqueado. `unknown` também bloqueia de forma conservadora. Apenas a indisponibilidade de **todos** os botões permite enviar o pacote. Entidade em falta, resposta inválida, falha HTTP ou HA fora de `RUNNING` bloqueiam o envio.

É uma indicação baseada na disponibilidade do agente. Se o agente parar com o PC ainda ligado, os seus botões poderão ficar indisponíveis; nesse caso pode ser enviado um Magic Packet redundante. Não existe forma de provar a energia física do PC apenas por estes botões. Não há shutdown automático.

### Vários comandos

Adiciona uma linha por MAC e associa ao ID do computador. Vários comandos podem apontar para o mesmo PC: o intervalo mínimo de ativação também é aplicado ao destino, evitando um pacote por comando durante o arranque. Todos os comandos são escutados no mesmo canal; comandos em canais diferentes exigem outro recetor/instância ou uma evolução futura.

A descoberta inicial de novos MACs não é automática: este add-on não captura tráfego de vizinhos nem adivinha a identidade de um comando. Usa um MAC confirmado durante um procedimento de diagnóstico autorizado.

## Diagnóstico no Home Assistant

MQTT Discovery cria um dispositivo XboxWake com:

- **Receiver:** conectividade do recetor/captura.
- Um evento de tentativa e um resultado de diagnóstico por comando.
- **Prepare uninstall:** bloqueia novos disparos e remove as configurações Discovery e mensagens retidas.

Os resultados incluem `wake_sent`, `pc_available`, `cooldown`, `ha_not_ready`, `status_unknown`, `check_or_send_failed` e `cancelled`. O evento significa uma tentativa de reconexão detetada; não prova o estado permanente do comando nem o sucesso do arranque do Windows.

Apenas as configurações Discovery e o último diagnóstico são retidos. Os eventos de tentativa e os comandos de preparação não são retidos. Uma reconexão MQTT nunca repete um Wake-on-LAN: a decisão e o pacote UDP existem apenas no caminho de uma nova deteção rádio.

## Desinstalar sem deixar configuração ativa

**Mantém o Home Assistant e o broker MQTT ligados durante estes passos.**

1. Carrega em **Prepare uninstall** no dispositivo XboxWake, ou desativa **Ativar XboxWake**, guarda e reinicia o add-on.
2. Confirma no registo `MQTT cleanup confirmed. Discovery and retained telemetry removed.`. Confirma também que o dispositivo e entidades XboxWake desapareceram do Home Assistant. Se não desaparecerem, não avances para a remoção: resolve a ligação MQTT/HA e repete.
3. Para o add-on. A paragem normal volta a executar a limpeza e restaura o estado original do recetor.
4. Desinstala no Supervisor. O armazenamento privado `/data` é eliminado pelo Supervisor. Retira também este repositório da loja se já não o quiseres listado.

Não há automação externa, ficheiro em `/config`, perfil de rede ou driver para remover. O recetor volta ao estado de link anterior e a interface virtual `xboxwake0` é eliminada. Para o modo de preparação, o marcador privado impede a reativação acidental após reinício.

**Limites:** não existe callback garantido após desinstalação forçada. Se o processo for morto abruptamente ou HA/MQTT estiverem desligados, podem persistir entidades/registos MQTT ou a interface temporária. Volta a iniciar a mesma instalação e para-a normalmente antes de desinstalar. O diário privado recupera a interface após interrupções. Se o armazenamento privado já tiver sido eliminado, a identidade/manifesto de limpeza perde-se; a remoção dos tópicos e entidades restantes passa a ser manual. A remoção normal não apaga histórico do Recorder, logs nem backups feitos anteriormente.

Para voltar a usar após **Prepare uninstall**: guarda `Ativar XboxWake=false`, inicia uma vez, depois guarda `true` e reinicia. Isto apaga o marcador de preparação de forma explícita.

## Aceitação no hardware (pendente)

- PC ligado: ligar o comando não envia Wake-on-LAN.
- PC desligado: uma tentativa envia um único pacote; retransmissões não repetem.
- Confirmar ligação automática do comando depois do boot. Se o comando desistir antes do Windows arrancar, pode ser necessário premir novamente.
- Validar MAC/canal após troca de pilhas, reboot e reinserção dos recetores.
- Validar remoção/reinserção USB, paragem normal e recuperação após kill do contentor de teste.
- Medir CPU/RSS em repouso e com tráfego ambiente, no Raspberry Pi alvo.
- Com HA e MQTT online, preparar remoção e confirmar ausência do dispositivo, entidades, mensagens retidas e interface temporária.

## Referências

- [Configuração de apps](https://contributors.home-assistant.io/apps/reference/configuration/)
- [Opções e traduções](https://contributors.home-assistant.io/apps/guides/options/)
- [MQTT Discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery)
- [MQTT Event](https://www.home-assistant.io/integrations/event.mqtt/)
