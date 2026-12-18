# Plano de implementação revisado: Guess Game no k3d

Revisão de 17/12/2026. Substitui o `plano-implementacao.md` nos pontos indicados em [Divergências com o plano anterior](#divergências-com-o-plano-anterior).

Entrega até 24/12 às 23h59, valendo 20 pontos. Se o sistema não funcionar seguindo o README sem correções, a nota máxima é 70%.

## 1. O que foi verificado e o que ainda não foi

### Verificado nesta revisão

| Fato | Fonte |
| --- | --- |
| Requisitos: acesso pela porta do frontend, HPA no backend, k3d, imagens no Docker Hub do aluno sem rebuild, todos os objetos em `/k8s`, README com descrição dos componentes, bônus para Helm | `docs/trabalho-pratico-unidade2-kubernetes.pdf` |
| A Unidade II pede a reimplementação da Unidade I, cujo enunciado diz que mudanças no fonte do jogo "serão penalizadas e não premiadas" | PDF da Unidade I, critério 4 |
| O backend abre **uma única conexão** psycopg2 no `__init__` e não reconecta. `/health` devolve 200 mesmo com a conexão quebrada | `repository/postgres.py` e `guess/__init__.py`, commit `2c15943` |
| A porta do banco não é usada na string de conexão. Vale a porta padrão 5432, e `FLASK_DB_PORT` é ignorada | `guess/__init__.py` |
| O backend executa `CREATE TABLE IF NOT EXISTS` na inicialização. Com duas réplicas iniciando juntas sobre um banco vazio, uma pode falhar uma vez | Código e README da Unidade I |
| Um ID de jogo inexistente devolve **500**, não 404. `retrieve` retorna `None`, e o código trata só `KeyError` | `guess/game_routes.py` |
| O React lê `REACT_APP_BACKEND_URL` **no build**. A imagem precisa ser construída com `/api` | `Maker.tsx` e `Breaker.tsx` |
| `nginx:1.28.0-alpine` tem `NGINX_ENTRYPOINT_LOCAL_RESOLVERS`, que gera `$NGINX_LOCAL_RESOLVERS` a partir de `/etc/resolv.conf` e o aplica nos templates em `/etc/nginx/templates` | `/docker-entrypoint.d/15-local-resolvers.envsh` na imagem |
| Esta máquina: Docker 29.9.3, **arm64**, 8 CPUs, cerca de 23 GiB, kubectl 1.36.1. **k3d e Helm não estão instalados** | Execução local |
| O pacote da OVA tem 5,2 GB e foi modificado em 12/04/2026 | `curl -I` na URL do enunciado |

### Ainda não verificado. Verificar antes de decidir

- Conteúdo da OVA: arquitetura (provavelmente x86_64, mas isso é suposição), versões de k3d, kubectl e Helm, se o cluster já vem criado e se tem `metrics-server`.
- Se esta máquina consegue rodar a OVA. Em Mac Apple Silicon, o VirtualBox não roda VMs x86_64. Se a OVA for x86, é necessário outro hipervisor com emulação, que é lento, ou outra máquina.
- Seu usuário no Docker Hub.
- Se o professor aceita o `postgres` oficial ou espera também uma cópia na sua conta. O enunciado diz "as imagens" sem distinguir.

## 2. Arquitetura

```text
navegador ─► kubectl port-forward svc/frontend 8080:80
              │
              ▼
        [Deployment frontend: NGINX + React]  (Service ClusterIP :80)
              │  /api/* → remove o prefixo e faz round-robin entre IPs de pods
              ▼
        [Service headless backend :5000] ─► [Deployment backend: Flask, 2..N pods] ◄── HPA (CPU)
              │
              ▼
        [Service postgres :5432] ─► [StatefulSet postgres, 1 réplica] ─► PVC (local-path do k3s)
```

| Componente | Objeto Kubernetes | Decisão e motivo |
| --- | --- | --- |
| Namespace | `guess-game` | Isola os recursos e simplifica a remoção |
| Banco | StatefulSet com 1 réplica, `volumeClaimTemplates`, Service ClusterIP `postgres` | Identidade e volume estáveis. O PVC usa a StorageClass padrão do k3s (`local-path`). Probes com `pg_isready` |
| Credenciais | Secret | Lido pelo Postgres e pelo Flask via `secretKeyRef` |
| Backend | Deployment sem `replicas` fixo, com `resources.requests.cpu` | O HPA controla as réplicas e precisa do request de CPU para calcular a utilização |
| Espera pelo banco | `initContainer` com a imagem do Postgres rodando `pg_isready` | Evita CrashLoopBackOff na primeira subida. Não elimina a corrida do `CREATE TABLE` entre réplicas, que é documentada como na Unidade I |
| Prontidão do backend | `readinessProbe` HTTP em `/health` | O Service headless só publica no DNS os pods prontos |
| Recuperação após reinício do banco | `livenessProbe` exec com o script da Unidade I adaptado (ver abaixo) | Substitui o `os.kill(1)` pelo reinício nativo do kubelet |
| Balanceamento | Service **headless** `backend` + `upstream` NGINX com `server <FQDN> resolve` | Mantém o NGINX balanceando entre instâncias, como exige a Unidade I, e acompanha as réplicas criadas pelo HPA |
| Configuração do NGINX | ConfigMap montado em `/etc/nginx/templates/default.conf.template` | A config deixa de ficar na imagem. O resolver vem de `${NGINX_LOCAL_RESOLVERS}` com `NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1` |
| Frontend | Deployment com 1 réplica + Service ClusterIP `frontend:80` | Acesso por port-forward, aceito pelo enunciado e independente de como o cluster foi criado |
| Autoscale | HPA `autoscaling/v2` sobre CPU. Valores iniciais: mínimo 2, máximo 5, alvo de 60%, a ajustar por medição | O mínimo 2 mantém o balanceamento mesmo sem carga |

### Detalhes que costumam quebrar

1. **FQDN no NGINX.** O `resolver` do NGINX **não usa** os domínios de busca do `resolv.conf`. Usar `backend.guess-game.svc.cluster.local`, e não só `backend`. O domínio `cluster.local` é o padrão do k3s e deve ser conferido no cluster.
2. **`server ... resolve` exige `zone`** no upstream e NGINX ≥ 1.27.3 (a 1.28.0 atende). Já funcionou assim na Unidade I.
3. **Reinício do Postgres.** O script da Unidade I (`healthcheck/backend.py`) compara `pg_postmaster_start_time()` com o início do PID 1. Para Kubernetes:
   - Ele vira probe de **liveness** e só **retorna 1** quando o banco iniciou depois do Flask. Sem `os.kill`, quem reinicia é o kubelet.
   - Com o banco **inacessível**, a liveness deve **passar**, para não reiniciar pods sem necessidade. Quem marca o pod como não pronto é a readiness. Isso muda o comportamento do script original, que retornava 1 nesse caso.
   - Entregar o script por ConfigMap e executá-lo com o Python da imagem do backend.
   - Probes exec consomem CPU dentro do container e entram na conta do HPA. Usar `periodSeconds` de 10 a 15 s e medir o efeito.
4. **PVC e PGDATA.** Volumes `local-path` não têm `lost+found`. Montar em `/var/lib/postgresql/data` funciona com o Postgres 17. Não trocar para Postgres 18 sem rever o caminho, que mudou na 18.
5. **HPA com app leve.** Cada requisição do jogo gasta pouca CPU. Para escalar, a carga tem que ser alta, ou o `requests.cpu` precisa ser realista e baixo, entre 50m e 100m. Definir os valores **depois de medir** com `kubectl top`, nunca para "forçar" a escala.

## 3. Imagens

- Reaproveitar os Dockerfiles da Unidade I. O frontend usa Node 18 → `nginx:1.28.0-alpine` com `REACT_APP_BACKEND_URL=/api`. O backend usa Python 3.12. Os dois apontam para o código do jogo no commit fixado `2c159435…`, sem alterar o fonte.
- Remover da imagem o que virou configuração do Kubernetes: `default.conf`, `40-game-url.sh` e `healthcheck.py` passam para ConfigMaps. Isso não é obrigatório, mas deixa as imagens sem configuração de ambiente.
- **Build multi-arquitetura obrigatório:** `docker buildx build --platform linux/amd64,linux/arm64 --push`. Esta máquina é arm64, e a OVA provavelmente é amd64. Uma imagem só arm64 falha na correção com `exec format error`.
- Tags imutáveis, como `1.0.0`, e nunca `latest`. Repositórios **públicos**. Testar o pull anônimo com `docker logout` e `docker pull --platform linux/amd64 ...`.
- Postgres: decisão pendente (ver seção 7). Para copiar a imagem oficial para a sua conta sem rebuild e mantendo as duas arquiteturas, usar `docker buildx imagetools create -t <usuario>/postgres:17.6 postgres:17.6`.

## 4. Estrutura do repositório

```text
README.md                    # instalação, acesso, testes, atualização, remoção, componentes
k8s/
  guess-game/                # chart Helm (bônus)
    Chart.yaml
    values.yaml              # imagens, tags, recursos, HPA
    templates/               # namespace?, secret, postgres, backend, frontend, configmaps, hpa, NOTES.txt
  carga/                     # Job de carga para demonstrar o HPA (aplicado com kubectl)
docker/                      # Dockerfiles: manutenção das imagens, o avaliador não precisa usar
tests/smoke.py               # adaptado da Unidade I
docs/                        # enunciado, plano, evidências dos testes
```

- O namespace deve ser criado por `helm install --create-namespace`, e não por template, para evitar conflito de posse.
- Conferir com `git ls-files` que Dockerfiles e `k8s/` foram enviados. O PDF da Unidade I alerta que o `.gitignore` do repositório original ignora Dockerfiles.

## 5. Etapas

| # | Etapa | Critério de aceite |
| --- | --- | --- |
| 0 | Ambiente: instalar k3d e Helm localmente. Baixar a OVA e descobrir arquitetura, versões e ferramentas | Versões registradas em `docs/`. Se a OVA não rodar aqui, decidir onde testar (seção 7) |
| 1 | Imagens multi-arch publicadas | `docker manifest inspect` mostra amd64 e arm64. Pull anônimo funciona |
| 2 | Chart: Postgres + Secret + PVC | Pod pronto, PVC `Bound`, `pg_isready` ok |
| 3 | Backend + Service headless + probes | `kubectl get endpointslices` lista 2 IPs prontos |
| 4 | Frontend + ConfigMap NGINX | `nginx -t` ok no pod. Port-forward abre o jogo. `/maker` e `/breaker` recarregam |
| 5 | Balanceamento | Log com `$upstream_addr` mostra mais de um IP de backend |
| 6 | Resiliência | Apagar pod do backend: ele volta e o jogo segue. Apagar pod do Postgres: o jogo criado antes continua respondendo **sem comando manual** e a liveness reinicia o backend. `helm uninstall` + `install` sem apagar o PVC mantém os dados |
| 7 | HPA | `kubectl top` funciona. Com a carga do `k8s/carga`, as réplicas sobem. Sem carga, voltam ao mínimo depois da janela de estabilização (5 min por padrão). Registrar números reais |
| 8 | Atualização | `helm upgrade --set backend.image.tag=...` faz rolling update sem perder jogos |
| 9 | README e ensaio limpo | Em cluster k3d novo, de preferência na OVA, executar **só** o README do início ao fim, sem corrigir nada |

O `tests/smoke.py` da Unidade I deve passar pelo port-forward. Ajustar a expectativa para jogo inexistente se o teste verificar esse caso, porque a resposta é 500, como já registrado na seção 1.

## 6. Conteúdo mínimo do README

Pré-requisitos com as versões testadas, criação do cluster (`k3d cluster create guess-game` ou uso do cluster da OVA), `helm install`, port-forward em um terminal, URL `http://localhost:8080`, como jogar, tabela de componentes (exigida pelo enunciado), como ver o HPA e gerar carga, testes de resiliência, atualização por tag, remoção (dizer claramente quais comandos apagam dados), arquitetura e decisões, uso de IA, como na Unidade I.

Se a VM for usada pela interface gráfica, o navegador da VM acessa `localhost:8080`. Se for acessada de fora, o port-forward precisa de `--address 0.0.0.0` e da porta exposta no hipervisor. Documentar os dois casos.

## 7. Decisões

### Tomadas em 17/12/2026

| Tema | Decisão |
| --- | --- |
| Docker Hub | Conta `christianocarrilho`, repositórios públicos, tags imutáveis, amd64 e arm64 |
| Repositório | <https://github.com/christianocarrilho/atv2-guess-game-k3d> |
| Postgres | Cópia sem rebuild da oficial em `christianocarrilho/postgres:17.6`, feita com `buildx imagetools create`. O README registra a origem e o digest |
| Senha do banco | Valor fixo de ambiente local no `values.yaml`, como na Unidade I. O README avisa que não é uma configuração de produção |
| Validação | Desenvolver e testar no k3d deste Mac (arm64). Fazer o ensaio final do README em **outra máquina x86** com a OVA ou com k3d |

**Ferramentas locais:** Docker 29.9.3, k3d 5.9.0 (k3s v1.35.5), kubectl 1.36.1 e Helm 4.3.3. A OVA pode trazer versões mais antigas, inclusive Helm 3. Por isso o chart usa `apiVersion: v2`, não usa `lookup` nem recursos exclusivos do Helm 4, e só usa APIs estáveis do Kubernetes.

### Ainda em aberto

- **Helm na OVA.** Verificar na máquina x86. Se a OVA não tiver Helm, o README inclui o passo de instalação. Não manter manifestos duplicados.
- **Login no Docker Hub.** Fazer `docker login -u christianocarrilho` antes da publicação. Hoje só há credencial do ECR configurada.

## Divergências com o plano anterior

- **O plano anterior sugeria alterar o código do jogo para reconectar ao banco.** Isso contraria o critério 4 da Unidade I, que penaliza mudanças no fonte. Este plano mantém o jogo intacto e resolve a recuperação com uma `livenessProbe`.
- **O plano anterior descartava o script de health check da Unidade I.** O problema estava só no `os.kill(1)`. A lógica de comparar horários de início continua válida como liveness, desde que sem o kill e sem falhar quando o banco está fora do ar.
- **Faltavam no plano anterior:** o build multi-arquitetura (este Mac é arm64), o FQDN no resolver do NGINX, a variável nativa `NGINX_ENTRYPOINT_LOCAL_RESOLVERS` no lugar de um script de renderização, e a configuração do NGINX e das probes via ConfigMap.
