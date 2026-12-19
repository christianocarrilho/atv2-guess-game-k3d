"""Instalação e demonstração local do Guess Game, apenas com a biblioteca padrão."""
import argparse
import json
import shutil
import socket
import subprocess as sp
import sys
import time
from tempfile import TemporaryFile
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
NAME = "guess-game"
URL = "http://127.0.0.1:8080"


def run(*cmd, timeout=45, capture=False):
    result = sp.run(cmd, cwd=ROOT, check=True, timeout=timeout, encoding="utf-8", errors="replace",
                    stdout=sp.PIPE if capture else None,
                    stderr=sp.PIPE if capture else None)
    return result.stdout


def wait(label, check, seconds=180, interval=4):
    print(label, flush=True)
    deadline = time.monotonic() + seconds
    while True:
        try:
            value = check()
            if value:
                return value
            reason = "condição ainda não atendida"
        except (sp.CalledProcessError, sp.TimeoutExpired, URLError, OSError) as exc:
            reason = getattr(exc, "stderr", None) or str(exc)
        if time.monotonic() >= deadline:
            raise RuntimeError(f"{label} Prazo esgotado. {reason}")
        time.sleep(interval)


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except sp.TimeoutExpired:
            process.kill()
            process.wait()


def cluster(context):
    clusters = json.loads(run("k3d", "cluster", "list", "-o", "json", capture=True))
    if context:
        if context not in ["k3d-" + c["name"] for c in clusters]:
            raise RuntimeError("O contexto informado precisa identificar um cluster k3d local.")
        return context
    current = next((c for c in clusters if c["name"] == NAME), None)
    if not current:
        print("Criando cluster k3d guess-game...", flush=True)
        run("k3d", "cluster", "create", NAME, "--wait", timeout=300)
    elif not current["serversRunning"]:
        run("k3d", "cluster", "start", NAME, timeout=300)
    return "k3d-" + NAME


def state(k):
    hpa = json.loads(run(*k, "get", "hpa", "backend", "-o", "json", capture=True))
    dep = json.loads(run(*k, "get", "deployment", "backend", "-o", "json", capture=True))
    # O HPA pode devolver listas nulas antes da primeira coleta.
    status = hpa.get("status") or {}
    current = next((m["resource"].get("current") or {}
                    for m in (status.get("currentMetrics") or [])
                    if m.get("resource", {}).get("name") == "cpu"), {})
    cpu = current.get("averageUtilization")
    usage = current.get("averageValue")
    ready = dep.get("status", {}).get("readyReplicas", 0)
    target = dep["spec"]["replicas"]
    # A porcentagem do HPA é relativa à CPU solicitada pelo pod, não à da máquina.
    if cpu is None:
        cpu_text = "CPU aguardando primeira coleta"
    else:
        cpu_text = f"CPU {cpu}% do solicitado" + (f" ({usage})" if usage else "")
    print(f"{cpu_text} | alvo 60% | réplicas prontas {ready} | desejadas {target}",
          flush=True)
    active = any(c["type"] == "ScalingActive" and c["status"] == "True"
                 for c in (status.get("conditions") or []))
    if active and cpu is not None and ready >= 2:
        return ready, target


def install(k, context):
    with socket.socket() as sock:
        if sys.platform != "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 8080))
    wait("Aguardando a API Kubernetes...", lambda: run(
        *k, "get", "--raw=/readyz", capture=True).strip() == "ok")
    run(*k, "wait", "--for=condition=Ready", "nodes", "--all", "--timeout=180s",
        timeout=200)
    print("Instalando o chart Helm...", flush=True)
    run("helm", "upgrade", "--install", NAME, "k8s/guess-game", "--kube-context",
        context, "--namespace", NAME, "--create-namespace", "--wait", "--timeout",
        "5m", timeout=340)
    run(*k, "get", "pods,pvc")
    with TemporaryFile(mode="w+t", encoding="utf-8", errors="replace") as log:
        tunnel = sp.Popen([*k, "port-forward", "--address=127.0.0.1",
                           "service/frontend", "8080:80"], stdout=log, stderr=log)
        try:
            def serving():
                if tunnel.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read()[-1000:])
                with urlopen(URL + "/api/health", timeout=4) as response:
                    return json.load(response) == {"status": "ok"}

            wait("Verificando NGINX e Flask...", serving, seconds=90, interval=2)
            run(sys.executable, "-E", "tests/smoke.py", URL, timeout=90)
            wait("Aguardando métricas de CPU e duas réplicas prontas...", lambda: state(k))
            print(f"Jogo disponível em {URL} | Ctrl+C encerra apenas o acesso.", flush=True)
            tunnel.wait()
            raise RuntimeError("O port-forward foi interrompido. Execute novamente.")
        finally:
            stop(tunnel)


def test_hpa(k):
    def baseline():
        return state(k) == (2, 2)

    wait("Aguardando duas réplicas em repouso...", baseline, seconds=420, interval=10)
    run(sys.executable, "-E", "tests/smoke.py", URL, timeout=90)
    load = sp.Popen([sys.executable, "tests/load.py", URL, "--rate", "400",
                     "--duration", "90"], cwd=ROOT)
    peak = 2
    try:
        while load.poll() is None:
            sample = state(k)
            if sample:
                peak = max(peak, sample[0])
            time.sleep(10)
        if load.returncode:
            raise RuntimeError("Falha no teste de carga.")
    finally:
        stop(load)
    if peak <= 2:
        raise RuntimeError("O HPA não aumentou o número de réplicas prontas.")
    wait("Aguardando retorno a duas réplicas...", baseline, seconds=420, interval=10)
    print(f"HPA verificado: 2 -> {peak} -> 2 réplicas prontas.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["iniciar", "hpa"], nargs="?", default="iniciar")
    parser.add_argument("--contexto", help="contexto k3d existente, por exemplo k3d-curso")
    args = parser.parse_args()
    for tool in ("docker", "k3d", "kubectl", "helm"):
        if not shutil.which(tool):
            raise RuntimeError(f"Instale {tool} antes de continuar.")
    run("docker", "info", "--format", "{{.ServerVersion}}", capture=True)
    context = (cluster(args.contexto) if args.action == "iniciar"
               else args.contexto or "k3d-" + NAME)
    k = ["kubectl", "--context", context, "-n", NAME]
    print(f"Contexto: {context}", flush=True)
    try:
        if args.action == "iniciar":
            install(k, context)
        else:
            test_hpa(k)
    except (RuntimeError, sp.SubprocessError, OSError):
        print("Diagnóstico do namespace guess-game:", flush=True)
        sp.run([*k, "get", "pods,pvc,hpa", "--request-timeout=10s"])
        raise


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nExecução encerrada. Cluster e dados preservados.")
    except (RuntimeError, sp.SubprocessError, OSError) as error:
        sys.exit(f"Falha: {getattr(error, 'stderr', None) or error}")
