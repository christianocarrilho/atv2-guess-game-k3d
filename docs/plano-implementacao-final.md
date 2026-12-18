# Análise final e plano de implementação consolidado: Guess Game no k3d

**Data da consolidação:** 17/12/2026  
**Documentos comparados:** `plano-implementacao.md` (Codex) e `plano-implementacao-revisado.md` (Claude)  
**Revisão de consenso:** parecer posterior do Claude incorporado em 17/12/2026

Este documento não substitui silenciosamente os planos anteriores. Ele registra a comparação, as decisões tomadas após a revisão cruzada e o que ainda precisa ser comprovado no cluster. Os riscos de credenciais, retenção de dados e término dos containers descritos abaixo fazem parte dos critérios de implementação, não são resultados já validados.

## 1. Conclusão da comparação

O plano do Codex é mais cuidadoso ao separar fatos, hipóteses e resultados ainda não medidos. Ele também trata melhor o segredo do banco e define um ensaio de entrega claro. Seu principal problema é considerar uma alteração na camada de acesso a dados do jogo para recuperar a conexão com o PostgreSQL. O enunciado da Unidade I diz que mudanças no fonte da aplicação serão penalizadas.

O plano do Claude oferece a melhor base arquitetural. Ele acrescenta imagens multi-arquitetura, detalha a resolução dinâmica do backend pelo NGINX, preserva o código original e transforma o health check da Unidade I em probe do Kubernetes. Entretanto, não pode ser adotado sem correções:

1. Ele reconhece que `/health` responde `200` com a conexão PostgreSQL quebrada, mas ainda propõe esse endpoint como `readinessProbe`.
2. Ele coloca uma senha fixa no `values.yaml`, o que versiona a credencial e não explicita que a reinstalação sobre um PVC existente precisa reutilizar a mesma senha.
3. Ele afirma que a persistência após `helm uninstall` e nova instalação funciona sem listar todas as condições necessárias.
4. Ele mistura fatos de momentos diferentes. Por exemplo, primeiro informa que k3d e Helm não estão instalados e depois registra versões instaladas.
5. Ele deixa ambíguo se o Namespace faz parte do chart, embora depois recomende `--create-namespace`.

**Decisão:** usar o plano revisado como base técnica, incorporar o rigor de validação do plano original e aplicar as correções deste documento.

## 2. Base factual verificada nesta consolidação

### 2.1 Requisitos dos enunciados

O PDF da Unidade II exige:

- reimplementar no Kubernetes a atividade da Unidade I;
- acessar o sistema pela porta do frontend, sendo `port-forward` aceito;
- implementar HPA no backend;
- usar k3d;
- disponibilizar no Docker Hub do aluno as imagens necessárias, sem rebuild pelo avaliador;
- manter em `/k8s` todos os objetos usados para aplicar o sistema;
- documentar os componentes instalados;
- entregar um repositório Git cujo README funcione sem correções;
- considerar Helm como bônus.

O PDF da Unidade I acrescenta os comportamentos herdados:

- NGINX serve o React e balanceia múltiplas instâncias Flask;
- PostgreSQL usa armazenamento persistente;
- os componentes se recuperam de falhas;
- uma atualização ocorre pela troca da versão da imagem;
- alterações no fonte do jogo são penalizadas.

### 2.2 Aplicação herdada

A implementação da Unidade I e o código do jogo no commit fixado confirmam que:

- o backend usa uma conexão PostgreSQL persistente e não se recupera sozinho depois que o banco reinicia;
- `/health` verifica apenas o processo Flask e continua retornando `200` nessa situação;
- `healthcheck/backend.py` detecta um PostgreSQL iniciado depois do Flask e envia `SIGINT` ao PID 1;
- `create_app` executa `print(app.config)` depois de carregar as variáveis `FLASK_*`; portanto, a senha do banco aparece nos logs do backend e esses logs não podem ser publicados sem filtragem;
- a string de conexão usa o formato `key=value` separado por espaços; por isso, a senha gerada será hexadecimal, sem espaços ou aspas;
- o frontend precisa ser compilado com `REACT_APP_BACKEND_URL=/api`;
- o NGINX atual usa o DNS do Docker em `127.0.0.11`, que não deve ser levado para o Kubernetes;
- o teste `tests/smoke.py` já cobre página inicial, rotas React, `/api/health`, criação de partida, erro e acerto.

### 2.3 Ambiente local em 17/12/2026

- arquitetura: `arm64`;
- Docker: `29.10.2`;
- k3d: `5.9.0`;
- kubectl: `1.36.1`;
- Helm: `4.3.3`;
- nenhum contexto ou nó Kubernetes estava acessível durante esta análise;
- a pasta local `atv2-guess-game-k3d` ainda não é um repositório Git.

### 2.4 Itens ainda não verificados

- arquitetura e recursos da OVA;
- versões de k3d, Kubernetes, kubectl e Helm na OVA;
- presença e funcionamento do Metrics Server;
- domínio DNS do cluster, presumido inicialmente como `cluster.local`;
- StorageClass padrão e comportamento do provisionador `local-path`;
- execução efetiva das imagens em `amd64`;
- publicação e pull anônimo dos repositórios Docker Hub;
- instalação, persistência, recuperação, balanceamento e HPA em um cluster real.

Nenhum resultado desses itens deve ser descrito como validado antes dos testes.

## 3. Comparação por tema

