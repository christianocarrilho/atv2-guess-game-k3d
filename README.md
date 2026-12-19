# Guess Game no Kubernetes com k3d

O [chart Helm](k8s/guess-game/) instala o jogo original sem alterar o código. As [imagens](k8s/guess-game/values.yaml) já estão no Docker Hub de `christianocarrilho`. Não é preciso fazer build.

- **Frontend** — O NGINX serve o React e distribui as chamadas da API entre os pods Flask.
- **Backend** — O HPA ajusta o Deployment de 2 a 5 réplicas, com alvo de 60% da CPU solicitada.
- **Banco** — O PostgreSQL usa um StatefulSet e um volume persistente de 1 GiB.

## Executar

Use Docker ativo com containers Linux, k3d 5, kubectl, Helm 3 ou 4 e Python 3.9+. Deixe a porta 8080 livre. No Windows, prefira o terminal Linux do WSL2 com acesso ao Docker. Execute tudo no mesmo ambiente.

Na raiz do repositório, execute:

```sh
python3 executar.py
```

O script cria ou reutiliza o cluster `guess-game`, instala o chart, abre o port-forward e testa uma partida e as métricas do HPA.

Quando aparecer **Jogo disponível**, mantenha o terminal aberto e acesse [http://127.0.0.1:8080](http://127.0.0.1:8080). Em **Maker**, envie uma palavra e copie o ID. Em **Breaker**, use o ID para tentar adivinhá-la.

## Demonstrar o HPA

Em outro terminal, na mesma pasta, execute:

```sh
python3 executar.py hpa
```

O teste gera carga por 90 segundos e aguarda o retorno a duas réplicas. O resultado esperado é `errors=0` e `HPA verificado`. O pico varia conforme a máquina.

**Para encerrar**, pressione Ctrl+C no primeiro terminal. O cluster e as partidas permanecem. Para reabrir, repita o primeiro comando.

## Atualização

Troque a tag e o digest da imagem em [values.yaml](k8s/guess-game/values.yaml) e execute o primeiro comando novamente. Para o PostgreSQL, mantenha a série 17.x.

Christiano Henrique Carrilho Lopes da Silva · Projeto acadêmico com apoio de Codex, Kiro e Claude.
