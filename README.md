# Riberball — Planejamento semanal e programação por turno

Otimização de produção em dois níveis hierárquicos, com interface web:

1. **Plano semanal** (MILP) — decide, por balão (`MODELO-TIPO`) e máquina, quanto produzir em cada
   semana, arbitrando entre **carteira firme** e **previsão de demanda**, com custo financeiro real
   (setup, estocagem, faltas).
2. **Programação por turno** (MILP) — recebe do semanal apenas a **meta de estoque de fim de semana**
   e decide, com **sequenciamento embutido**, o que cada máquina produz em cada turno e em que ordem,
   respeitando lote mínimo, troca de forma na fronteira de turno e troca de cor dentro do turno.

Não há etapa heurística de sequenciamento a posteriori: a sequência é decidida dentro do modelo do
nível 2.

## Estrutura

```
optimization/
    weekly_model.py  — MILP semanal (CLSP em máquinas paralelas não relacionadas)
    daily_model.py   — MILP por turno (GLSP: microperíodos = posições dentro do turno)
    planner.py       — orquestra as duas etapas
    monolithic_model.py — MILP monolítico do horizonte inteiro, técnicas de resolução e avaliação comum
    solver.py        — resolve o problema PuLP com HiGHS ou OR-Tools (SCIP); travas lexicográficas, relax-and-fix e cascata
processing/
    database.py   — esquema e conexão do banco SQLite (database/riberball.sqlite)
    data.py       — leitura do Excel e do banco para o dict de instância
    uploads.py    — upload do Excel: diferenças contra o cadastro, aprovação de conflitos, fotografias
    settings.py   — parâmetros de execução, gravados no banco
    history.py    — registro das execuções (semanal + diário no mesmo run_id), gravado no banco
backend/
    app.py               — FastAPI; rotas finas, lógica nos módulos acima
    config.py            — variáveis de ambiente (backend/.env)
    lifecycle.py         — registro/heartbeat no Worker + start/stop do túnel
    registration_client.py — chamadas HTTP para /internal/backend/* no Worker
    tunnel.py            — sobe/derruba o Quick Tunnel e extrai a URL pública
frontend/
    app/    — dashboard React + Vite + TypeScript; ambientes main e dev em src/environment.ts
    worker/ — Cloudflare Worker (serve o app, proxy /api/*, lock de conexão única); env dev no wrangler.jsonc
database/
    riberball.sqlite — cadastro mestre, fotografias, uploads e histórico (criado no primeiro uso, fora do git)
data/
    instance_*.xlsx           — instâncias sintéticas (ver abas abaixo)
    input_asis_ajustado.xlsx  — dado real da operação no contrato semanal
    brutos/input_asis.xlsx    — dado real da operação, mensal, fora do contrato
    brutos/legado/            — extrações originais da operação
    arquivo_mensal/           — instâncias da versão mensal, anterior ao contrato semanal
tests/
    test_models.py — bateria de validação dos dois modelos
scripts/
    instance_generator.py — gera as instâncias sintéticas
    input_adjuster.py     — converte brutos/input_asis.xlsx para input_asis_ajustado.xlsx
    evaluate_hierarchical_runs.py — estágios do monolítico para a solução de uma rodada hierárquica
run.py                — execução standalone das duas etapas
dissertacao/
    ModelagemAlgebrica.tex — texto da dissertação
    apresentacao.tex       — slides (Beamer)
    referencias.bib        — bibliografia dos dois documentos
    figuras/               — imagens usadas nos documentos
    guias/                 — guias de escrita e de slides, plano da dissertação
referencias/
    camargo2014.pdf — artigo de referência
    ltp/            — formulações LTPlabs (semanal, diário, sequenciamento)
docs/
    reunioes/ — anotações de reuniões
```

## Arquivo de entrada (Excel)

| Aba | Cabeçalho | Conteúdo |
|-----|-----------|----------|
| `Produtividade` | linha 2 | `MODELO`, `TIPO`, colunas por máquina (kg/h) |
| `Demanda` | linha 2 | `MODELO`, `TIPO`, uma coluna por **semana** (`AAAA-MM-DD`, segunda-feira); demanda **total** |
| `Estoque` | linha 2 | `MODELO`, `TIPO`, coluna única com o saldo antes do horizonte |
| `Custos` | linha 1 | `MODELO`, `TIPO`, `CUSTO_UNITARIO`, `PRECO_VENDA` |
| `Disponibilidade de maquinas` | linha 1 | `DATA` (semana), colunas por máquina; célula = fração [0, 1] |
| `Pedidos` | linha 1 | `PEDIDO_ID`, `CLIENTE`, `DATA_EMISSAO`, `DATA_VENCIMENTO` |
| `Itens_Pedido` | linha 1 | `PEDIDO_ID`, `MODELO`, `TIPO`, `COR`, `QUANTIDADE` |
| `Estoque_Cor` | linha 1 | `MODELO`, `TIPO`, `COR`, `ESTOQUE_INICIAL` |
| `De_Para_Cores` | linha 1 | matriz COR × COR: célula = horas de setup; vazia = limpeza completa, vale o maior tempo registrado na matriz |
| `De_Para_Formas` | linha 1 | matriz `MODELO-TIPO` × `MODELO-TIPO`: horas de setup de forma; diagonal = 0; vazia = maior tempo registrado na matriz |
| `Lote_Minimo` | linha 1 | `MODELO`, `TIPO`, `LOTE_MINIMO_KG` |

