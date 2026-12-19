# Guess Game no Kubernetes com k3d

Reimplementação em Kubernetes da atividade Guess Game da Unidade I: PostgreSQL com volume persistente, backend Flask com duas ou mais réplicas e escala automática (HPA), e NGINX servindo o frontend React e balanceando as chamadas entre os backends. A instalação usa um chart Helm em [`k8s/guess-game`](k8s/guess-game/).

O código do jogo não foi alterado. As imagens usam o commit [`2c159435e19104f7453e2e6001373ba891487de1`](https://github.com/fams/guess_game/tree/2c159435e19104f7453e2e6001373ba891487de1) do repositório original e já estão publicadas no Docker Hub. Não é preciso construir nenhuma imagem.

## Pré-requisitos

| Ferramenta | Instalação oficial |
| --- | --- |
| Docker Engine ou Docker Desktop | <https://docs.docker.com/engine/install/> |
| k3d 5 | <https://k3d.io/> |
| kubectl | <https://kubernetes.io/docs/tasks/tools/> |
| Helm 3 ou 4 | <https://helm.sh/docs/intro/install/> |
| Python 3.9 ou superior, sem pacotes extras | Pacote `python3` da distribuição ou <https://www.python.org/downloads/> |

- Os comandos usam shell POSIX (`sh`/`bash`). Execute-os no Linux, no macOS, no WSL2 ou no Git Bash do Windows. PowerShell e cmd não são suportados. Execute todos os comandos no mesmo ambiente, com acesso ao Docker.
- Use um kubectl no máximo uma versão *minor* distante do servidor. Com o k3s 1.35 do k3d 5.9, use kubectl de 1.34 a 1.36.
- No Fedora e em outras distribuições que trazem Podman, instale o Docker Engine oficial. O pacote `podman-docker` cria um comando `docker` que na verdade é o Podman, e o suporte do k3d a ele é experimental.
- A porta 8080 do computador deve estar livre.

## Executar

Com o Docker em execução, clone o repositório e inicie o jogo. Se você já tem esta versão do projeto, execute apenas a última linha na raiz do repositório.

```sh
git clone https://github.com/christianocarrilho/atv2-guess-game-k3d.git
cd atv2-guess-game-k3d
python3 executar.py
```

**Na OVA com um cluster k3d existente**, consulte `kubectl config get-contexts` e use `python3 executar.py iniciar --contexto k3d-curso` no lugar da última linha, substituindo `k3d-curso` pelo contexto correto. Use o mesmo argumento `--contexto` no teste de HPA. O cluster deve ter a StorageClass padrão e o Metrics Server do k3s.

Aguarde **Jogo disponível** e mantenha o terminal aberto. A primeira instalação depende do download das imagens. Abra [http://127.0.0.1:8080](http://127.0.0.1:8080) no computador ou VM onde executou o comando.

1. Em **Maker**, envie uma palavra e copie o ID da partida.
2. Em **Breaker**, use o ID e tente outra palavra. Em seguida, informe a palavra correta e confira a resposta `Correct`.

O instalador cria ou reutiliza o cluster local `guess-game`, aguarda a API e os nós, instala ou atualiza a aplicação via Helm e abre o port-forward local. Antes de anunciar sucesso, verifica a API pelo NGINX, cria uma partida de teste, erra e acerta a palavra e aguarda duas réplicas prontas e métricas de CPU válidas no HPA. Cada execução cria uma partida de teste.

**Ctrl+C** encerra o acesso local. O cluster e os dados permanecem. Para reabrir, repita o comando de início. Se a porta 8080 estiver ocupada, encerre o port-forward anterior. Em caso de falha, confira o diagnóstico e os eventos com `kubectl --context k3d-guess-game -n guess-game get events --sort-by=.metadata.creationTimestamp`. Na OVA, ajuste o contexto.

## Demonstrar a escala automática

Com o jogo disponível, abra um segundo terminal na raiz do projeto e execute:

```sh
python3 executar.py hpa
```

O teste valida uma partida e gera carga por 90 segundos em `/api/health` pelo frontend, com alvo de 400 requisições por segundo. O HPA usa 60% da CPU solicitada (50m por backend) e controla de 2 a 5 réplicas. O terminal mostra utilização, réplicas prontas e desejadas. Após a carga, a janela de estabilização de 60 segundos evita a redução imediata. O tempo total varia com a máquina e a coleta de métricas.

O teste exige zero erros HTTP ou de conexão, mais de duas réplicas prontas sob carga e retorno a duas. O pico depende da máquina. Para repetir apenas o teste funcional, use `python3 tests/smoke.py http://127.0.0.1:8080`.

## Comandos manuais de referência

O instalador automatiza as etapas abaixo e acrescenta esperas e verificações. Para inspecionar a instalação local em outro terminal:

```sh
kubectl --context k3d-guess-game -n guess-game get pods,services,pvc,hpa
kubectl --context k3d-guess-game -n guess-game logs deployment/frontend --tail=20
```

Para instalar manualmente em um ambiente limpo, sem executar o instalador:

```sh
k3d cluster create guess-game --wait
kubectl config use-context k3d-guess-game
kubectl wait --for=condition=Ready nodes --all --timeout=180s
helm upgrade --install guess-game k8s/guess-game --namespace guess-game --create-namespace --wait --timeout 5m
kubectl -n guess-game port-forward service/frontend 8080:80
```

## Componentes

```text
navegador ── kubectl port-forward ──► Service frontend (ClusterIP :80)
                                            │
                                            ▼
                                  Deployment frontend (NGINX + React)
                                            │ /api/* → remove o prefixo e balanceia
                                            ▼
                                  Service headless backend (:5000)
                                            │
                     ┌──────────────────────┼──────────────────────┐
                     ▼                      ▼                      ▼
                  pod Flask              pod Flask        pods extras do HPA
                     └──────────────────────┼──────────────────────┘
                                            ▼
                                  Service headless postgres (:5432)
                                            │
                                            ▼
                         StatefulSet postgres (1 pod) ── PVC data-postgres-0
```

| Componente | Objeto Kubernetes | Nome | Função |
| --- | --- | --- | --- |
| Isolamento | Namespace | `guess-game` | Contém todos os recursos da aplicação. É criado pelo `--create-namespace` |
| Credenciais | Secret | `guess-game-db` | Nome do banco, usuário e senha, usados pelo PostgreSQL e pelo Flask |
| Banco | StatefulSet | `postgres` | PostgreSQL 17.6 com uma réplica |
| Armazenamento | PersistentVolumeClaim | `data-postgres-0` | 1 GiB na StorageClass padrão do k3s (`local-path`) |
| DNS do banco | Service headless | `postgres` | Nome estável para o backend se conectar |
| API | Deployment | `backend` | Aplicação Flask do jogo, sem alteração no código |
| DNS da API | Service headless | `backend` | Publica no DNS somente os pods prontos, para o NGINX |
| Escala | HorizontalPodAutoscaler | `backend` | De 2 a 5 réplicas por utilização de CPU |
| Probe do backend | ConfigMap | `backend-probe` | Script da liveness probe, explicada abaixo |
| Interface e proxy | Deployment | `frontend` | React compilado servido pelo NGINX 1.28 |
| Configuração do NGINX | ConfigMap | `frontend-nginx` | Proxy reverso e balanceamento |
| Acesso | Service ClusterIP | `frontend` | Porta 80 usada pelo port-forward |

### Decisões de projeto

- **Balanceamento no NGINX.** Como na Unidade I, quem distribui as chamadas entre os backends é o NGINX, em round-robin. O Service `backend` é headless, então o DNS devolve o IP de cada pod pronto. O NGINX consulta esse DNS a cada 5 segundos (`resolver ... valid=5s` e `server ... resolve`) e passa a incluir as réplicas criadas pelo HPA. O log do frontend registra o destino de cada chamada: `kubectl logs --namespace guess-game deployment/frontend`.
- **Persistência.** Os dados do PostgreSQL ficam no PVC criado pelo `volumeClaimTemplates` do StatefulSet, com política `Retain`. O PVC sobrevive à recriação do pod e ao `helm uninstall`.
- **Recuperação automática.** Os Deployments e o StatefulSet recriam qualquer pod apagado e reiniciam qualquer container que pare. Há um caso a mais: o jogo abre uma única conexão com o PostgreSQL ao iniciar e nunca reconecta. Se o banco reiniciar, o backend continua vivo, mas com a conexão quebrada. A liveness probe do backend (`k8s/guess-game/files/backend_probe.py`) compara o horário de início do PostgreSQL com o do processo Flask. Se o banco iniciou depois, a probe falha, e o kubelet reinicia somente aquele container, que abre uma conexão nova.
- **Probes leves.** A readiness probe do backend é uma chamada HTTP a `/health`. A liveness probe precisa executar um script Python a cada 15 segundos. Esse consumo de CPU entra na conta do HPA, por isso a frequência é baixa. Sem carga, cada backend usa cerca de 4m de CPU, menos de 10% do alvo.
- **Imagens fixadas por digest.** O chart referencia cada imagem por tag e digest (`k8s/guess-game/values.yaml`), garantindo que o avaliador execute exatamente as imagens testadas.
- **Senha.** A senha do banco é fixa no `values.yaml`, como na Unidade I. É uma configuração de ambiente local, não de produção.

## Atualizar uma versão

Para os comandos manuais de manutenção, confirme o contexto com `kubectl config current-context` e selecione o cluster do jogo antes de prosseguir.

Cada imagem é definida por tag e digest em `k8s/guess-game/values.yaml`. Para trocar a versão de um componente, altere os dois valores e aplique com `helm upgrade`. O Kubernetes substitui os pods aos poucos (rolling update), e os dados do PVC são mantidos.

Exemplo com as duas versões publicadas do backend. Volte para a `1.0.0`:

```sh
helm upgrade guess-game k8s/guess-game --namespace guess-game \
  --set images.backend.tag=1.0.0 \
  --set images.backend.digest=sha256:1b203427d4030c69237c900cf8566a51f3619c8aabb15d320e573595acec9ac1 \
  --wait --timeout 5m
```

E retorne para a `1.0.1`, que é a versão padrão do chart:

```sh
helm upgrade guess-game k8s/guess-game --namespace guess-game \
  --reset-values --wait --timeout 5m
```

O `--reset-values` é necessário. Sem ele, um `helm upgrade` sem `--set` reaproveita os valores da instalação anterior, e o backend continuaria na `1.0.0`.

Para conferir a versão em execução, compare o digest com a tabela de [Imagens publicadas](#imagens-publicadas):

```sh
kubectl get pods --namespace guess-game \
  --selector app.kubernetes.io/component=backend \
  --output jsonpath='{range .items[*]}{.metadata.name}{"  "}{.status.containerStatuses[0].imageID}{"\n"}{end}'
```

Partidas criadas antes da troca continuam disponíveis. No PostgreSQL, troque apenas por versões da mesma série principal (17.x). Uma mudança de versão principal exige migração dos dados.

## Remover

Encerre o instalador com Ctrl+C. Para remover a aplicação local mantendo o namespace e o PVC, execute:

```sh
helm uninstall guess-game --kube-context k3d-guess-game --namespace guess-game
```

Para excluir o cluster local dedicado e todos os seus dados, execute o comando abaixo. Não exclua o cluster compartilhado da OVA.

```sh
k3d cluster delete guess-game
```

## Comportamentos conhecidos

Durante a inicialização e a recuperação, alguns estados são temporários.

- **Um reinício na primeira instalação.** Com o banco vazio, as duas réplicas executam ao mesmo tempo o `CREATE TABLE IF NOT EXISTS` do jogo, e uma delas pode terminar com `duplicate key value violates unique constraint`. O Kubernetes a reinicia, e ela sobe normalmente.
- **`502` nos primeiros segundos.** Logo depois da instalação, as chamadas `/api` podem responder `502` por alguns segundos, até a próxima consulta de DNS do NGINX incluir os backends. Aguarde alguns segundos e tente de novo.
- **Reinício do PostgreSQL.** Se o pod do banco reiniciar, as chamadas `/api` falham com `500` ou `502` até a liveness probe reiniciar os backends. Isso leva até cerca de 1 minuto, e o sistema volta sozinho, com os dados preservados.

## Imagens publicadas

| Imagem | Tag | Digest do índice multiarquitetura |
| --- | --- | --- |
| `christianocarrilho/guess-game-backend` | `1.0.1` | `sha256:74a16db53e159af6951a2b2e8c140910cffde01abff655c9ffa9313b53ca037f` |
| `christianocarrilho/guess-game-frontend` | `1.0.0` | `sha256:3f17f7f403f08d5af6c6353e753c1c0914dace709c9a4ca3a6c8d1229201fefb` |
| `christianocarrilho/postgres` | `17.6` | `sha256:8185e38538b17b269c276616957339424429fdea8247449c06c860908a74175a` |

As três oferecem `linux/amd64` e `linux/arm64` e podem ser baixadas sem login. A imagem do PostgreSQL é uma cópia, sem rebuild, da oficial `postgres:17.6` (índice `sha256:00bc86618629af00d2937fdc5a5d63db3ff8450acf52f0636ec813c7f4902929`).

### Manutenção das imagens

Não é necessária para executar ou avaliar o projeto. O `docker-bake.hcl` constrói o backend e o frontend para as duas arquiteturas, a partir do commit fixo do jogo:

```sh
docker login -u christianocarrilho
BUILD_REVISION=$(git rev-parse HEAD) VERSION=1.0.2 docker buildx bake --push
```

Use sempre uma tag nova. Tags publicadas não são sobrescritas.

## Ambientes testados

| Ambiente | Resultado |
| --- | --- |
| macOS, Apple Silicon (nó arm64), Docker 29.10.2, k3d 5.9.0, k3s 1.35.5+k3s1, kubectl 1.36.1, Helm 4.3.3 | Instalação limpa, partida pelo frontend via HTTP, HPA de 2 para 5 e de volta a 2, 35.992 requisições em 90 s sem erros, mesma partida recuperada após recriar o pod do PostgreSQL |

O chart também foi validado (lint e renderização) com o Helm 3.17.3.

## Uso de IA

O projeto foi desenvolvido por **Christiano Henrique Carrilho Lopes da Silva** com apoio de assistentes de IA. Codex foi usado no planejamento, na automação da instalação e na validação. Kiro foi usado na implementação e validação. Claude foi usado em revisões, correções e validações. Todas as decisões, comandos externos e publicações foram supervisionados pelo autor.
