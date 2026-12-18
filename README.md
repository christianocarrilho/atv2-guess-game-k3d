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
| Python 3, só para os testes | Pacote `python3` da distribuição ou <https://www.python.org/downloads/> |

- Os comandos usam shell POSIX (`sh`/`bash`). Execute-os no Linux, no macOS, no WSL2 ou no Git Bash do Windows. PowerShell e cmd não são suportados. No Windows, se `python3` não existir, use `python` ou `py`.
- Use um kubectl no máximo uma versão *minor* distante do servidor. Com o k3s 1.35 do k3d 5.9, use kubectl de 1.34 a 1.36.
- No Fedora e em outras distribuições que trazem Podman, instale o Docker Engine oficial. O pacote `podman-docker` cria um comando `docker` que na verdade é o Podman, e o suporte do k3d a ele é experimental.
- A porta 8080 do computador deve estar livre.

## Executar

### 1. Obter o projeto

```sh
git clone https://github.com/christianocarrilho/atv2-guess-game-k3d.git
cd atv2-guess-game-k3d
```

### 2. Criar o cluster k3d

```sh
k3d cluster create guess-game --wait
kubectl config use-context k3d-guess-game
kubectl get nodes
```

### 3. Instalar a aplicação

```sh
helm upgrade --install guess-game k8s/guess-game \
  --namespace guess-game --create-namespace \
  --wait --timeout 5m
kubectl get pods --namespace guess-game
```

A instalação leva cerca de 1 a 2 minutos, porque as imagens são baixadas na primeira vez. Ao final, os quatro pods ficam `Running`: `postgres-0`, dois `backend` e um `frontend`. Um dos backends pode mostrar 1 reinício, o que é esperado, como explicado em [Comportamentos conhecidos](#comportamentos-conhecidos).

### 4. Acessar o jogo

Em um terminal dedicado, que deve ficar aberto:

```sh
kubectl --namespace guess-game port-forward service/frontend 8080:80
```

Abra **<http://localhost:8080>**.

1. Em **Maker**, informe uma palavra secreta e envie. Guarde o ID do jogo exibido.
2. Em **Breaker**, informe o ID e tente adivinhar. O jogo responde quantas letras estão na posição certa, ou `Correct` quando você acerta.

### 5. Teste automático (opcional)

Com o port-forward aberto, em outro terminal:

```sh
python3 tests/smoke.py http://localhost:8080
```

O teste verifica a página React, as rotas `/maker` e `/breaker`, o `/api/health` pelo NGINX e o fluxo de criar uma partida, errar e acertar. A saída esperada termina com `Guess Game smoke test passed through the frontend`.

## Escala automática (HPA)

O HPA mantém o backend entre 2 e 5 réplicas, com alvo de 60% da CPU solicitada (`requests.cpu: 50m`). As métricas vêm do Metrics Server, que já vem instalado no k3s. Logo depois da instalação, a coluna `TARGETS` pode mostrar `<unknown>` por até 2 minutos, até a primeira coleta.

Em um terminal, acompanhe:

```sh
kubectl get hpa,pods --namespace guess-game --watch
```

Com o port-forward aberto, gere carga em outro terminal:

```sh
python3 tests/load.py http://localhost:8080 --rate 400 --duration 90
```

O script envia 400 requisições por segundo, durante 90 segundos, para `/api/health` através do NGINX. A saída esperada termina com `errors=0`.

O que esperar: em menos de 1 minuto, o HPA aumenta as réplicas. No ensaio de referência, foi de 2 para 5. Em computadores mais rápidos ou mais lentos, o número pode variar entre 3 e 5. Depois do fim da carga, o HPA espera a janela de estabilização de 300 segundos e volta a 2 réplicas, em cerca de 5 a 6 minutos.

A vazão é limitada de propósito. O servidor de desenvolvimento do Flask, usado pelo jogo original, fecha a conexão após cada resposta. Cada conexão fechada ocupa uma porta local do pod do NGINX por cerca de 60 segundos. Sem limite de vazão, alguns milhares de requisições por segundo esgotam essas portas, e o NGINX passa a responder com erro. A vazão de 400 req/s escala o HPA com folga e fica bem abaixo desse limite.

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

Remover a aplicação mantendo os dados (o Namespace e o PVC permanecem):

```sh
helm uninstall guess-game --namespace guess-game
```

Remover tudo, inclusive os dados:

```sh
k3d cluster delete guess-game
```

## Comportamentos conhecidos

Os três comportamentos abaixo vêm do código original do jogo, que não foi alterado.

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
| macOS, Apple Silicon (nó arm64), Docker 29.10.2, k3d 5.9.0, k3s 1.35.5+k3s1, kubectl 1.36.1, Helm 4.3.3 | Instalação, jogo pelo navegador, smoke test, HPA de 2 para 5 e de volta a 2 com 0 erros na carga, e recuperação após o reinício do PostgreSQL com os dados preservados |

O chart também foi validado (lint e renderização) com o Helm 3.17.3.

## Uso de IA

O projeto foi desenvolvido por **Christiano Henrique Carrilho Lopes da Silva** com apoio de assistentes de IA. Codex foi usado na elaboração do plano inicial. Kiro foi usado na implementação e validação. Claude foi usado em revisões, correções e validações. Todas as decisões, comandos externos e publicações foram supervisionados pelo autor.
