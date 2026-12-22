# Guess Game no Kubernetes com k3d

**Autor:** Christiano Henrique Carrilho Lopes da Silva\
Código de pessoa: 1691353\
Matrícula: 262987

O [chart Helm](k8s/guess-game/) instala o [jogo original do professor](https://github.com/fams/guess_game) sem alterar o código. As imagens já estão no Docker Hub de `christianocarrilho`. Não é preciso fazer build.

- **Frontend** — O NGINX serve o React e distribui as chamadas da API entre os pods Flask.
- **Backend** — O HPA ajusta o Deployment de 2 a 5 réplicas, com alvo de 60% da CPU solicitada.
- **Banco** — O PostgreSQL usa um StatefulSet e um volume persistente de 1 GiB.

## Pré-requisitos

- Git e acesso à internet, para clonar o repositório e baixar as imagens.
- Docker ativo com containers Linux.
- [k3d 5](https://k3d.io/), [kubectl](https://kubernetes.io/docs/tasks/tools/), [Helm 3 ou 4](https://helm.sh/docs/intro/install/) e Python 3.9 ou superior.
- Porta 8080 livre.

Testado em macOS arm64 com Docker 29.10.2, k3d 5.9.0 (k3s 1.35.5), kubectl 1.36.1, Helm 4.3.3 e Python 3.14.7. As imagens também estão publicadas para amd64.

Também testado na VM do curso (Ubuntu 24.04 amd64, executada no QEMU) com Docker 29.4.0, k3d 5.8.3 (k3s 1.31.5), kubectl 1.34.5, Helm 3.22.2 e Python 3.12.3. A VM não traz o Helm, e o `kubectl` do cache falhou no teste. Instale o Helm pelo link acima e o `kubectl` com:

```sh
KUBECTL_VERSION=v1.34.5 bash ~/curso/cursodocker/vm/scripts/install-kubectl-net.sh
```

No Windows, prefira o terminal Linux do WSL2 com acesso ao Docker. Execute tudo no mesmo ambiente.

## Executar

```sh
git clone https://github.com/christianocarrilho/atv2-guess-game-k3d.git
cd atv2-guess-game-k3d
python3 executar.py
```

O script cria ou reutiliza o cluster `guess-game`, instala o chart, abre o port-forward do frontend e testa uma partida e as métricas do HPA. A primeira execução leva alguns minutos, conforme a internet.

Quando aparecer **Jogo disponível**, mantenha o terminal aberto e acesse [http://127.0.0.1:8080](http://127.0.0.1:8080) no navegador da mesma máquina. Em **Maker**, envie uma palavra e copie o ID. Em **Breaker**, use o ID para tentar adivinhá-la.

**Para encerrar**, pressione Ctrl+C no terminal. O cluster e as partidas permanecem. Para reabrir, repita `python3 executar.py`.

## Demonstrar o HPA

Com o jogo aberto, execute em outro terminal, na mesma pasta:

```sh
python3 executar.py hpa
```

O teste gera carga por 90 segundos e aguarda o retorno a duas réplicas. O resultado esperado é `errors=0` e `HPA verificado`. O pico varia conforme a máquina.

## Componentes instalados

Tudo fica no namespace `guess-game`. Os objetos abaixo são definidos em [k8s/guess-game/templates](k8s/guess-game/templates/), e os parâmetros, em [values.yaml](k8s/guess-game/values.yaml).

| Componente | Objetos | Função |
| --- | --- | --- |
| Frontend | Deployment e Service `frontend`, porta 80 | Um pod NGINX serve o React e encaminha `/api` ao backend. O Service é ClusterIP e recebe o port-forward |
| | ConfigMap `frontend-nginx` | Configuração do NGINX, com o balanceamento entre os pods Flask |
| Backend | Deployment e Service `backend`, porta 5000 | API Flask do jogo. O Service é headless e informa ao NGINX o endereço de cada pod pronto |
| | HorizontalPodAutoscaler `backend` | Escala o Deployment de 2 a 5 réplicas pela CPU |
| | ConfigMap `backend-probe` | Script da liveness probe |
| Banco | StatefulSet e Service `postgres`, porta 5432 | Um pod PostgreSQL 17.6. O Service é headless e só atende dentro do cluster |
| | PersistentVolumeClaim `data-postgres-0` | Volume de 1 GiB com as partidas |
| | ConfigMap `postgres-init` | SQL que cria a tabela do jogo na primeira subida do banco |
| Credenciais | Secret `guess-game-db` | Nome, usuário e senha do banco, usados pelo PostgreSQL e pelo backend |

O HPA lê a CPU pelo Metrics Server, que já vem no cluster criado pelo k3d.

| Imagem no Docker Hub | Conteúdo |
| --- | --- |
| `christianocarrilho/guess-game-frontend:1.0.0` | NGINX 1.28 com o React compilado |
| `christianocarrilho/guess-game-backend:1.0.1` | Python 3.12 com o Flask do jogo |
| `christianocarrilho/postgres:17.6` | Cópia da imagem oficial do PostgreSQL |

### Inicialização e recuperação

- **Espera pelo banco** — Em cada pod do backend, o init container `wait-for-postgres` só libera o Flask depois de uma consulta autenticada ao PostgreSQL.
- **Criação da tabela** — O PostgreSQL cria a tabela antes de aceitar conexões. Isso evita que duas réplicas Flask tentem criá-la ao mesmo tempo.
- **Probes** — Os três componentes têm startup, readiness e liveness. Um pod que não está pronto deixa de receber chamadas.
- **Reinício do banco** — O jogo abre uma única conexão e não reconecta. A liveness detecta que o PostgreSQL iniciou depois do Flask, e o Kubernetes reinicia o container do backend. As partidas permanecem no volume.

A senha em `values.yaml` é fixa e serve apenas para este ambiente acadêmico local.

## Atualização

Troque a tag e o digest da imagem em [values.yaml](k8s/guess-game/values.yaml), encerre o script com Ctrl+C e execute `python3 executar.py` novamente. Para o PostgreSQL, mantenha a série 17.x.

## Remover

O comando abaixo apaga o cluster e todas as partidas:

```sh
k3d cluster delete guess-game
```

Projeto acadêmico com apoio de Codex, Kiro e Claude.