| Tema | Plano Codex | Plano Claude | Decisão consolidada |
| --- | --- | --- | --- |
| Aderência aos enunciados | Boa leitura dos requisitos e critérios de entrega | Acrescenta restrição explícita de não alterar o fonte | Manter o jogo no commit fixado, sem alterar seu fonte |
| Estado das verificações | Separa propostas de medições futuras | Traz mais verificações, mas mistura estados antigos e atuais | Manter uma seção factual datada e atualizar somente com evidência |
| Empacotamento | Chart único, sem duplicar manifestos | Chart único e recursos auxiliares em `/k8s` | Um único chart em `k8s/guess-game`; nenhum conjunto paralelo de YAMLs |
| Frontend | Deployment, Service e port-forward | Mesmo desenho, com template NGINX via ConfigMap | Adotar o template, restringindo corretamente o `envsubst` |
| Balanceamento | Service headless e DNS dinâmico | Acrescenta FQDN, `zone`, `resolve` e NGINX 1.28 | Adotar o desenho revisado com namespace e domínio parametrizados |
| Banco | StatefulSet, Service e PVC | StatefulSet, `volumeClaimTemplates` e initContainer | Usar um Service headless `postgres`, StatefulSet de uma réplica e PVC |
| Recuperação do backend | Considera alterar a aplicação | Reaproveita a lógica do health check como liveness | Não alterar o jogo; usar probes distintas com script sem `os.kill` |
| Readiness | Exige que detecte conexão inválida | Propõe HTTP `/health`, que não detecta a falha conhecida | Usar probe `exec` que verifica banco e horário de início |
| Secret | Senha gerada e não versionada | Senha local fixa em `values.yaml` | Gerar arquivo local ignorado pelo Git e passá-lo ao Helm com `--set-file` |
| HPA | CPU, requests e valores sujeitos a medição | `autoscaling/v2`, mínimo 2, máximo 5 e alvo 60% | Manter esses números apenas como ponto inicial; decidir após medir |
| Imagens | Tags públicas e cópia conservadora do PostgreSQL | Acrescenta build `amd64/arm64` | Publicar frontend, backend e espelho do PostgreSQL para as duas arquiteturas |
| Persistência após uninstall | Pede reutilização do Secret e do volume | Declara que uninstall/install preserva dados | Documentar e testar todas as condições de reutilização |
| Validação | Forte ensaio limpo e critérios de aceite | Melhor detalhamento operacional | Combinar os dois conjuntos de testes |

## 4. Arquitetura consolidada

```text
navegador
   │
   │ kubectl port-forward svc/frontend 8080:80
   ▼
Service frontend (ClusterIP :80)
   │
   ▼
Deployment frontend (1 pod: NGINX 1.28 + React)
   │  /api/*, com remoção do prefixo
   │  round-robin entre os IPs prontos do backend
   ▼
Service headless backend (:5000)
   │
   ├── Deployment backend / pod Flask A
   ├── Deployment backend / pod Flask B
   └── pods adicionais controlados pelo HPA
              │
              ▼
Service headless postgres (:5432, Service governante do StatefulSet)
              │
              ▼
StatefulSet postgres (1 pod) ── PVC ── StorageClass padrão
```

### Objetos Kubernetes

| Objeto | Finalidade |
| --- | --- |
| Namespace `guess-game` | Isola a única release e fica declarado em `k8s/namespace.yaml` |
| Secret | Credenciais compartilhadas pelo PostgreSQL, backend e initContainer |
| ConfigMap do backend | Script usado pelas probes sem alterar o fonte do jogo |
| Service headless `postgres` | DNS estável do banco e Service governante do StatefulSet |
| StatefulSet `postgres` | Banco de uma réplica com `volumeClaimTemplates` |
| Service headless `backend` | Publica no DNS somente os endpoints prontos |
| Deployment `backend` | Executa as réplicas Flask e recebe a escala do HPA |
| HPA `autoscaling/v2` | Ajusta as réplicas do backend pela utilização de CPU |
| ConfigMap do frontend | Template da configuração do NGINX |
| Deployment `frontend` | Serve o React e executa o proxy NGINX |
| Service `frontend` | Ponto único acessado por port-forward |

O Namespace será definido em `k8s/namespace.yaml` e aplicado antes do chart. O chart não criará nem será proprietário do Namespace, e os templates não fixarão `metadata.namespace`; o Helm receberá `--namespace guess-game`. Essa escolha cobre a leitura literal de que todo objeto da aplicação deve estar em `/k8s` e permite preservar o Namespace durante `helm uninstall`.

Os objetos da aplicação usarão nomes fixos (`frontend`, `backend`, `postgres` e `guess-game-db`) e haverá uma única release por namespace. O nome do PVC será estável, como `data-postgres-0`, independentemente do nome da release. O README padronizará também a release como `guess-game`, mas a reutilização do PVC dependerá dos nomes fixos dos objetos, não do prefixo da release.

## 5. Decisões técnicas

### 5.1 Código e imagens da aplicação

- Fixar o jogo na revisão `2c159435e19104f7453e2e6001373ba891487de1`.
- Não alterar arquivos do React, Flask ou repositório da aplicação.
- Alterações em Dockerfiles, configuração do NGINX, probes, chart e testes pertencem à infraestrutura e são permitidas.
- Compilar o frontend com `REACT_APP_BACKEND_URL=/api`.
- Usar Node 18 no build do frontend, Python 3.12 no backend e PostgreSQL 17.6.
- Publicar frontend e backend para `linux/amd64` e `linux/arm64`.
- Espelhar `postgres:17.6` no Docker Hub do aluno com `docker buildx imagetools create`, preservando seu índice multi-arquitetura e registrando origem e digest.
- Usar repositórios públicos e tags versionadas que não sejam sobrescritas. Registrar também os digests testados.
- O avaliador não deve executar build, importar imagem local ou autenticar no registry.

A publicação multi-arquitetura é uma decisão de redução de risco: o desenvolvimento ocorre em arm64 e a arquitetura da OVA ainda precisa ser confirmada.

### 5.2 Secret e senha do banco

