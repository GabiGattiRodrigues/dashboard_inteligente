# Playbook do Boris — CX e Atendimento

Cada bloco `##` é um trecho que o Boris pode recuperar. Nada de número de
resultado aqui: o número é sempre do motor.

## Contato subindo | Contacts rising
- id: cx-contato-subindo
- metricas: contatos, taxa_contato
- quando: piora
- dimensoes: motivo, regiao
- tipo: playbook

### pt
Compara a taxa de contato antes de reforçar a equipe. Se só o volume subiu, é
venda e a resposta é escala; se a taxa subiu, tem causa para tirar. Leva o
motivo que mais cresceu para a área dona, com exemplos de conversa.

### en
Compare the contact rate before adding staff. If only volume rose, it's sales
and the answer is staffing; if the rate rose, there's a cause to remove. Take
the fastest-growing reason to the team that owns it, with sample conversations.

## Resolução caindo | Resolution falling
- id: cx-resolucao
- metricas: resolvido, transferencia
- quando: piora
- dimensoes: canal, motivo
- tipo: playbook

### pt
Lê os contatos de quem voltou, e não os primeiros: é ali que aparece o que
faltou. Se quem volta foi transferido, o problema é autonomia de quem atende;
se não foi, costuma ser resposta pronta que não responde.

### en
Read the contacts of people who came back, not the first ones: that's where
the missing piece shows. If they had been transferred, the problem is how much
agents can decide; if not, it's usually a canned reply that doesn't answer.

## Satisfação caindo | Satisfaction falling
- id: cx-csat
- metricas: csat
- quando: piora
- dimensoes: canal, motivo
- tipo: playbook

### pt
Confere a resolução no mesmo recorte antes de falar em tom de voz. Nota baixa
com problema resolvido é jeito de atender; nota baixa sem resolver é processo,
e treinamento não conserta.

### en
Check resolution on the same slice before talking about tone. A low score with
the problem solved is about how we treat people; a low score without solving
is process, and training won't fix it.

## Fila demorando | Queue slowing down
- id: cx-fila
- metricas: tempo_resposta, sla, tma
- quando: piora
- dimensoes: canal, turno
- tipo: playbook

### pt
Abre por canal e turno e compara a chegada com a escala do mesmo turno. Mexer
na escala resolve mais rápido do que contratar. Não aperta o tempo de
atendimento para salvar a fila: atendimento curto demais volta amanhã.

### en
Split by channel and shift and compare arrivals with that shift's staffing.
Moving the schedule works faster than hiring. Don't squeeze handle time to
save the queue: a contact cut short comes back tomorrow.

## Resolução subindo | Resolution rising
- id: cx-resolucao-subiu
- metricas: resolvido, csat, sla
- quando: melhora
- dimensoes: canal, motivo
- tipo: playbook

### pt
Registra o que mudou no canal que puxou e testa em outro canal antes de virar
padrão. Melhora em um motivo só costuma ser causa removida, e aí vale agradecer
a área que removeu.

### en
Write down what changed in the channel that led it and test it in another
channel before making it standard. An improvement in a single reason is usually
a cause removed, and the team that removed it deserves the credit.