Abas opcionais:

| Aba | Cabeçalho | Conteúdo | Sem a aba |
|-----|-----------|----------|-----------|
| `Maquinas` | linha 1 | `MAQUINA`, `ATIVA` (`SIM`/`NAO`), `CUSTO_SETUP_HORA` (R$/h), `DUAS_CORES` (`SIM`/`NAO`, opcional) | máquinas da `Produtividade`, ativas, R$ 250/h, uma cor |
| `MTS_MTO` | linha 1 | `MODELO`, `TIPO`, `COR`, `CLASSE` (`MTS`/`MTO`); `COR` vazia = padrão do balão | todo SKU MTS |
| `Mix_Cores` | linha 1 | `MODELO`, `TIPO`, `COR`, `PARTICIPACAO` (soma 1 por balão) | mix da carteira; sem carteira, uniforme |
| `MAPE` | linha 1 | `MODELO`, `TIPO`, `MAPE` (%) | 0 |
| `Forma_Inicial` | linha 1 | `MAQUINA`, `MODELO`, `TIPO`, `COR` (opcional; cor montada no início do horizonte, do mesmo balão), `COR_LADO_2` (opcional; cor do segundo tanque da máquina de duas cores) | forma desconhecida: a primeira troca custa o maior tempo da `De_Para_Formas`; sem `COR`, o primeiro setup de cor custa o maior tempo da `De_Para_Cores` |
| `Previsao_Manual` | linha 2 | mesmo formato de `Demanda`; célula preenchida sobrepõe a previsão estatística | só a estatística |

Um pedido pode conter itens de balões e cores diferentes; a data de vencimento é do **pedido**.
A carteira é a parcela já confirmada da demanda total: o modelo usa **previsão líquida**
(`demanda total − carteira`), sem dupla contagem.

### Cadastro mestre e fotografias (SQLite)

A interface não lê arquivos de `data/`: o usuário sobe o Excel e o backend grava no banco
`database/riberball.sqlite`. O caminho pode ser trocado pela variável `DATABASE_PATH`.

As abas se dividem em dois grupos:

| Grupo | Abas | Tratamento |
|---|---|---|
| Cadastro mestre | `Produtividade`, `Custos`, `Lote_Minimo`, `MTS_MTO`, `Maquinas`, `De_Para_Formas`, `De_Para_Cores`, `Disponibilidade de maquinas` | comparado com o banco; registros novos entram direto, alterações e remoções são conflitos que o usuário aprova ou rejeita |
| Fotografia de planejamento | `Demanda`, `Previsao_Manual`, `MAPE`, `Mix_Cores`, `Pedidos`, `Itens_Pedido`, `Estoque`, `Estoque_Cor`, `Forma_Inicial` | gravada como uma nova fotografia datada, que passa a ser a ativa |

Regras da comparação:

- Aba ausente não altera o cadastro.
- Coluna ausente não altera o valor gravado.
- Remoção só é proposta quando a aba que define a tabela está presente. Por exemplo, um balão que some
  da `Produtividade` ou uma transição de cor que fica vazia na `De_Para_Cores`.
- Conflito não decidido é rejeitado: o cadastro mantém o valor atual.

Cada execução registra a fotografia que usou. A interface permite trocar a fotografia ativa e
ativar ou desativar máquinas e marcar as de duas cores, o que grava direto no cadastro. Os parâmetros de execução (horizonte,
capacidade, taxa de carregamento, solvers) também ficam no banco, editados pela barra lateral.

## As duas camadas de demanda

| Camada | Falta | Penalidade unitária |
|--------|-------|---------------------|
| Carteira firme | *backlog* transportado adiante | `margem`, cobrada **a cada semana** em atraso |
| Previsão líquida | venda perdida, não recuperável | `margem`, cobrada uma única vez |