O chart conterá o template do Secret `guess-game-db`, mas `values.yaml` não conterá senha real nem valor padrão funcional. O template usará a função `required`, de modo que qualquer renderização, instalação ou upgrade sem `database.password` falhe com uma mensagem clara.

Antes da geração, `.local/` já deverá constar no `.gitignore`. O README criará o arquivo somente se ele ainda não existir, sem alterar o `umask` do restante da sessão:

```sh
(umask 077; mkdir -p .local; [ -s .local/db-password ] || openssl rand -hex 24 | tr -d '\n' > .local/db-password)
git check-ignore -v .local/db-password
```

A presença de `openssl` será verificada na OVA. A senha hexadecimal evita espaços e aspas, que quebrariam a string de conexão `key=value` construída pelo jogo.

Todos os comandos `helm install`, `helm upgrade`, `helm lint` e `helm template` usarão:

```sh
--set-file database.password=.local/db-password
```

Não será usado `--reuse-values`. Regras obrigatórias:

- reutilizar o mesmo arquivo ao reinstalar sobre o mesmo PVC;
- não executar novamente um comando que sobrescreva esse arquivo;
- avisar que `git clean -x` ou `git clean -fdx` remove arquivos ignorados e pode eliminar a única cópia local da senha;
- não mudar apenas o Secret quando o banco já contém dados;
- considerar rotação de senha fora do escopo desta atividade, em vez de documentar um procedimento parcial;
- excluir o arquivo local somente depois que o PVC correspondente não for mais necessário.

Há uma limitação inevitável sem alterar o jogo: `create_app` imprime `app.config`, incluindo `DB_PASSWORD`. Portanto:

- não publicar nem anexar logs brutos do backend;
- ao coletar evidências, remover a linha completa que contém `DB_PASSWORD`, sem tentar mascarar apenas parte dela;
- registrar no README que qualquer pessoa com permissão de leitura dos logs do backend pode ver a senha;
- não usar `kubectl exec ... env` em evidências.

O Helm também armazena os values e o manifesto da release em Secrets `sh.helm.release.v1.*`. O README não deve orientar nem publicar saídas de `helm get values`, `helm get manifest`, `helm get all`, `helm install --debug`, `helm upgrade --debug`, `helm template` com o valor real, dry-run contendo Secrets, `kubectl get secret -o yaml|json` ou comandos equivalentes. Essa limitação é aceitável apenas no escopo local e acadêmico do projeto.

Essa estratégia mantém no diretório `/k8s` o template de todo objeto aplicado, evita uma senha no Git e permite a reinstalação reproduzível quando o arquivo local é preservado.

### 5.3 PostgreSQL, Service e PVC

- Usar um StatefulSet fixo chamado `postgres`, com uma réplica.
- Usar `postgres` como Service headless e como `spec.serviceName` do StatefulSet. Com uma única réplica, não é necessário manter um segundo Service ClusterIP.
- Montar o PVC `data-postgres-0` em `/var/lib/postgresql/data`, compatível com PostgreSQL 17.
- Declarar `persistentVolumeClaimRetentionPolicy` com `whenDeleted: Retain` e `whenScaled: Retain`, depois de confirmar suporte na versão Kubernetes da OVA.
- Usar `pg_isready` como readiness do próprio PostgreSQL.
- O backend terá um initContainer com a imagem PostgreSQL espelhada no Docker Hub do aluno.
- O initContainer fará tentativas limitadas de uma conexão autenticada e `SELECT 1`. Em falha, exibirá a mensagem do `psql`, sem a senha, e terminará com código diferente de zero para tornar o erro visível como `Init:CrashLoopBackOff`.
- O README terá diagnóstico específico para `password authentication failed` e reutilização de PVC com credenciais divergentes.
- O initContainer reduz falhas na primeira subida, mas não elimina a possível corrida entre duas réplicas executando `CREATE TABLE IF NOT EXISTS`. A recuperação nativa do Deployment deve ser testada, sem alterar o jogo.

A reutilização do PVC depois de `helm uninstall` exige:

- mesmo cluster e mesmo namespace;
- StatefulSet fixo `postgres` e `volumeClaimTemplate` fixo `data`;
- PVC `data-postgres-0` ainda existente;
- mesmos `database.user` e `database.name`, pois `POSTGRES_USER` e `POSTGRES_DB` só atuam no `initdb`;
- mesma senha usada na inicialização do banco;
- mesmo `mountPath` e formato de dados;
- versão PostgreSQL compatível.

O nome da release não é condição técnica para o PVC porque os nomes dos objetos serão fixos, embora o README use sempre a release `guess-game`. O namespace aceitará uma única release desse chart.

No k3d, o provisionador `local-path` normalmente vincula o PV a um nó e armazena os dados dentro do container desse nó. A StorageClass e sua `reclaimPolicy` precisam ser verificadas. Se a política for `Delete`, apagar o PVC também apaga o diretório correspondente. Excluir o namespace, o cluster k3d, o nó que contém o volume ou o PVC pode remover definitivamente os dados. O README deve separar claramente:

1. `helm uninstall`, seguido da espera pelo término do pod `postgres-0`; isso preserva Namespace e PVC;
2. reinstalação com os mesmos identificadores e credenciais;
3. remoção completa e destrutiva, sempre depois do uninstall: excluir o PVC, opcionalmente excluir o Namespace e somente então apagar `.local/db-password`.

Não se deve excluir um PVC enquanto `postgres-0` ainda o utiliza. A proteção de PVC em uso pode deixá-lo em `Terminating` até o pod encerrar.

### 5.4 Probes do backend

O endpoint `/health` não testa a conexão persistente usada pelas rotas do jogo. Por isso, as probes terão funções diferentes.

#### Startup probe

- HTTP em `/health`.
- Confirma apenas que o processo Flask iniciou.
- Evita que liveness e readiness interfiram durante a inicialização.

