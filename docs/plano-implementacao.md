# Plano de implementação do Guess Game no k3d

**Estado inicial** — Planejamento. A pasta da Unidade II continha apenas o enunciado como material de projeto. Nenhuma imagem, versão da OVA ou execução no cluster foi validada nesta etapa.

## O que será avaliado

O [enunciado da Unidade II](trabalho-pratico-unidade2-kubernetes.pdf), página 1, pede a reimplementação da Unidade I em Kubernetes, HPA no backend, acesso pela porta do frontend e imagens no Docker Hub do aluno, sem reconstrução pelo avaliador. Todos os objetos de implantação devem ficar em `/k8s` na raiz do repositório Git. A entrega é a URL do repositório até **24 de dezembro às 23h59**. A atividade vale 20 pontos. Se a execução pelo README exigir correções, o teto é 70% (14 pontos).

O PDF cita tanto o k3d da OVA quanto a possibilidade de instalação local. Usar k3d local para desenvolvimento e repetir a instalação na OVA para cobrir a leitura mais restritiva. Registrar onde os testes realmente ocorreram. Helm vale bônus, sem pontuação especificada. Port-forward é aceito e dispensa Ingress.

A Unidade I pede o [jogo do professor](https://github.com/fams/guess_game), React servido pelo NGINX, proxy com balanceamento pelo próprio NGINX, múltiplas instâncias Flask, PostgreSQL persistente, recuperação automática e atualização por versão. Preservar esses comportamentos e substituir a orquestração do Compose pelo Kubernetes.

## Desenho proposto

Usar um único chart Helm em `k8s/guess-game/`, com `Chart.yaml`, `values.yaml` e `templates/`. Manter o README na raiz, os Dockerfiles e fontes de configuração de build em `images/`, testes em `tests/` e evidências em `docs/`. Incluir no chart qualquer recurso auxiliar de teste que precise ser aplicado ao cluster. Evitar manter uma segunda cópia dos manifestos.

| Componente | Implementação proposta | Como verificar |
| --- | --- | --- |
| Frontend | Deployment React/NGINX e Service ClusterIP na porta 80. Acesso local por port-forward em 8080. | Abrir a página, recarregar /maker e /breaker e jogar pelo navegador. |
| Backend | Deployment Flask na porta 5000 e Service headless chamado backend. | Conferir os endereços prontos nos EndpointSlices e os destinos reais nos logs do NGINX. |
| Escala | HPA por utilização de CPU com requests definidos. Começar com 2 a 4 pods e alvo de 60%, sujeitos à medição na OVA. | Observar métricas, aumento sob carga e retorno ao mínimo após estabilização. |
| Banco | StatefulSet de uma réplica, Service interno postgres na porta 5432 e PVC para os dados. | Recriar o pod e consultar uma partida anterior pelo mesmo ID. |
| Configuração | ConfigMap para NGINX, parâmetros não sensíveis via values e Secret compartilhado pelo banco e Flask. | Confirmar que uma atualização conserva a credencial e o acesso aos dados. |

Os números de escala são propostas. Com HPA ativo, omitir replicas do Deployment para evitar que upgrades desfaçam a escala. Não expor Flask ou PostgreSQL fora do cluster.

## Ordem de execução e critérios de aceite

### 1. Conferir o ambiente e as imagens

- Registrar versões de Docker, k3d, kubectl e Helm, contexto, arquitetura dos nós, recursos disponíveis, StorageClass padrão e disponibilidade de métricas com `kubectl top nodes` e `kubectl top pods -A`. Se faltarem métricas, diagnosticar o serviço de métricas e documentar a instalação compatível antes de testar o HPA.
- Partir dos Dockerfiles e do Compose de `atv1-guess_game`. Conferir no código original a inicialização do esquema, a conexão com o banco e o comportamento de duas réplicas iniciando juntas. A referência usada na Unidade I foi `2c159435e19104f7453e2e6001373ba891487de1`.
- Confirmar o usuário real do Docker Hub. Publicar frontend e backend com tags versionadas compatíveis com os nós. Como o PDF diz “as imagens” sem exceção explícita, planejar também uma cópia identificada da imagem oficial postgres:17.6 na conta do aluno, registrando origem e digest. Essa é uma interpretação conservadora.
- Confirmar pulls anônimos em ambiente limpo. Fixar as referências testadas no chart. Separar instruções de manutenção das imagens do roteiro de instalação. O avaliador não deve precisar de build, importação local ou login privado.

### 2. Subir o banco e validar a aplicação

- Usar os nomes e variáveis do Compose, incluindo FLASK_DB_TYPE=postgres e FLASK_DB_HOST=postgres. Montar o PVC em /var/lib/postgresql/data para PostgreSQL 17. Verificar prontidão com pg_isready e validar autenticação real pelo backend.
- Definir no README um passo reproduzível de criação do Secret com senha gerada localmente. Reutilizá-lo nos upgrades e enquanto existir o volume. Não versionar senhas. Testar instalação a frio com banco vazio e com PVC existente.
- Separar a verificação de processo da verificação de prontidão. O script healthcheck/backend.py da Unidade I relata conexão perdida após reinício do PostgreSQL e envia SIGINT ao PID 1. Não reutilizar esse script como probe. Reproduzir o problema com uma partida real. Se confirmado, priorizar reconexão na camada de acesso a dados, documentando qualquer alteração no jogo. Validar que a prontidão detecta conexão inválida e que a aplicação volta sem intervenção. Não usar reinícios em massa durante indisponibilidade do banco.
- Substituir o resolver 127.0.0.11 do Docker pelo DNS do pod, obtido de /etc/resolv.conf na inicialização do NGINX. Renderizar a configuração antes de iniciar e validar com nginx -t. Usar upstream com resolução dinâmica sobre o Service headless para que o NGINX distribua chamadas entre IPs prontos, inclusive após mudanças do HPA. Preservar a remoção do prefixo /api/ e o fallback do React. Registrar upstream_addr nos logs para verificar o balanceamento.

### 3. Testar funcionalidade, falhas e escala

1. Executar helm lint e helm template. Conferir seletores, portas, Secret, PVC e referência do HPA. Instalar com Helm e aguardar prontidão. Inspecionar pods, eventos, PVC e HPA.
2. Com os nomes propostos, executar `kubectl -n guess-game port-forward svc/frontend 8080:80`. Adaptar tests/smoke.py da Unidade I para verificar página inicial, rotas React, /api/health, criação da partida, erro e acerto. Repetir requisições e confirmar dois destinos distintos pelos logs.
3. Remover um pod Flask de teste, confirmar sua reposição e repetir o jogo. Em seguida, criar outra partida, recriar apenas o pod PostgreSQL e testar a partida preservada sem reiniciar manualmente o backend. Não apagar PVC ou cluster nesse teste.
4. Aplicar carga HTTP limitada e reproduzível via frontend em uma rota do Flask. Registrar comando, concorrência, duração, CPU, réplicas desejadas e prontas antes, durante e depois. Conferir tráfego nas novas réplicas. Encerrar a carga e observar redução. Se não escalar, verificar métricas, requests, capacidade e gargalos antes de ajustar valores. Escala manual não comprova HPA.
5. Exercitar helm upgrade com uma segunda tag compatível e repetir o teste. Restringir a troca simples de PostgreSQL a versões compatíveis com os dados. Mudanças de versão principal exigem planejamento de migração.

### 4. Ensaiar a entrega

Escrever o README com pré-requisitos testados, componentes e decisões, criação ou seleção do cluster k3d, namespace, Secret, instalação, acesso, testes, atualização e remoção. Explicar quais comandos preservam dados e quais apagam o armazenamento. Distinguir o terminal do port-forward do terminal de testes e esclarecer onde abrir o navegador quando a execução ocorrer na VM.

**Critério de conclusão** — Clonar o repositório em ambiente limpo e seguir apenas o README, sem depender da pasta da Unidade I, de imagens locais ou de ajustes manuais. Registrar em docs/ ambiente, comandos e resultados reais dos testes, inclusive persistência e HPA. Se algo falhar, corrigir e repetir o ensaio antes de entregar a URL. Se a OVA não for testada, declarar essa limitação.