As duas custam a mesma margem e mesmo assim a carteira é estritamente mais cara, sem multiplicador
nenhum: o atraso é cobrado a cada semana em que persiste **e** o quilograma atrasado continua no
balanço, ainda terá de ser produzido; a venda perdida é cobrada uma vez e sai do balanço, poupando a
produção. A hierarquia sai da estrutura da formulação, não de um peso calibrado por quem opera.

Nenhuma camada é rígida: o modelo permanece viável sob qualquer capacidade. Sob aperto de capacidade
a degradação segue a ordem previsão → carteira, verificada em `tests/test_models.py`.

Não há camada de cobertura. Uma meta semana a semana seria redundante com o horizonte — o modelo já
enxerga a demanda futura dentro de `weeks_in_plan` e antecipa produção sozinho quando a capacidade
aperta. O que ela evitaria é só o efeito de borda na última semana, e isso o horizonte rolante
(`frozen_weeks = 1`, replanejamento a cada execução) resolve sem introduzir parâmetro novo.

## Custos

Três parâmetros distintos, todos em R$:

- **`CUSTO_UNITARIO`** (`v_i`) — valor unitário do estoque, base do custo de carregamento.
- **`PRECO_VENDA − CUSTO_UNITARIO`** (`m_i`) — margem de contribuição, base das penalidades de falta.
- **`setup_hourly_cost`** — custo direto do setup por hora (mão de obra, energia, composto
  descartado na limpeza). O custo de oportunidade do setup **não** é cobrado à parte: as horas de
  setup já consomem capacidade e a produção perdida reaparece como falta penalizada.

Custo de carregamento: `(θ / 52) × v_i × estoque médio da semana`, com `θ` (`annual_holding_rate`)
decomposto em custo de capital (WACC) + armazenagem + seguro/impostos + obsolescência. A faixa
usual reportada na literatura é 20–30 % ao ano.

## Modelo por turno

Bucket = turno; dentro de cada turno há `positions_per_shift` posições, que definem a sequência.

- Uma **forma** por máquina-turno: dentro do turno só a cor muda. A troca de forma ocorre na
  fronteira de turno e consome horas do turno seguinte.
- Produção mais setup **cabem no turno** (restrição dura) — nenhuma ordem atravessa o turno.
- O estado da máquina (forma e cor montadas) **sobrevive a turnos ociosos**: um turno parado não
  zera o setup acumulado.
- Transição de cor vazia na matriz DE-PARA custa o maior tempo registrado na matriz (limpeza completa).
- Lote mínimo exigido em toda posição que **inicia** uma nova corrida de cor.
- Máquina de **duas cores**: a cadeia tem dois lados, cada um com o seu tanque, e os dois rodam a mesma forma.
  Cada lado produz com a taxa cadastrada (a máquina tem o dobro da vazão), tem a sua corrida de cor, a sua reserva
  de troca e a sua capacidade de turno; uma troca de cor num lado não para o outro. A troca de forma interrompe a máquina
  inteira e consome os dois lados. No semanal a capacidade é contada em horas-lado: `Σ x/p + (n·τF + τC)·y ≤ n·H`.

O modelo é resolvido como formulado, sem heurística de resolução: o solver recebe o MILP
completo e um tempo limite. Não há relax-and-fix, fixação parcial nem redução do conjunto de
SKUs candidatos — o que se reporta é o que o modelo entrega.

Uma propriedade da formulação mantém o número de binárias baixo: apenas $\nu_{kjsn}$ (SKU na
posição) é declarada binária. As variáveis de configuração — forma montada, máquina ativa,
trocas de forma e de cor, estado de cor — são contínuas em [0, 1] e assumem valor inteiro por
consequência das restrições. O KPI `max_fractional_deviation` reporta o desvio máximo dessas
variáveis frente ao inteiro mais próximo, e `tests/test_models.py` verifica que ele é nulo.

## Modelo monolítico (branch `exp/monolitico`)

`optimization/monolithic_model.py` decide tudo num único MILP sobre o horizonte inteiro (`weeks_in_plan` semanas a
partir de `start_week`), turno a turno, com posições de cor dentro do turno e por lado. É o que a cascata semanal →
turno → sequenciamento decide, sem agregação por balão. Ponto de entrada: `run_monolithic_plan(dict_settings,
dict_instance)`, chamado por `scripts/architecture_experiments.py --arquitetura monolitica`. Usa o motor de
`daily_solver_name`.

### Delta algébrico frente ao modelo por turno

Conjuntos: $S$ passa a ser todos os turnos do horizonte (não só as semanas congeladas); $W$ semanas do horizonte,
$s_w$ último turno da semana $w$; posições $n \in \{1..N_j\}$, $N_j = \max_{i \in P_j} |K_i|$ (maior número de cores
entre os balões da máquina); lados $l \in \{1..L_j\}$.