#### Readiness probe

Um script Python, entregue por ConfigMap, deve:

1. confirmar que `/health` responde;
2. abrir uma nova conexão autenticada com o PostgreSQL;
3. consultar `pg_postmaster_start_time()`;
4. falhar quando o banco estiver inacessível;
5. falhar quando o PostgreSQL tiver iniciado depois do processo Flask.

Assim, o pod deixa de ser publicado pelo Service headless durante a indisponibilidade e enquanto sua conexão persistente estiver sabidamente obsoleta.

#### Liveness probe

O mesmo script, em modo liveness, deve:

1. falhar quando o Flask não responder;
2. passar enquanto o PostgreSQL estiver temporariamente inacessível, evitando reinícios em massa durante a indisponibilidade;
3. falhar quando o banco voltar e seu horário de início for posterior ao do Flask.

O script não enviará sinais nem encerrará o PID 1. Ele apenas retornará o código de saída, e o kubelet reiniciará o container quando necessário.

Os timeouts internos precisam ser menores que o `timeoutSeconds` da probe. O ponto de partida será conexão PostgreSQL de 2 s, HTTP de 2 s e `timeoutSeconds: 5`. A readiness começará com `failureThreshold` 1 ou 2; a liveness, com pelo menos 3, para não reiniciar o servidor de desenvolvimento Flask por atraso transitório sob carga. Intervalos e thresholds serão medidos.

O teste do HPA terá como critério explícito nenhum reinício causado pela liveness. Se `/health` ficar lento sob carga, a probe deverá ser ajustada com base na medição, sem ser afrouxada a ponto de esconder travamentos reais.

O Dockerfile backend usará `STOPSIGNAL SIGINT` como solução inicial para o comportamento especial do PID 1 no namespace. Isso mantém o processo Flask como PID 1 e usa o sinal que já encerrava corretamente a aplicação na Unidade I. Será medido o tempo de término em rollout, scale-down e reinício por liveness; se o runtime da OVA não respeitar o sinal da imagem, a alternativa deverá ser documentada antes da entrega.

A comparação dos horários pressupõe relógio comum entre os pods. Isso vale no k3d porque seus nós são containers que compartilham o relógio do mesmo host, mas a premissa será registrada. Também existe uma janela entre a falha do banco e a primeira readiness malsucedida em que requisições podem receber `500`; depois da retirada de todos os endpoints, o NGINX responde `502` até a recuperação. O teste de resiliência medirá essa janela.

### 5.5 NGINX e descoberta dinâmica dos backends

O frontend usará `nginx:1.28.0-alpine`, pois `server ... resolve` está disponível no NGINX Open Source desde 1.27.3.

A configuração terá:

- um upstream com `zone`;
- `resolver ${NGINX_LOCAL_RESOLVERS} valid=5s`;
- `server backend.<namespace>.svc.<cluster-domain>:5000 resolve`;
- log com `$upstream_addr`;
- `proxy_pass` removendo o prefixo `/api/`;
- fallback do React para `/index.html`.

O nome não deve fixar `guess-game` dentro do template. O namespace virá de `.Release.Namespace`, e o domínio do cluster virá de `values.yaml`, com `cluster.local` como valor inicial sujeito a confirmação.

A imagem oficial do NGINX lê os nameservers de `/etc/resolv.conf` quando `NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1`. O script oficial entrega ao `envsubst` somente nomes que também existem no ambiente; variáveis nativas como `$uri` não seriam substituídas sem uma variável de ambiente homônima. Mesmo assim, o Deployment usará `NGINX_ENVSUBST_FILTER=^NGINX_LOCAL_RESOLVERS$` como defesa explícita contra variáveis injetadas no ambiente e terá `enableServiceLinks: false`.

O ConfigMap será montado em `/etc/nginx/templates/default.conf.template`. O Deployment terá uma anotação de checksum do ConfigMap para provocar rollout quando a configuração mudar. A mesma técnica será aplicada ao ConfigMap das probes.

O frontend terá readiness e liveness HTTP em `/`, sem consultar `/api/health`; a saúde do NGINX não deve depender da disponibilidade do backend. A implementação também testará duas condições de descoberta:

1. o NGINX deve iniciar quando o Service backend não tiver endpoints prontos;
2. sem backend disponível, `/api/*` deve retornar `502`, enquanto `/` continua pronto.

Se o NGINX não iniciar quando o FQDN não resolver, a configuração dinâmica deverá ser corrigida e testada, não mascarada com uma ordem manual de subida.

### 5.6 HPA

- Usar `autoscaling/v2`.
- Escalar o Deployment backend por CPU.
- Definir `resources.requests.cpu`, pois a utilização percentual depende desse valor.
- Não renderizar `spec.replicas` no Deployment quando o HPA estiver habilitado.
- Quando o HPA estiver desabilitado, permitir uma quantidade fixa por valor do chart.
- Usar como ponto inicial, ainda não validado: mínimo 2, máximo 5 e alvo de 60%.
- Medir o consumo ocioso antes de decidir entre `50m`, `100m` ou outro request de CPU.
- Gerar carga pela porta do frontend para também exercitar o NGINX.
- Preferir um script local em `tests/` a um Job com mais uma imagem. Se for criado algum objeto de carga, ele deverá ficar em `/k8s` e usar uma imagem pública do aluno.

O teste precisa demonstrar scale-up e scale-down. Escala manual não comprova o funcionamento do HPA. Além das métricas, a evidência registrará a coluna `RESTARTS`; qualquer reinício por liveness durante a carga invalida o ensaio até que a causa seja corrigida.

### 5.7 Helm, Namespace e compatibilidade

