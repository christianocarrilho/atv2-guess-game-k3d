# Guess Game no Kubernetes com k3d

Reimplementação da atividade Guess Game da Unidade I em Kubernetes. O projeto usa k3d, Helm, PostgreSQL persistente, NGINX como frontend e proxy reverso, duas ou mais réplicas Flask e HPA por utilização de CPU.

O código original do jogo não foi alterado. As imagens usam o commit fixo [`2c159435e19104f7453e2e6001373ba891487de1`](https://github.com/fams/guess_game/tree/2c159435e19104f7453e2e6001373ba891487de1).

## Arquitetura

```text
navegador
   │
   │ kubectl port-forward service/frontend 8080:80
   ▼
Service frontend (ClusterIP :80)
   │
   ▼
Deployment frontend (NGINX 1.28 + React)
   │  /api/* → remove o prefixo e balanceia entre endpoints prontos
   ▼
Service headless backend (:5000)
   │
   ├── pod Flask
   ├── pod Flask
   └── pods adicionais controlados pelo HPA
              │
              ▼
Service headless postgres (:5432)
              │
              ▼
StatefulSet postgres (1 pod) ── PVC data-postgres-0
```

## Componentes

| Componente | Objeto | Nome | Função |
| --- | --- | --- | --- |
| Isolamento | Namespace | `guess-game` | Contém todos os recursos da aplicação |
| Credenciais | Secret | `guess-game-db` | Banco, usuário e senha fornecida localmente |
| Banco | StatefulSet | `postgres` | PostgreSQL 17.6 com uma réplica |
| Armazenamento | PVC | `data-postgres-0` | Dados em 1 GiB pela StorageClass padrão |
| DNS do banco | Service headless | `postgres` | Nome estável e endpoint somente quando pronto |
| API | Deployment | `backend` | Aplicação Flask sem alteração no fonte |
| DNS da API | Service headless | `backend` | Publica somente pods prontos para o NGINX |
| Escala | HPA | `backend` | 2 a 5 réplicas, alvo inicial de 60% de CPU |
| Interface e proxy | Deployment | `frontend` | React servido pelo NGINX 1.28 |
| Acesso | Service ClusterIP | `frontend` | Porta 80 usada pelo port-forward |

Todos os objetos usados para aplicar a aplicação estão em [`k8s/`](k8s/). O Namespace fica fora da posse do Helm para sobreviver a `helm uninstall`.

## Imagens publicadas

O avaliador não precisa reconstruir imagens nem entrar no Docker Hub.

| Imagem | Tag | Digest do índice multi-arquitetura |
| --- | --- | --- |
| `christianocarrilho/guess-game-backend` | `1.0.1` | `sha256:74a16db53e159af6951a2b2e8c140910cffde01abff655c9ffa9313b53ca037f` |
| `christianocarrilho/guess-game-frontend` | `1.0.0` | `sha256:3f17f7f403f08d5af6c6353e753c1c0914dace709c9a4ca3a6c8d1229201fefb` |
| `christianocarrilho/postgres` | `17.6` | `sha256:8185e38538b17b269c276616957339424429fdea8247449c06c860908a74175a` |

As três referências oferecem `linux/amd64` e `linux/arm64` e foram verificadas por acesso anônimo.

O PostgreSQL é um espelho sem rebuild da imagem oficial `postgres:17.6`. O índice oficial usado foi `sha256:00bc86618629af00d2937fdc5a5d63db3ff8450acf52f0636ec813c7f4902929`. O índice do espelho difere porque contém somente as plataformas necessárias e seus attestations. Os manifests das plataformas são idênticos aos oficiais:

- amd64: `sha256:b86568d3e0fe1dfaeff52714f9da36f206a30e4c49131b82bf96982d78627409`;
- arm64: `sha256:ac74e8c63c516b1f81fbaaede0663981399f80e42369431136b2455557f8547b`.

## Pré-requisitos

- Docker;
- k3d 5;
- kubectl;
- Helm 3 ou 4;
- OpenSSL;
- Python 3 para os testes locais.

Os comandos deste README usam shell POSIX (`sh`/`bash`). Execute-os no Linux, no macOS, no WSL2 ou no Git Bash do Windows. PowerShell e cmd não são suportados. O Git Bash já inclui o OpenSSL. No Windows, se `python3` não existir ou abrir a Microsoft Store, use `python` ou `py` nos comandos de teste.

Versões usadas no desenvolvimento:

| Ferramenta | Versão |
| --- | --- |
| Docker Engine | 29.10.2 |
| Docker Buildx | 0.39.0 |
| k3d | 5.9.0 |
| k3s local | 1.35.5+k3s1 |
| kubectl | 1.36.1 |
| Helm local | 4.3.3 |
| Helm adicional para compatibilidade | 3.17.3 |

## Instalação

### 1. Obter o projeto

```sh
git clone https://github.com/christianocarrilho/atv2-guess-game-k3d.git
cd atv2-guess-game-k3d
```

### 2. Criar ou selecionar o cluster k3d

Para um cluster local novo:

```sh
k3d cluster create guess-game --servers 1 --agents 0 --wait
kubectl config use-context k3d-guess-game
```

Na OVA do curso, use o cluster k3d disponível e confira o contexto antes de continuar:

```sh
kubectl config current-context
kubectl get nodes
kubectl get storageclass
kubectl top nodes
```

O HPA exige a Metrics API. No k3s testado, o Metrics Server já vem instalado. Se `kubectl top nodes` falhar imediatamente depois da criação do cluster, aguarde o rollout:

```sh
kubectl -n kube-system rollout status deployment/metrics-server --timeout=180s
kubectl top nodes
```

### 3. Gerar a senha local

O arquivo é criado apenas quando ainda não existe:

```sh
(umask 077; mkdir -p .local; [ -s .local/db-password ] || openssl rand -hex 24 | tr -d '\n' > .local/db-password)
git check-ignore -v .local/db-password
```

O segundo comando deve indicar a regra `.local/` do `.gitignore`. Preserve esse arquivo enquanto quiser reutilizar o PVC. Não execute `git clean -x` ou `git clean -fdx`: esses comandos removem arquivos ignorados e podem apagar a única cópia local da senha.

O chart aceita somente 48 caracteres hexadecimais, evitando espaços, aspas e quebras de linha que invalidariam a string de conexão construída pelo jogo original.

### 4. Criar o Namespace

```sh
kubectl apply -f k8s/namespace.yaml
```

### 5. Instalar a aplicação

```sh
helm upgrade --install guess-game k8s/guess-game \
  --namespace guess-game \
  --set-file database.password=.local/db-password \
  --wait \
  --timeout 5m
```

O chart rejeita instalação fora do Namespace `guess-game` e rejeita senha ausente ou mal formatada.

Verifique os recursos:

```sh
helm status guess-game --namespace guess-game
kubectl get pods,services,hpa,pvc --namespace guess-game
kubectl top pods --namespace guess-game
```

Na primeira inicialização de um banco vazio, duas réplicas Flask podem tentar criar a tabela `game` ao mesmo tempo. Uma delas pode terminar uma vez com conflito no catálogo do PostgreSQL. O Deployment a reinicia automaticamente, sem intervenção. Esse é um comportamento conhecido do código original, que a atividade proíbe alterar.

## Acesso e uso

Em um terminal dedicado:

```sh
kubectl --namespace guess-game port-forward service/frontend 8080:80
```

Abra <http://localhost:8080>.

Logo depois da instalação, as chamadas `/api` podem responder `502` por alguns segundos. O NGINX consulta o DNS do backend a cada 5 segundos (`valid=5s`) e ainda não incluiu os pods que acabaram de ficar prontos. Aguarde alguns segundos e tente de novo.

- `/maker`: crie uma partida e informe a palavra secreta;
- `/breaker`: use o ID da partida e tente adivinhar a palavra.

O port-forward fica associado ao pod frontend selecionado. Depois de excluir, reiniciar ou atualizar o frontend, o processo antigo pode continuar aberto, mas o túnel deixa de funcionar. Encerre-o e execute o comando novamente.

Se o navegador estiver dentro da OVA, use `localhost:8080` na própria VM. Para acessar a VM externamente, seria necessário `--address 0.0.0.0` e encaminhamento da porta no hipervisor. Faça isso somente em rede confiável, pois a aplicação não possui autenticação.

## Teste funcional

Com o port-forward em execução:

```sh
python3 tests/smoke.py http://localhost:8080
```

O teste verifica:

- página React;
- fallback de `/maker` e `/breaker`;
- `/api/health` pelo NGINX;
- criação da partida;
- tentativa incorreta;
- tentativa correta.

## Balanceamento do NGINX

O backend usa Service headless. O NGINX resolve dinamicamente:

```text
backend.guess-game.svc.cluster.local
```

A configuração usa `zone`, `resolver` e `server ... resolve`. Somente pods prontos aparecem no DNS. O log do frontend registra `$upstream_addr` para demonstrar os destinos reais:

```sh
kubectl logs --namespace guess-game deployment/frontend
```

Não publique logs do backend, conforme a seção [Segurança e limitações](#segurança-e-limitações).

## HPA

Em um terminal:

```sh
kubectl get hpa,pods --namespace guess-game --watch
```

Em outro terminal, mantenha o port-forward. Em um terceiro, execute carga limitada com quatro conexões persistentes:

```sh
python3 tests/load.py http://localhost:8080 --concurrency 4 --duration 75
```

Acompanhe também:

```sh
kubectl top pods --namespace guess-game
kubectl get events --namespace guess-game --field-selector reason=Unhealthy
```

Consulte os eventos logo depois da carga, pois a retenção padrão costuma ser de aproximadamente uma hora. O motivo `Unhealthy` reúne readiness e liveness; leia a mensagem e o campo do objeto envolvido para distinguir cada probe.

O HPA começa com:

- mínimo 2;
- máximo 5;
- alvo de 60% da CPU solicitada;
- estabilização de 300 segundos antes da redução.

A redução pode ser gradual. No ensaio local, o backend subiu de 2 para 5 réplicas e retornou por 5 → 3 → 2. O NGINX distribuiu chamadas pelos cinco IPs, sem reinício de container ou nova falha de readiness durante a carga válida.

## Testes de recuperação

Estes comandos são opcionais e alteram pods temporariamente. Não apague o PVC.

### Backend

```sh
pod=$(kubectl get pods --namespace guess-game \
  --selector app.kubernetes.io/component=backend \
  --output name | head -n 1)
kubectl delete --namespace guess-game "$pod"
kubectl rollout status --namespace guess-game deployment/backend --timeout=180s
```

Repita o smoke test. O Deployment repõe o pod, e o NGINX inclui o novo IP quando ele fica pronto.

### Frontend

```sh
kubectl delete pod --namespace guess-game \
  --selector app.kubernetes.io/component=frontend
kubectl rollout status --namespace guess-game deployment/frontend --timeout=180s
```

Reabra o port-forward e repita o smoke test.

### PostgreSQL

Crie uma partida antes do teste e guarde seu ID:

```sh
kubectl delete pod --namespace guess-game postgres-0
until kubectl get pod --namespace guess-game postgres-0 >/dev/null 2>&1; do sleep 1; done
kubectl wait --namespace guess-game \
  --for=condition=Ready pod/postgres-0 \
  --timeout=180s
```

Durante a indisponibilidade, as readiness probes retiram os backends do Service e o NGINX pode responder `502`. Quando o banco volta, as liveness probes detectam que ele iniciou depois do Flask e reiniciam somente os containers backend. Depois da recuperação:

```sh
kubectl get pods,endpointslices --namespace guess-game
```

Consulte a partida criada antes do reinício pelo mesmo port-forward:

```sh
python3 tests/smoke.py http://localhost:8080 \
  --game-id ID_GUARDADO \
  --answer PALAVRA_SECRETA
```

Ela deve continuar acessível sem reinício manual do backend.

No ensaio local, os dois endpoints foram retirados, o NGINX registrou `502`, os dois backends foram reiniciados pelo kubelet, o PVC manteve o mesmo UID e a partida anterior respondeu `Correct` depois da recuperação.

## Atualização

As imagens são definidas por tag e digest em `k8s/guess-game/values.yaml`. A instalação nova já usa o backend `1.0.1`. Para reproduzir uma troca de versão, primeiro coloque somente o backend na versão pública `1.0.0`:

```sh
helm upgrade guess-game k8s/guess-game \
  --namespace guess-game \
  --set images.backend.tag=1.0.0 \
  --set images.backend.digest=sha256:1b203427d4030c69237c900cf8566a51f3619c8aabb15d320e573595acec9ac1 \
  --set-file database.password=.local/db-password \
  --wait \
  --timeout 5m
```

Crie uma partida nessa versão e guarde o ID e a resposta. Em seguida, atualize o backend para `1.0.1`:

```sh
helm upgrade guess-game k8s/guess-game \
  --namespace guess-game \
  --set images.backend.tag=1.0.1 \
  --set images.backend.digest=sha256:74a16db53e159af6951a2b2e8c140910cffde01abff655c9ffa9313b53ca037f \
  --set-file database.password=.local/db-password \
  --wait \
  --timeout 5m
```

Confirme a partida criada antes da atualização:

```sh
python3 tests/smoke.py http://localhost:8080 \
  --game-id ID_GUARDADO \
  --answer PALAVRA_SECRETA
```

Para versões futuras, publique uma nova tag imutável e troque a tag e o digest juntos. Não use `--reuse-values`. Depois de atualizar o frontend, reabra o port-forward. Confirme o digest executado:

```sh
kubectl get pods --namespace guess-game \
  --output jsonpath='{range .items[*]}{.metadata.name}{" "}{range .status.containerStatuses[*]}{.imageID}{"\n"}{end}{end}'
```

`database.storageSize` e `database.storageClassName` entram em `volumeClaimTemplates` e não podem ser alterados por `helm upgrade`. Mudança de versão principal do PostgreSQL exige migração dos dados; não troque apenas a imagem.

## Desinstalação preservando dados

```sh
helm uninstall guess-game --namespace guess-game
kubectl get pvc --namespace guess-game
```

O StatefulSet usa `Retain/Retain`, então `data-postgres-0` permanece. O Secret é removido pelo Helm. Para reinstalar sobre o mesmo banco, preserve:

- cluster e Namespace;
- PVC `data-postgres-0`;
- nomes `guess_game` do usuário e banco;
- PostgreSQL compatível;
- arquivo `.local/db-password` original.

Reinstale com o mesmo comando da seção de instalação.

## Remoção completa e destrutiva

Use esta sequência somente quando os dados não forem mais necessários:

```sh
helm uninstall guess-game --namespace guess-game
if kubectl get pod --namespace guess-game postgres-0 >/dev/null 2>&1; then
  kubectl wait --namespace guess-game \
    --for=delete pod/postgres-0 \
    --timeout=180s
fi
kubectl delete pvc --namespace guess-game data-postgres-0
kubectl get pvc --namespace guess-game
kubectl delete namespace guess-game
```

O `kubectl get pvc` deve indicar que não há PVC antes de apagar a senha local. Só então execute:

```sh
rm .local/db-password
```

A StorageClass `local-path` testada usa `reclaimPolicy: Delete`, portanto excluir o PVC apaga o diretório correspondente.

Excluir o cluster k3d também destrói os dados locais:

```sh
k3d cluster delete guess-game
```

## Segurança e limitações

Este é um ambiente acadêmico local, não uma configuração de produção.

- O jogo original executa `print(app.config)` e imprime `DB_PASSWORD` nos logs do backend. O fonte não foi alterado porque o enunciado proíbe mudanças na aplicação. Qualquer pessoa com acesso a esses logs pode ver a senha.
- Não publique logs brutos do backend. A linha inteira que contém `DB_PASSWORD` deve ser removida de qualquer evidência.
- Helm armazena os values e o manifesto da release em Secrets `sh.helm.release.v1.*`.
- Não publique saídas de `helm get values`, `helm get manifest`, `helm get all`, comandos Helm com `--debug`, dry-runs contendo o Secret, `kubectl get secret -o yaml|json` ou `kubectl exec ... env`.
- O arquivo `.local/db-password` não é um backup. Guarde-o enquanto o PVC existir.
- O volume `local-path` fica vinculado ao nó k3d e não substitui backup.
- Rotação de senha está fora do escopo. Alterar somente o Secret não altera a senha já gravada no PostgreSQL.
- O NGINX roda com usuário inicial root porque o entrypoint precisa renderizar a configuração e escutar na porta 80; capabilities são limitadas no Deployment.
- O backend executa como UID/GID numérico `10001` e filesystem raiz somente para leitura.

## Estrutura do repositório

```text
README.md
Dockerfile e build:
  docker-bake.hcl
  docker/Dockerfile.backend
  docker/Dockerfile.frontend
Kubernetes:
  k8s/namespace.yaml
  k8s/guess-game/
Testes:
  tests/smoke.py
  tests/load.py
```

## Manutenção das imagens

Esta seção é para manutenção. O avaliador não precisa executar estes comandos.

O `docker-bake.hcl` fixa o commit do jogo e exige o SHA completo deste repositório:

```sh
docker login -u christianocarrilho
BUILD_REVISION=$(git rev-parse HEAD) VERSION=1.0.2 docker buildx bake --push
```

A árvore deve estar limpa e o commit deve existir no GitHub antes da publicação. Tags publicadas não são sobrescritas.

O PostgreSQL foi espelhado sem rebuild:

```sh
docker buildx imagetools create \
  --platform linux/amd64 \
  --platform linux/arm64 \
  --tag docker.io/christianocarrilho/postgres:17.6 \
  docker.io/library/postgres:17.6@sha256:00bc86618629af00d2937fdc5a5d63db3ff8450acf52f0636ec813c7f4902929
```

## Evidências do ensaio local

Ambiente: k3d 5.9.0, k3s 1.35.5+k3s1, nó arm64.

- chart validado com Helm 4.3.3 e Helm 3.17.3;
- 11 objetos validados com Kubeconform, sem erro;
- três imagens públicas com manifests amd64 e arm64;
- smoke test completo pela porta do frontend;
- NGINX observado usando dois backends e incorporando IP substituído;
- frontend recuperado após exclusão do pod e novo port-forward;
- PostgreSQL recuperado com PVC e partida preservados;
- backends retirados dos endpoints e reiniciados automaticamente após o banco;
- `helm uninstall` seguido de nova instalação preservou o mesmo UID do PVC, o marcador e uma partida anterior;
- backend atualizado de `1.0.0` para `1.0.1`, com novo `imageID` nas duas réplicas e partida anterior preservada;
- HPA observado em 2 → 5 → 3 → 2 réplicas;
- chamadas distribuídas entre cinco IPs durante a carga;
- nenhuma nova falha de liveness/readiness ou reinício durante a carga válida.

A execução final em uma OVA x86 deve confirmar versões do ambiente e execução `linux/amd64`. As imagens já publicam essa arquitetura, mas esta máquina de desenvolvimento é arm64.

## Uso de IA

O projeto foi desenvolvido por **Christiano Henrique Carrilho Lopes da Silva** com apoio de assistentes de IA. Codex foi usado na elaboração do plano inicial. Kiro foi usado na implementação e validação. Claude foi usado em revisões independentes dos planos, checkpoints e diff final. Todas as decisões, comandos externos e publicações foram supervisionados pelo autor.