Mantidas do modelo por turno, com os mesmos nomes: $y_{ijs}$ (binária), $z_{i'ijs}$, $w_{js}$, `forma_saida`,
`forma_entrada`, `troca_pendente`, $I_{ks}$, $b_{ks}$, capacidade do armazém por turno.

Variáveis novas:

| Variável | Domínio | Significado |
|---|---|---|
| $\nu_{kjlsn}$ | binária | SKU $k$ na posição $n$ do lado $l$ (substitui a corrida $yc_{kjls}$) |
| $x_{kjlsn}$ | $\ge 0$ | kg produzidos na posição |
| $T_{k'kjlsn}$ | $\ge 0$ | troca de cor $k' \to k$ entre as posições $n-1$ e $n$, $n \ge 2$, mesmo balão |
| $q_{kjls}$ | $[0,1]$ | SKU no fim do turno (cor transportada ao turno seguinte, inclusive ocioso) |
| $e_{jls}$ | $\ge 0$ | horas da troca de cor de entrada do turno |
| $u_{jls}$ | $[0,1]$ | cor da `Forma_Inicial` ainda montada (`'0'` = desconhecida) |
| $l_{kw}$, $g_{iw}$ | $\ge 0$ | venda perdida por SKU-semana, folga do piso por balão-semana |

Restrições novas ou alteradas ($z_{iijs}$ = turno sem troca de forma com $i$ montado):

- balanço por SKU-turno: $I_{k,s-1} + \sum x_{kjlsn} + b_{ks} + l_{kw}[s=s_w] = I_{ks} + D_{ks} + F_{kw}[s=s_w] + b_{k,s-1}$,
  $l_{kw} \le F_{kw}$; carteira no turno de vencimento (como no turno), previsão líquida do semanal rateada pelo
  `Mix_Cores`, $F_{kw} = \text{mix}_k \max(0, d_{iw} - \text{carteira}_{iw})$, vencida no último turno da semana;
- piso: $\sum_{k \in K_i} I_{k s_w} + g_{iw} \ge \underline{I}_i$ ($\underline{I}_i$ do semanal);
- capacidade por lado: $\sum x/p_{ij} + \sum \tau^C_{k'k} T + e_{jls} + w_{j,s-1} - w_{js} + \sum \tau^F z \le H_{js}$
  (troca de cor real, não reserva; a de forma consome os dois lados);
- troca concluída: $w_{js} \le \tau^F_{\max}(1 - \sum_k \nu_{kjls1})$;
- posição do balão montado: $\sum_{k \in K_i} \nu_{kjlsn} \le y_{ijs}$; corrida única: $\sum_n \nu_{kjlsn} \le 1$;
  lote mínimo por posição: $\text{LM}_i \nu \le x \le p_{ij} H_{js} \nu$;
- fluxo de troca: $\sum_{k'} T_{k'kjlsn} = \nu_{kjlsn}$, $\sum_k T_{k'kjlsn} \le \nu_{k'jl s,n-1}$ ($T$ exato e
  posições contíguas por consequência);
- cor final: $q_{kjls} \ge \sum_n \nu_{kjlsn} - \sum_{n \ge 2} \sum_{k''} T_{kk''jlsn}$; transporte:
  $q_{kjls} \ge q_{kjl,s-1} - \sum_{k'' \in K_i} \nu_{k''jls1} - 1 + z_{iijs}$;
- troca de entrada: $e_{jls} \ge \tau^C_{k'k}(q_{k'jl,s-1} + \nu_{kjls1} + z_{iijs} - 2)$; após troca de forma a
  entrada é vazia (custo zero, como no sequenciamento);
- cor inicial: $u_{jl0} \ge z_{i^0 i^0 j 0}$, $u_{jls} \ge u_{jl,s-1} - \sum_{k \in K_{i^0}} \nu_{kjl,s-1,1} - 1 +
  z_{i^0 i^0 js}$, $e_{jls} \ge \tau^C_{c^0 k}(u_{jls} + \nu_{kjls1} - 1)$; cor desconhecida = limpeza completa.

Objetivo lexicográfico com os estágios do semanal, travas exatas (`solve_lexicographic`, mesmo padrão do dev): (1) atraso
$\sum m_i b_{ks}$ por turno, como no modelo por turno; (2) venda perdida $\sum m_i l_{kw}$; (3) folga do piso
$\sum m_i g_{iw}$; (4) custo $\sum c_j \tau^F z + \sum c_j \tau^C T + \sum c_j e + \sum h_i I_{ks}$.

### Técnicas (`monolithic_technique`, orçamento único `monolithic_time_limit`)

| Valor | O que faz |
|---|---|
| `pura` | o MILP inteiro de uma vez |
| `desagregado` | semana a semana, cada uma sozinha com o estado da anterior (estoque, atraso, forma, troca pendente, cor por lado), sem antecipação |
| `rf_tempo`, `rf_maquina`, `rf_produto` | relax-and-fix + fix-and-optimize das branches `exp/rf-*` em cada estágio; blocos de semanas, de máquinas por carga, de balões por demanda (ABC); `monolithic_rf_*_block_size`, `monolithic_fo_time_share` |
| `preprocessamento` | reduções exatas de `exp/preprocessamento-numba` (em numpy puro, sem numba): posições que não cabem no turno ($n\,\text{LM}_i/p_{ij} + (n-1)\min\tau^C \le H_{js}$, inclui $n > |K_i|$), SKU sem demanda nem piso (só se a matriz de cor respeita a desigualdade triangular), $x \le \min(p_{ij}H_{js}, \text{demanda restante})\,\nu$, $w \le \tau^F_{\max}$ |
| `warm_start` | heurística construtiva própria do monolítico (forma por necessidade da semana, cores por necessidade, troca real), solução inicial do estágio 1; não usa a solução hierárquica |
| `cascata` | cascata por segmento de negócio de `exp/cascata-negocio` em cada estágio (atraso por semanas 1-2, 3-6, 7+; venda perdida e piso por classe ABC), só como solução inicial |

### Guarda de tamanho

Antes de montar, binárias, contínuas, restrições e não zeros são contados analiticamente (iguais ao modelo
montado e ao lido pelo HiGHS; verificado em `tests/test_models.py`). Se os não zeros passam de
`monolithic_max_nonzeros` (padrão 30 milhões) ou a memória estimada passa de um terço da RAM da máquina, o modelo não
é montado: `status = 'NaoMontavel'`, com a contagem em `size['analytic']`.

### Avaliação comum

`evaluate_monolithic_schedule(dict_instance, dict_settings, list_schedule_rows, int_weeks)` recalcula os quatro
estágios de qualquer programação (linhas máquina, lado, turno, posição, SKU, kg) nas primeiras `int_weeks` semanas:
forma por máquina-turno a partir das linhas, troca de forma pela matriz, troca de cor pela sequência real com a cor
transportada, atendimento FIFO da carteira, previsão servida com a sobra no fim da semana, piso e estocagem. Também
conta violações (capacidade, lote mínimo, forma, troca pendente). Com uma semana detalhada a regra coincide com o
ótimo lexicográfico dos fluxos; com mais de uma é a alocação míope. Se os estágios de serviço do modelo param no tempo limite sem prova de ótimo, a trava folgada deixa o modelo guardar estoque com carteira atrasada e a avaliação FIFO difere dos valores internos (atraso menor, piso e venda perdida possivelmente maiores).

```bash
python scripts/evaluate_hierarchical_runs.py --rodada <pasta de uma rodada hierárquica>
```

grava `<pasta>/avaliacao_monolitica/<caso>.json` e `<pasta>/avaliacao_monolitica.csv` com os estágios do monolítico
para a solução da cascata nas semanas detalhadas.

## Solvers

Os dois modelos são escritos em PuLP, usado só como camada de modelagem.
`optimization/solver.py` exporta o problema em MPS e o resolve com um de dois motores, escolhido
por etapa nos parâmetros de execução (`weekly_solver_name`, `daily_solver_name`):

| Valor | Motor | Observação |
|---|---|---|
| `HIGHS` | HiGHS via `highspy` | padrão; código aberto; respeita `threads` e a semente; informa nós e iterações |
| `ORTOOLS` | SCIP embutido no OR-Tools | código aberto; single-thread, ignora `threads` e a semente |

O status vem do próprio motor: `Optimal` (ótimo provado), `Feasible` (solução inteira encontrada
sem prova de otimalidade), `Infeasible` ou `Not Solved`. `hit_time_limit` nos KPIs indica que a
busca foi interrompida pelo tempo limite; nesse caso o resultado é a melhor solução encontrada,
não o ótimo provado.

A escala por instância ainda precisa ser medida nos dois motores. Ver `TODO.md`.

## Como usar

### Gerar instâncias

```bash
python scripts/instance_generator.py
```

Cinco perfis (`micro`, `pequeno`, `medio`, `grande`, `real`). A fração da demanda já confirmada em
carteira decai ao longo do horizonte (`φ(t) = φ₀·e^{−t/τ}`): perto do início quase tudo é pedido
firme, no fim quase tudo é previsão. Isso é característica da **instância**, não do sistema.

### Converter o dado real

```bash
python scripts/input_adjuster.py
```

Lê `data/brutos/input_asis.xlsx` (extração mensal da operação) e grava `data/input_asis_ajustado.xlsx`
no contrato semanal. O dado real é preservado; o que a operação não coletou é sintetizado.

| Aba | Origem |
|-----|--------|
| `Produtividade` | **real** — 17 balões × 28 máquinas, kg/h |
| `Demanda` | **real**, desagregada de mês para semana por dias úteis (total mensal preservado) |
| `Estoque` | **real** — saldo de abertura de 01/2024 |
| `Custos` | `CUSTO_UNITARIO` **real**; `PRECO_VENDA` sintético |
| `Disponibilidade de maquinas` | sintética — preventivas, parada coletiva e carnaval |
| `Pedidos`, `Itens_Pedido` | sintéticos — carteira com `φ(t) = 0,95·e^{−t/8}` |
| `Estoque_Cor` | **real** no total por balão, rateado pelo mix de cores |
| `De_Para_Cores` | sintética — clarear custa mais que escurecer |
| `De_Para_Formas` | sintética — família, calibre e troca de composto |
| `Lote_Minimo` | sintético — corrida mínima de ~2 h |
| `Maquinas` | sintética — todas ativas, R$ 250/h; 7 das 28 (25 %) de duas cores, sorteadas com semente fixa: 1, 3, 5, 10, 13, 16 e 19 |
| `Faturado`, `Produzido` | **reais**, mensais, mantidos como referência As-Is |

A operação não registra cor, carteira, matrizes de setup, lote mínimo nem o tipo de máquina: essas cinco dimensões
existem só no arquivo ajustado e devem ser levantadas em campo antes de qualquer leitura absoluta
dos custos.

O sequenciamento de cor segue a regra de limpeza do látex: escurecer é uma purga curta
(0,25 h + 0,08 h por degrau), clarear exige limpeza profunda (0,70 h + 0,45 h por degrau) e
`PRETO → BRANCO`, `PRETO → AMARELO` e `ROXO → BRANCO` ficam vazias na matriz: só com limpeza completa do
circuito, ao custo do maior tempo registrado. A troca de forma zera quando o `MODELO` não muda: `RED. 10-LISO → RED. 10-PLATINO`
custa só a troca de composto (1,5 h), contra 4,5–6,3 h entre famílias diferentes.

### Rodar sem interface

```bash
python run.py [arquivo.xlsx]
```

Lê o `.xlsx` direto de `data/`, sem passar pelo banco, roda as duas etapas e grava `results.json`.
Os parâmetros de execução vêm do banco (ou dos valores padrão, se o banco estiver vazio).

### Testes

```bash
python tests/test_models.py
```

Valida invariantes das instâncias, a hierarquia de preços do semanal (balanço, capacidade, lote
mínimo, decomposição de custo) e o sequenciamento do diário (lacunas da matriz, tempos da matriz,
carryover através de turnos ociosos, capacidade do turno).

### Experimentos de esforço computacional

Tudo é disparado por um único script, que roda em segundo plano (sobrevive ao fechamento do terminal):

```bash
python scripts/launch_experiments.py formulacao              # uma variante
python scripts/launch_experiments.py todas                   # todas as variantes, em ondas
python scripts/launch_experiments.py rf_tempo rf_maquina --paralelo 2 --rapido
python scripts/launch_experiments.py --situacao              # progresso de todas as rodadas
python scripts/launch_experiments.py --retomar experimentos/esforco_computacional/rodadas/<pasta>
python scripts/computational_experiments_analysis.py [--maquina <rotulo>]
```

| Variante | Código |
|---|---|
| `formulacao` | o repositório principal, modelo resolvido como formulado |
| `rf_tempo`, `rf_maquina`, `rf_produto` | worktrees `../Riberball-wt-rf-*`: relax-and-fix e fix-and-optimize por tempo, máquina e produto |
| `preprocessamento` | `../Riberball-wt-numba`: pré-processamento exato em numba (com `.venv` própria) |
| `warm_start` | `../Riberball-wt-warm-start`: heurística construtiva de solução inicial |
| `cascata` | `../Riberball-wt-cascata`: warm start sequencial por segmento de negócio |

A bateria de arquitetura compara o planejamento hierárquico com o modelo monolítico (worktree
`../Riberball-wt-monolitico`, um MILP só, por turno e posição de cor, sobre todo o horizonte), cada um sob as mesmas
técnicas, nas cinco instâncias sintéticas e na série de horizonte do ajustado (1, 2, 4, 8 e 13 semanas):

```bash
python scripts/launch_experiments.py todas --bateria arquitetura --apos experimentos/esforco_computacional/disparos/<disparo>.json
python scripts/launch_experiments.py monolitico_pura formulacao --bateria arquitetura --rapido
```

`--apos` deixa o disparo na fila: as ondas só começam quando todas as rodadas do disparo indicado terminam. As
variantes monolíticas são `monolitico_<tecnica>`, com `pura`, `desagregado`, `rf_tempo`, `rf_maquina`, `rf_produto`,
`preprocessamento`, `warm_start` e `cascata`.

O teste de classes de variáveis (worktree `../Riberball-wt-classes-variaveis`) mede quanto binárias e contínuas
pesam no tempo de solução, com 1 thread e 3 sementes: binárias relaxadas, frações de binárias livres com o resto
fixado na solução base, binárias fixadas com o tamanho variando e `z` declarada binária. Grava `resultados.csv` e
`regressao.csv` (elasticidade de cada classe):

```bash
python scripts/launch_experiments.py classes_variaveis --bateria classes --apos experimentos/esforco_computacional/disparos/<disparo>.json
```

O worktree que faltar é criado a partir da sua branch `exp/*`. As variantes de uma onda rodam em paralelo
(`--paralelo`, padrão 3), cada uma com `--threads` do resolvedor (padrão 2). Os experimentos usam o HiGHS nos dois níveis. A comparação de tempo
só vale entre rodadas da mesma máquina; o número de nós do *branch-and-bound* acompanha o tempo como medida de esforço.

Cada disparo cria uma pasta por variante:

```
experimentos/esforco_computacional/
    plano.json                                  fatores, níveis, sementes e grades
    disparos/<data>_<maquina>.json              ondas e pastas de um disparo (e o .log do supervisor)
    rodadas/<data>_<maquina>_<variante>/
        ambiente.json                           máquina, CPU, memória, sistema, pacotes, branch, commit, limites
        plano.json                              cópia do plano usado
        execucoes/<id>.json                     registro completo de cada execução
        logs/<id>.log                           log do resolvedor
        resultados.csv                          uma linha por execução, refeito a cada execução
        bateria.log                             progresso
        saida.out                               saída do processo
    comparativo/                                tabelas entre variantes
```

O rótulo da máquina é o hostname, ou `EXPERIMENT_MACHINE_LABEL` se definido. `--rapido` roda a baseline e um nível
de cada fator com 30 s por nível, numa pasta com sufixo `_rapido` que fica fora do git. A bateria parte de
`data/input_asis_ajustado.xlsx` e varia um fator por vez (máquinas, balões, cores por balão, flexibilidade, demanda,
estoque inicial, capacidade, tempos de setup, máquinas de duas cores, horizonte e semanas congeladas), mais três
grades 4×4 de pares de fatores, com os limites da operação (600 s no semanal, 300 s no diário). Uma execução que já
tem JSON é pulada na retomada. A análise usa, por variante, a rodada mais recente e escreve os CSVs dos gráficos em
`dissertacao/dados/esforco/`.

### Interface web

Backend (prepara o ambiente, sobe o túnel e registra no Worker):

```bash
./app.sh       # macOS / Linux
app.bat        # Windows
```

Único pré-requisito na máquina: **Python 3.10 a 3.13, 64 bits**. No Windows, o instalador
padrão do python.org basta — não é preciso marcar "Add to PATH", porque o script localiza o
interpretador pelo launcher `py`. O resto o script resolve sozinho, sem instalar nada no
sistema nem alterar o PATH:

| Passo | O que faz |
|---|---|
| 1 | Localiza um Python compatível e valida versão, arquitetura, `venv` e `ensurepip` |
| 2 | Cria (ou recria, se estiver corrompida) a `.venv` dentro da pasta do projeto |
| 3 | Instala as dependências na `.venv`; reinstala só quando `requirements.txt` muda |
| 4 | Baixa o `cloudflared` para a própria pasta, se ainda não estiver lá |
| 5 | Abre o navegador na interface e sobe o backend |

Tudo o que é criado (`.venv/`, `cloudflared`) fica dentro da pasta e some ao apagá-la. O
interpretador é sempre invocado por caminho absoluto e com `-E -s`, e as variáveis `PYTHONHOME`,
`PYTHONPATH` e `PYTHONSTARTUP` são neutralizadas dentro do script — um Python, um Anaconda ou um
`PYTHONPATH` já existentes na máquina não interferem.

Se existir uma pasta `wheels/` ao lado do script, a instalação usa `--no-index --find-links wheels`
e roda sem rede. Para montar esse diretório a partir de qualquer sistema operacional:

```bash
pip download -r requirements.txt --platform win_amd64 --python-version 312 --only-binary=:all: -d wheels
```

O backend exige `backend/.env` com o `SHARED_SECRET` igual ao configurado no Worker. Na entrega a um
cliente, o arquivo já vai preenchido dentro do pacote.

Desenvolvimento do frontend contra um backend local:

```bash
cd frontend/app
npm install
VITE_PROXY_TARGET=http://127.0.0.1:8000 VITE_SHARED_SECRET=<segredo> npm run dev
```

`VITE_SHARED_SECRET` faz o proxy do Vite injetar o header de autorização que o Worker normalmente
adiciona. Sem `VITE_PROXY_TARGET`, o proxy aponta para o Worker do ambiente (`npm run dev` → dev,
`npm run dev:main` → main).

### Ambientes da interface

A interface é publicada em dois Workers independentes, cada um com seu próprio lock de conexão. O
backend é o mesmo código nos dois; cada máquina de backend se registra em um só Worker, escolhido
por `WORKER_BASE_URL` em `backend/.env`.

| Ambiente | Worker | Quem acessa | Motor do solver |
|---|---|---|---|
| `main` | `riberball-lotsizingscheduling.felipecapalbo.workers.dev` | cliente | só HiGHS, sem seletor |
| `dev` | `riberball-lotsizingscheduling-dev.felipecapalbo.workers.dev` | desenvolvimento | só HiGHS, sem seletor |

As diferenças entre os ambientes ficam em `frontend/app/src/environment.ts`, selecionadas pelo
`--mode` do Vite. Os dois ambientes oferecem só o HiGHS, que no comparativo com o OR-Tools (120 s por nível)
chegou a custo igual ou menor nas instâncias pequena, média e da fábrica, exceto no nível por turno da pequena, e
provou o ótimo do nível por turno da fábrica em 18 s. Se os parâmetros de execução gravados no banco trouxerem um
motor fora da lista permitida, a interface o troca por HiGHS antes de salvar e rodar.

| Ação | `main` | `dev` |
|---|---|---|
| Build do app (`frontend/worker`) | `npm run build` | `npm run build:dev` |
| Deploy do Worker (`frontend/worker`) | `npm run deploy` | `npm run deploy:dev` |
| Saída do build | `frontend/app/dist/main` | `frontend/app/dist/dev` |

O Worker `dev` precisa do próprio segredo, igual ao `SHARED_SECRET` do backend que se registra nele:

```bash
cd frontend/worker
npx wrangler secret put SHARED_SECRET --env dev
```

### Fluxo de desenvolvimento

| Branch | Publica em | Uso |
|---|---|---|
| `dev` | Worker `dev` | todo desenvolvimento; push publica automaticamente |
| `main` | Worker `main` | o que o cliente acessa; recebe só por Pull Request de `dev` |

Os dois Workers são publicados pelo Workers Builds (integração Git da Cloudflare), cada um ligado
a uma branch, com diretório raiz `frontend/worker`:

| Worker | Branch de produção | Build | Deploy |
|---|---|---|---|
| `riberball-lotsizingscheduling` | `main` | `npm run build` | `npx wrangler deploy` |
| `riberball-lotsizingscheduling-dev` | `dev` | `npm run build:dev` | `npx wrangler deploy --env dev` |

Builds de branches que não são de produção ficam desligados nos dois Workers, para que um push em
`dev` não gere versões do Worker `main`.

Para rodar o backend sem túnel, defina `TUNNEL_ENABLED=false` em `backend/.env`.

### Estados da conexão

`/api/backend-status` devolve três estados, e a interface só libera as chamadas de dados no terceiro:

| Estado | Significado |
|---|---|
| `disconnected` | nenhum lease ativo no Worker — rode `app.sh` na máquina do backend |
| `starting` | backend registrado, mas o túnel ainda não responde: `/api/*` devolve 503 |
| `connected` | o Worker já tem a URL pública e o túnel respondeu `/api/health` |

O backend registra o lease, sobe o uvicorn e só então publica a URL do túnel, depois de confirmar
com uma sondagem em `/api/health` que ela já atravessa até a porta local. O heartbeat começa no
registro, então o lease não expira enquanto o `cloudflared` sobe.

## Abas da interface

- **Plano semanal** — estoque projetado, natureza da produção (contra pedido /
  previsão / estoque), composição do custo e tabela semanal.
- **Programação por turno** — Gantt máquina × turno (produção e setup, com o tipo de setup
  hachurado, uma linha por lado nas máquinas de duas cores), horas por máquina e a tabela de operações
  (data, turno, máquina, lado, posição, balão, cor,
  quantidade, horas de produção e de setup, natureza).
- **Carteira** — atendimento pedido a pedido por turno, com atraso e venda perdida.
- **Comparação de cenários** — histórico das execuções, com os KPIs das duas etapas lado a lado.

O custo do plano semanal e o custo da semana congelada **não se somam**: o diário re-precifica, em
detalhe de turno, a mesma semana que já está dentro do plano semanal.