- Manter um único chart `apiVersion: v2`.
- Declarar o Namespace fora do chart em `k8s/namespace.yaml`, aplicá-lo com `kubectl apply -f k8s/namespace.yaml` e instalar com `--namespace guess-game`, sem `--create-namespace`.
- Usar nomes fixos e admitir uma única release por namespace.
- Usar apenas APIs Kubernetes estáveis: `apps/v1`, `v1` e `autoscaling/v2`.
- Confirmar na OVA o suporte a `persistentVolumeClaimRetentionPolicy` antes da entrega.
- Evitar `lookup` para que `helm template` permaneça determinístico. `lookup` não é exclusivo do Helm 4; a razão para evitá-lo é testabilidade, não compatibilidade.
- Validar o chart tanto com a versão local quanto com a versão disponível na OVA.
- Não manter uma cópia renderizada equivalente dos manifestos do chart.
- Aplicar checksums de ConfigMaps nos pod templates.
- Configurar rollout do backend com `maxSurge: 1`, `maxUnavailable: 0` e readiness funcional.
- Tornar o README explícito: a aplicação é instalada com Helm; `kubectl apply -f k8s/` não é um caminho suportado para o diretório do chart.

Se o Metrics Server da OVA estiver ausente, o artefato exato usado para instalá-lo ficará em `k8s/platform/`, com origem e versão registradas. Não será usado no README um `kubectl apply -f <URL>` não versionado. O add-on do cluster ficará separado do chart da aplicação.

### 5.8 Parâmetros iniciais e medições obrigatórias

| Parâmetro | Valor inicial | Estado antes dos testes |
| --- | --- | --- |
| HPA mínimo / máximo / CPU alvo | `2 / 5 / 60%` | Provisório; medir scale-up e scale-down |
| `requests.cpu` do backend | `50m` | Provisório; medir consumo ocioso |
| Limite de CPU do backend | sem limite inicialmente | Decidir após medir; evitar throttling que distorça o HPA |
| Memória do backend e frontend | a definir | Medir baseline e pico antes de fixar requests/limits |
| Readiness/liveness exec | `timeoutSeconds: 5` | Inicial; chamadas internas limitadas a 2 s |
| Readiness | `failureThreshold: 1` ou `2` | Decidir pela estabilidade observada |
| Liveness | `failureThreshold: 3` ou maior | Ajustar para não reiniciar sob carga válida |
| Período das probes exec | 10 a 30 s | Medir custo de CPU e tempo de recuperação |
| HPA scale-down | 300 s | Declarar em `behavior` e confirmar duração real |
| `terminationGracePeriodSeconds` | 10 s com `STOPSIGNAL SIGINT` | Medir término; ajustar se necessário |
| PVC | `1Gi` | Confirmar espaço suficiente e StorageClass |
| Rollout backend | `maxSurge: 1`, `maxUnavailable: 0` | Decidido, sujeito à validação da readiness |

Os valores que permanecerem provisórios não serão apresentados no README como escolhas comprovadas.

## 6. Estrutura planejada do repositório

```text
README.md
.gitignore                       # inclui .local/
docker/
  Dockerfile.backend
  Dockerfile.frontend
k8s/
  namespace.yaml                  # Namespace guess-game, fora da posse do Helm
  platform/                       # somente se a OVA exigir um add-on, como Metrics Server
  guess-game/
    Chart.yaml
    values.yaml
    templates/
      _helpers.tpl
      secret.yaml
      postgres-service.yaml
      postgres-statefulset.yaml
      backend-configmap.yaml
      backend-service.yaml
      backend-deployment.yaml
      backend-hpa.yaml
      frontend-configmap.yaml
      frontend-deployment.yaml
      frontend-service.yaml
      NOTES.txt
tests/
  smoke.py
  load.py
docs/
  trabalho-pratico-unidade2-kubernetes.pdf
  plano-implementacao.md
  plano-implementacao-revisado.md
  plano-implementacao-final.md
  ambiente-e-evidencias.md
```

O diretório local `.local/` não será enviado ao Git. O Namespace e todos os objetos Kubernetes aplicados estarão em `/k8s`; o chart continuará sendo a única definição dos workloads da aplicação.

## 7. Ordem de implementação

### Etapa 0 — Preparar o repositório e verificar os ambientes

1. Confirmar se o projeto será inicializado nesta pasta ou clonado do repositório remoto informado no plano revisado.
2. Registrar versões, arquitetura, CPU, memória, StorageClass, domínio DNS e Metrics Server no k3d local.
3. Repetir o levantamento na OVA ou na máquina x86 que executará a OVA.
4. Registrar qualquer diferença que altere o chart ou o README.

**Aceite:** repositório Git definido; ambiente local documentado; estratégia concreta de teste na OVA/x86; itens não testados declarados.

### Etapa 1 — Produzir e publicar as imagens

1. Adaptar os Dockerfiles da Unidade I sem alterar o fonte do jogo e incluir `STOPSIGNAL SIGINT` no backend.
2. Publicar frontend e backend para `amd64` e `arm64`.
3. Espelhar PostgreSQL 17.6 na conta do aluno.
4. Inspecionar os manifests multi-arquitetura.
5. Testar pull anônimo em configuração limpa.
6. Executar cada arquitetura no ambiente correspondente, pois inspecionar o manifest não prova que a imagem inicia.

**Aceite:** três imagens públicas, tags versionadas, digests registrados e execução comprovada em arm64 e amd64.

### Etapa 2 — Criar a base do chart

1. Criar e aplicar `k8s/namespace.yaml`.
2. Criar `Chart.yaml`, `values.yaml`, helpers e labels consistentes, com nomes fixos.
3. Implementar o Secret obrigatório com `required` e sem senha padrão.
4. Confirmar `.local/` no `.gitignore`, gerar a senha somente se ausente e validar com `git check-ignore`.
5. Garantir que nomes, seletores e portas sejam estáveis.
6. Executar `helm lint` e `helm template` com `--set-file`, sem publicar a saída que contém o Secret.

