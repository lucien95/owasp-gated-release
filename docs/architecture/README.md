# Architecture

<a href="img/architecture.svg"><img src="img/architecture.svg" width="100%" alt="Architecture. Release path on GitHub: pull request (direct push to main refused), required checks (tests, Semgrep, Trivy, ZAP, Gitleaks, zizmor), protected main, build once and scan (amd64 and arm64, Trivy), GHCR pushed by digest, keyless signing (Cosign and GitHub OIDC, identity hardened-ci.yml at main), a one-line release PR with the new digest, and the merge as the release decision. The signed digest goes to the runtime, a kind cluster on the laptop: Argo CD, the only deployer of the hardened app, applies it; Kyverno admission checks it was signed on main, no root and a memory limit; claims-hardened runs the signed digest. make vulnerable deploys claims-vulnerable (11 planted flaws, attack lab) by hand, admitted through a scoped exception, and a simulated attacker replays attacks and runs OWASP ZAP against it. Prometheus alerts within about two minutes (91–131 s over three drills) if Kyverno goes dark. Known gaps: one person can merge; Kyverno can be turned off (detected, not prevented)."></a>

*Drawn in Lucidchart from the repository's architecture docs.* Select the diagram for the full-size view.

Scope: an independent lab on a local kind cluster. Nothing here runs in production.

The known weak points, written down rather than hidden: a single maintainer can merge a pull request that weakens the pipeline (ADR-0012); Kyverno can still be switched off, which is detected in about two minutes but not prevented (ADR-0013); the vulnerable app runs in the cluster through a scoped exception (ADR-0010; mechanism: [infrastructure/k8s/policies/exception-vulnerable-fixture.yaml](../../infrastructure/k8s/policies/exception-vulnerable-fixture.yaml)).

<details>
<summary>Text version (Mermaid)</summary>

The same system as four [Mermaid](https://mermaid.js.org/) views, for four questions. GitHub renders them, and they change through pull requests like the code.

### 1. System context: who and what is involved

```mermaid
flowchart LR
  dev["Maintainer<br/>(laptop)"]
  rev["Reviewer /<br/>reader"]
  att["Attacker<br/>(simulated)"]

  subgraph gh["GitHub"]
    repo["Repository<br/>main locked by ruleset"]
    ci["GitHub Actions<br/>secrets · hardened-ci · app-ci<br/>platform-ci · zizmor"]
  end

  ghcr[("GHCR<br/>claims-api images")]
  sig["Sigstore<br/>Fulcio · Rekor"]

  subgraph kind["kind cluster (laptop, $0)"]
    argo["Argo CD"]
    kyv["Kyverno<br/>admission policies"]
    hard["claims-hardened<br/>signed digest"]
    vuln["claims-vulnerable<br/>attack-lab fixture"]
    mon["Prometheus · Alertmanager<br/>Grafana"]
  end

  dev -- "pull request" --> repo
  repo --> ci
  ci -- "push image" --> ghcr
  ci -- "keyless signature" --> sig
  argo -- "watches main" --> repo
  argo -- "applies" --> hard
  dev -- "make vulnerable (by hand)" --> vuln
  kyv -- "verifies signature" --> sig
  kyv -. "guards" .-> hard
  kyv -. "scoped exception" .-> vuln
  mon -. "watches" .-> kyv
  att -- "HTTP attacks" --> hard
  att -- "HTTP attacks" --> vuln
  rev -- "reads code, ADRs, evidence" --> repo
```

### 2. Release path: from a commit to a running pod

```mermaid
sequenceDiagram
  autonumber
  actor M as Maintainer
  participant R as GitHub (main, ruleset)
  participant CI as hardened-ci
  participant G as GHCR
  participant S as Sigstore
  participant A as Argo CD
  participant K as Kyverno
  participant P as Pod

  M->>R: pull request
  R->>CI: required checks: gates (test, SAST, build+scan, DAST), secrets, zizmor
  CI-->>R: all green
  M->>R: merge (direct push refused, GH013)
  R->>CI: push to main
  CI->>G: push scanned images (amd64, arm64)
  CI->>S: sign multi-arch digest (OIDC identity: hardened-ci.yml@main)
  CI->>R: open release PR (one line: new digest)
  M->>R: merge = release decision
  A->>R: sync from Git
  A->>K: apply Deployment
  K->>S: certificate identity = hardened-ci.yml@refs/heads/main?
  K-->>A: admitted (or denied)
  A->>P: pod runs the signed digest
```

### 3. Trust boundaries: where each control sits

```mermaid
flowchart TB
  subgraph b1["Boundary 1: the laptop"]
    hook["pre-commit Gitleaks"]
  end
  subgraph b2["Boundary 2: GitHub"]
    rs["Ruleset: PR only, required checks,<br/>no bypass, no force push"]
    gates["Gates: Semgrep · Trivy · tests ·<br/>attack replay · ZAP · zizmor"]
    signer["Keyless signing<br/>only after every gate"]
  end
  subgraph b3["Boundary 3: the cluster API (admission)"]
    pol["Kyverno: no root, no privileged,<br/>requests + memory limit"]
    img["Kyverno: signature from<br/>hardened-ci.yml on main"]
    argoonly["Kyverno: only Argo CD changes<br/>the hardened app"]
  end
  subgraph b4["Boundary 4: namespaces"]
    vuln["claims-vulnerable<br/>scoped policy exception<br/>(attack-lab fixture)"]
    hard["claims-hardened<br/>Argo CD only"]
    monns["monitoring"]
  end
  b1 --> b2 --> b3 --> b4
```

### 4. Watching the policy engine from outside

```mermaid
flowchart LR
  kapi["Kubernetes API"]
  ksm["kube-state-metrics<br/>Deployment replicas · webhook configs ·<br/>Kyverno policy objects"]
  prom["Prometheus<br/>rules: kyverno-goes-dark<br/>absent() · for: 1m"]
  am["Alertmanager<br/>(no receiver yet)"]
  graf["Grafana<br/>Kyverno goes dark"]
  rb["Runbook<br/>docs/runbooks/kyverno-goes-dark.md"]
  kyv["Kyverno<br/>(may be stopped)"]

  kyv -. "its own metrics vanish when stopped" .-> prom
  kapi --> ksm --> prom --> am
  prom --> graf
  am --> rb
```

Measured in drills: 91–131 s from the break to an active alert (evidence 10-02, 10-03, 10-05).

</details>

## Decisions behind these views

[ADR-0004](../adr/0004-separate-application-and-platform-pipelines.md) pipelines · [ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md) vulnerable fixture · [ADR-0008](../adr/0008-kyverno-admission-policies.md) admission · [ADR-0009](../adr/0009-keyless-signing-and-image-verification.md) signing · [ADR-0010](../adr/0010-gitops-release-path-with-argo-cd.md) GitOps · [ADR-0011](../adr/0011-authenticated-dast-gate-with-zap.md) DAST · [ADR-0012](../adr/0012-protect-main-and-lint-the-pipeline.md) ruleset and pipeline linting · [ADR-0013](../adr/0013-monitor-kyverno-from-outside.md) monitoring