**Aceite:** Namespace definido em `/k8s`; chart renderiza somente com senha fornecida; senha ausente do Git; segunda execução da geração não altera o arquivo.

### Etapa 3 — Implantar o PostgreSQL

1. Criar o Service headless.
2. Criar StatefulSet, probes, política explícita de retenção e `volumeClaimTemplates`.
3. Instalar em cluster limpo e aguardar prontidão.
4. Confirmar PVC `Bound`, StorageClass, `reclaimPolicy`, nó do PV e conexão autenticada.
5. Recriar somente o pod e confirmar reutilização do volume.
6. Fornecer uma senha incorreta em ensaio controlado e confirmar que o initContainer produz diagnóstico útil sem expor a senha.

**Aceite:** banco pronto, PVC ligado, política de retenção conferida, erro de autenticação diagnosticável e dados preservados após substituição do pod.

### Etapa 4 — Implantar o backend

1. Criar ConfigMap do script de probes.
2. Criar Deployment com initContainer, startup, readiness e liveness.
3. Criar Service headless backend.
4. Confirmar duas réplicas prontas e dois endereços no EndpointSlice e no DNS.
5. Observar a primeira inicialização sobre banco vazio para identificar a corrida do esquema.

**Aceite:** duas réplicas prontas, sem mudança no jogo, e somente pods prontos publicados pelo Service.

### Etapa 5 — Implantar o frontend

1. Criar ConfigMap do template NGINX.
2. Configurar resolução local, filtro ancorado do `envsubst`, `enableServiceLinks: false`, FQDN e log do upstream.
3. Criar Deployment com probes HTTP em `/` e Service.
4. Executar `nginx -t` dentro do pod.
5. Abrir port-forward e validar `/`, `/maker`, `/breaker` e `/api/health`.
6. Em ensaio separado, deixar o backend sem endpoints, reiniciar o frontend e confirmar que o NGINX sobe, `/` permanece pronto e `/api/*` responde `502`.

**Aceite:** frontend acessível em `http://localhost:8080`, rotas React recarregáveis, proxy funcional e inicialização independente da ordem dos backends.

### Etapa 6 — Validar funcionalidade, balanceamento e falhas

1. Adaptar e executar `tests/smoke.py` pelo port-forward.
2. Fazer chamadas repetidas e confirmar nos logs do NGINX, por meio de `$upstream_addr`, que mais de um backend atendeu.
3. Remover um pod backend e confirmar reposição, tempo de término e continuidade do jogo.
4. Remover o pod frontend e confirmar que o Deployment cria outro pod. O processo de port-forward anterior deve terminar; reabri-lo explicitamente e repetir o smoke test.
5. Criar uma partida, reiniciar apenas o pod PostgreSQL e acompanhar:
   - janela entre a falha do banco e a retirada dos endpoints;
   - backend fora dos endpoints enquanto o banco estiver indisponível;
   - resposta `502` do NGINX quando não houver endpoint pronto;
   - liveness reiniciando os containers depois que detectar o banco mais novo;
   - retorno automático dos pods à readiness;
   - partida anterior ainda acessível, sem comando manual no backend.
6. Se logs do backend forem coletados, remover a linha que contém `DB_PASSWORD`. Sanitizar todas as evidências antes de salvá-las em `docs/`.

**Aceite:** smoke test passa; balanceamento aparece nos logs do NGINX; frontend, backend e banco se recuperam nos cenários previstos; o port-forward é reaberto quando seu pod é substituído; nenhum artefato contém a senha.

### Etapa 7 — Medir e validar o HPA

1. Confirmar `kubectl top nodes` e `kubectl top pods`.
2. Medir CPU ociosa com duas réplicas.
3. Ajustar requests, alvo, limites e probes com base na medição.
4. Gerar carga limitada e reproduzível pelo frontend.
5. Registrar CPU, réplicas desejadas/prontas e `RESTARTS` antes, durante e depois da carga.
6. Confirmar nos logs do NGINX que novas réplicas receberam tráfego.
7. Confirmar que nenhum pod reiniciou por falha de liveness durante carga válida.
8. Logo após a janela de carga, consultar `kubectl get events -n guess-game --field-selector reason=Unhealthy`. Como os eventos têm retenção limitada e `reason=Unhealthy` reúne falhas de readiness e liveness, comparar com o estado anterior ao teste e examinar a mensagem de cada evento para confirmar que não surgiu falha de readiness durante a carga válida.
9. Encerrar a carga e aguardar o retorno ao mínimo.

**Aceite:** scale-up e scale-down reais, sem reinícios por liveness nem retirada de endpoints por readiness durante carga válida, com comandos, eventos, duração e valores registrados.

### Etapa 8 — Validar atualização e ciclo de vida dos dados

1. Publicar ou selecionar uma segunda tag compatível e registrar seu digest esperado.
2. Executar `helm upgrade` com `--set-file database.password=.local/db-password` e acompanhar o rollout. Não usar `--reuse-values`.
3. Confirmar com `kubectl get pods -o jsonpath='{..imageID}'` que os pods atualizados executam o digest da segunda tag.
4. Se o frontend for substituído, reabrir o port-forward depois do rollout e repetir o smoke test.
5. Confirmar o tempo de término dos pods e que uma partida criada antes da atualização continua válida.
6. Executar `helm uninstall guess-game --namespace guess-game`, sem remover Namespace, PVC ou arquivo local da senha.
7. Reinstalar com a release padronizada, o mesmo namespace, nomes fixos, usuário, banco e senha; reabrir o port-forward e confirmar acesso à partida anterior.
8. Testar separadamente a remoção destrutiva nesta ordem: executar `helm uninstall`; aguardar o término do pod `postgres-0`; excluir o PVC; opcionalmente excluir o Namespace; somente então apagar `.local/db-password`.

**Aceite:** digest da segunda imagem comprovado nos pods; upgrade e reinstalação preservam dados; port-forward reaberto após substituição do frontend; senha obrigatória em todos os comandos Helm; remoção destrutiva executada na ordem documentada.

### Etapa 9 — Ensaiar a entrega

1. Criar um cluster k3d novo.
2. Clonar o repositório em diretório limpo.
3. Seguir somente o README, sem consultar os planos e sem fazer correções improvisadas.
4. Repetir preferencialmente na OVA ou em máquina x86 compatível.
5. Registrar os resultados reais em `docs/ambiente-e-evidencias.md`.

**Aceite:** instalação, acesso, smoke test, HPA, recuperação e atualização funcionam apenas com o README. Qualquer limitação restante é declarada.

## 8. Conteúdo mínimo do README

- objetivo e arquitetura;
- tabela dos componentes instalados;
- versões e ambientes testados;
- pré-requisitos;
- criação ou seleção do cluster k3d;
- aplicação de `k8s/namespace.yaml`;
- verificação de Metrics Server e, somente se necessário, instalação pelo artefato versionado em `k8s/platform/`;
- geração idempotente do arquivo local da senha, risco de `git clean -x` e verificação do `.gitignore`;
- instalação e upgrade com Helm, sempre usando `--set-file`;
- aviso de que logs do backend e comandos Helm/Kubernetes de inspeção podem revelar a senha;
- port-forward, URL do navegador e aviso de que o comando termina quando o pod frontend selecionado é substituído;
- reabertura do port-forward depois de exclusão, reinício ou upgrade do frontend;
- modo de jogar e smoke test;
- observação do balanceamento;
- geração de carga e observação do HPA;
- testes de recuperação;
- atualização por tag de imagem;
- desinstalação preservando dados;
- reinstalação com o mesmo PVC e senha;
- remoção completa na ordem: uninstall, término do PostgreSQL, PVC, Namespace opcional e arquivo local da senha;
- manutenção e publicação das imagens em seção separada do roteiro do avaliador;
- origem do código do jogo, origem da imagem PostgreSQL e digests entregues;
- declaração de uso de IA, seguindo o padrão da Unidade I.

Se o navegador estiver dentro da VM, ele acessará `localhost:8080`. Se o acesso ocorrer a partir do host, o README deverá explicar a exposição da porta e os riscos de usar `--address 0.0.0.0`.

## 9. Critério final de conclusão

O projeto estará pronto somente quando houver evidência de todos os itens abaixo:

- [ ] jogo original preservado, sem alterações no fonte;
- [ ] imagens públicas e executáveis em `amd64` e `arm64`;
- [ ] todos os objetos Kubernetes definidos em `/k8s`, incluindo o Namespace e qualquer add-on necessário;
- [ ] senha ausente do Git, geração idempotente e template protegido por `required`;
- [ ] nenhuma evidência ou log publicado contém `DB_PASSWORD`;
- [ ] chart válido em versão de Helm compatível com a OVA;
- [ ] frontend acessível pela porta documentada e probes próprias funcionando;
- [ ] substituição do pod frontend recuperada e port-forward reaberto;
- [ ] NGINX inicia sem endpoints backend e responde `502` somente nas rotas `/api` nessa condição;
- [ ] NGINX balanceando pelo menos dois backends prontos;
- [ ] PostgreSQL persistente;
- [ ] substituição de pod backend recuperada;
- [ ] reinício do PostgreSQL recuperado sem intervenção manual no backend;
- [ ] partida anterior preservada depois do reinício do banco;
- [ ] HPA aumentando e reduzindo réplicas por CPU, sem reinício por liveness nem evento novo de readiness `Unhealthy` durante carga válida;
- [ ] término dos pods ocorre dentro do período medido com o sinal escolhido;
- [ ] upgrade por tag e `--set-file`, com o novo digest comprovado e sem perda dos jogos;
- [ ] uninstall/install preservando dados nas condições documentadas;
- [ ] remoção destrutiva testada na ordem segura, sem PVC preso em `Terminating`;
- [ ] README executado do início ao fim em ambiente limpo;
- [ ] teste final na OVA ou limitação explicitamente declarada.

## 10. Resultado da revisão cruzada e consenso

O parecer posterior do Claude foi aceito como **aprovado com ajustes**. As divergências foram resolvidas assim:

| Divergência | Decisão |
| --- | --- |
| Nomes dos objetos | Nomes fixos e uma release por namespace; README padroniza a release `guess-game` |
| Namespace | `k8s/namespace.yaml`, aplicado antes do chart e preservado no uninstall |
| Rotação de senha | Fora do escopo; remover instruções parciais que poderiam derrubar o serviço |
| Readiness dependente do banco | Aceita conscientemente: durante indisponibilidade, `/api` retorna `502` em vez de encaminhar a pods sabidamente inválidos |
| Término do Flask | `STOPSIGNAL SIGINT` como decisão inicial, obrigatoriamente validada por medição no k3d e na OVA |
| Forma de instalação | Helm é o único caminho suportado; não versionar YAML renderizado duplicado |

Foram incorporados os riscos de senha nos logs e no armazenamento da release Helm, geração não destrutiva do arquivo local, `required`, `--set-file` também no upgrade, timeouts explícitos, diagnóstico do initContainer, retenção declarada do PVC, probes próprias do frontend, teste do NGINX sem endpoints e tabela de parâmetros pendentes de medição.

Duas formulações do parecer foram ajustadas:

- o filtro do `envsubst` é defesa adicional contra nomes presentes no ambiente, especialmente service links; variáveis NGINX sem homônima no ambiente não seriam substituídas pelo script oficial;
- a principal janela de respostas `500` ocorre entre a falha do banco e a primeira readiness que retira o endpoint. Depois que todos os endpoints saem, a resposta esperada é `502` até a recuperação.

A diferença entre Docker `29.9.3` no plano revisado e `29.10.2` neste documento representa medições feitas em momentos diferentes. A versão válida para cada ensaio será sempre registrada com data no documento de evidências.

A revisão final do Claude não encontrou problema anterior sem tratamento nem bloqueio arquitetural. Os últimos ajustes também foram incorporados: distinção entre logs do NGINX e do backend, recuperação do pod frontend com reabertura do port-forward, ausência de eventos novos de readiness durante o HPA, comprovação do `imageID` após upgrade e ordem segura da remoção destrutiva.

O consenso de planejamento está alcançado. Permanecem abertos somente resultados que exigem execução: valores finais de recursos e probes, suporte da OVA, comportamento do `STOPSIGNAL`, StorageClass, Metrics Server, HPA e testes de resiliência.

## 11. Referências técnicas usadas na decisão

- Enunciado da Unidade II: `docs/trabalho-pratico-unidade2-kubernetes.pdf`.
- Enunciado da Unidade I: `../atv1-guess_game/docs/Trabalho_Pratico_Unidade1_Docker.pdf`.
- Implementação anterior: `../atv1-guess_game/healthcheck/backend.py`, `nginx/default.conf`, Dockerfiles e `tests/smoke.py`.
- Código do jogo que imprime a configuração: <https://github.com/fams/guess_game/blob/2c159435e19104f7453e2e6001373ba891487de1/guess/__init__.py>.
- NGINX upstream `resolve`: <https://nginx.org/en/docs/http/ngx_http_upstream_module.html#server>.
- Script de resolvers da imagem oficial NGINX: <https://github.com/nginx/docker-nginx/blob/master/entrypoint/15-local-resolvers.envsh>.
- Script de templates da imagem oficial NGINX: <https://github.com/nginx/docker-nginx/blob/master/entrypoint/20-envsubst-on-templates.sh>.
- Função Helm `required`: <https://helm.sh/docs/howto/charts_tips_and_tricks/#using-the-required-function>.
- Probes Kubernetes: <https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/>.
- Retenção de PVC em StatefulSet: <https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/#persistentvolumeclaim-retention>.
- Funcionamento do HPA: <https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/#how-does-a-horizontalpodautoscaler-work>.
- Semântica de sinais para PID 1 em namespace: <https://man7.org/linux/man-pages/man7/pid_namespaces.7.html>.
- Dockerfile `STOPSIGNAL`: <https://docs.docker.com/reference/dockerfile/#stopsignal>.

## 12. Fluxo de implementação, revisão e confirmações

### Responsabilidades

- **Implementação:** Kiro na sessão de execução, seguindo este plano e sem alterar o fonte do Guess Game.
- **Code review independente:** Claude em uma sessão nova, sem editar arquivos durante a revisão.
- **Decisões e ações externas:** o usuário autoriza publicações, autenticações, criação de repositórios, operações de cluster e remoção de dados.

### Checkpoints obrigatórios

#### Checkpoint A — Dockerfiles antes da publicação

Depois de criar e validar localmente os Dockerfiles, mas antes de qualquer push para o Docker Hub, o Claude revisará:

- aderência às versões Node 18, Python 3.12 e NGINX 1.28;
- ausência de alterações no fonte do jogo;
- build multi-arquitetura;
- `REACT_APP_BACKEND_URL=/api`;
- `STOPSIGNAL SIGINT` e processo PID 1;
- conteúdo das imagens e ausência de credenciais.

Nenhuma tag definitiva será publicada antes da aprovação desse checkpoint. Se houver correção, ela será aplicada e validada localmente antes do push.

#### Checkpoint B — Secret, PostgreSQL e persistência

Depois de implementar o Secret, o Service headless, o StatefulSet e o PVC, mas antes de avançar para os testes integrados, o Claude revisará:

- uso de `required` e `--set-file`;
- ausência de senha no Git;
- nomes fixos e seletores;
- initContainer e diagnóstico de autenticação;
- `persistentVolumeClaimRetentionPolicy`;
- condições de reutilização e remoção do PVC;
- compatibilidade com a versão Kubernetes da OVA.

#### Checkpoint C — Revisão final

Depois da implementação completa e dos testes, o Claude revisará o diff integral contra este plano e os enunciados. A revisão incluirá Dockerfiles, chart, NGINX, probes, HPA, testes, README e evidências sanitizadas.

### Material enviado a cada revisão

- hash do commit ou diff exato da mudança;
- arquivos relevantes disponíveis no workspace;
- saída de `helm lint` quando já houver chart;
- resumo dos testes executados, com comandos e resultados;
- evidências sanitizadas;
- limitações ou itens ainda não executados.

Não serão enviados logs brutos do backend, saída de `helm template` com a senha, Secrets, variáveis de ambiente ou comandos Helm que revelem os values privados.

### Ações que exigem confirmação do usuário

Antes de executar qualquer item abaixo, a implementação deve parar e pedir autorização explícita:

- `docker login`;
- push ou publicação de imagens no Docker Hub;
- criação do repositório no GitHub e primeiro push;
- criação ou exclusão de cluster;
- exclusão de Namespace, PVC, PV ou outros dados;
- remoção do arquivo `.local/db-password`;
- qualquer alteração no `.gitignore` depois que `.local/db-password` existir.

Commits locais, builds locais, renderização segura do chart, testes não destrutivos e edição dos arquivos planejados podem prosseguir dentro do escopo aprovado. Tags publicadas não serão sobrescritas; uma correção posterior usará uma nova tag.
