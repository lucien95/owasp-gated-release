---
title: Write Down the Attacks Before You Write the App
title_alt: A $0 Kubernetes Security Lab Starts With a Threat Model, Not a Tool
canonical: docs/learn/ch-00-setup-and-threat-model.md
seo_title: Threat Modelling a Kubernetes Lab Before Writing Any Code
seo_description: Chapter 0 of a free Kubernetes security lab: a secret-scanned repo, a three-node kind cluster, and a threat model with 21 threats written before any code.
slug: write-down-the-attacks-before-you-write-the-app
topics: Threat Modeling, Kubernetes, DevSecOps, Cybersecurity, Software Engineering
---
# Write Down the Attacks Before You Write the App

*Chapter 0 of a lab release path: a protected repository, a three-node Kubernetes cluster on a laptop, and a written list of the attacks it has to stop*

This series follows one project from an empty repository to a release path that refuses insecure software: a deliberately vulnerable expense-claims API, a hardened copy of it, and the gates between them. It runs on a local kind cluster at no cost, and it is a lab: no production users, synthetic data, simulated attacks.

Chapter 0 contains no application code at all. It does three things: it protects the repository, it builds the cluster, and it writes down what the project is defending against. The chapter's own reason for that order is short: security work that starts with tools tends to protect the wrong things ([Chapter 0, line 12](../learn/ch-00-setup-and-threat-model.md)).

The chapter takes about two hours, costs nothing, and needs a laptop with 16 GB of RAM or more, Docker and a GitHub account ([line 4](../learn/ch-00-setup-and-threat-model.md)).

## Step 1: protect the repository first

The repository is public from the first commit, so it is the first thing that needs protecting ([line 12](../learn/ch-00-setup-and-threat-model.md)). The control is a pre-commit hook: a script Git runs before it records a commit. This one runs Gitleaks, which refuses the commit if it finds something that looks like a password or a key ([line 16](../learn/ch-00-setup-and-threat-model.md)).

There is a catch, and this project ran into it. A hook only protects commits made after it is installed. The first commit of this repository was pushed without the scan, because the hook was never installed ([line 161](../learn/ch-00-setup-and-threat-model.md)). Nothing secret was in it, but the protection the project claimed was not in place ([line 179](../learn/ch-00-setup-and-threat-model.md)).

The chapter turns that into its first "break it, catch it, fix it, prove it" sequence ([lines 159–164](../learn/ch-00-setup-and-threat-model.md)):

- **Break it:** the first commit went to a public repository unscanned.
- **Catch it:** reviewing the setup showed `.git/hooks/pre-commit` did not exist.
- **Fix it:** `pre-commit install`.
- **Prove it:** `pre-commit run --all-files` scanned every file already published and passed ([evidence 00-01](../evidence/ch-00/00-01-gitleaks-all-files.txt)), and every later commit shows the scan running.

The order of the last two matters. Installing the hook protects the future; only the full scan says anything about what was already pushed.

## Step 2: record the exact tools

Every later chapter assumes particular tool versions, so the chapter records them: Docker 28.5.1, kind v0.33.0 and kubectl v1.37.1 ([lines 65–69](../learn/ch-00-setup-and-threat-model.md), [evidence 00-02](../evidence/ch-00/00-02-tool-versions.txt)). Newer versions usually work; when something behaves differently, this table is the first place to look ([line 71](../learn/ch-00-setup-and-threat-model.md)).

## Step 3: a cluster described in one file

kind runs a real Kubernetes cluster as Docker containers, one container per node. It is not production, but it behaves like Kubernetes where this course needs it to: admission control, RBAC and network policy ([line 17](../learn/ch-00-setup-and-threat-model.md)).

The cluster has three nodes: one control plane and two workers. A single worker would hide behaviour that later chapters need, such as pods spreading across machines and traffic crossing between nodes ([line 75](../learn/ch-00-setup-and-threat-model.md)). The whole cluster is one file, [`infrastructure/kind/cluster.yaml`](/infrastructure/kind/cluster.yaml), and it deliberately starts with no port mappings and no extra settings; configuration is added only when a chapter needs it ([line 77](../learn/ch-00-setup-and-threat-model.md)).

![kubectl get nodes: the control plane and both workers Ready](../evidence/ch-00/00-03-kind-nodes.png)

All three nodes reported `Ready` ([evidence 00-03](../evidence/ch-00/00-03-kind-nodes.txt)), and their addresses sit on a private Docker network on the laptop: nothing in the cluster is reachable from the internet ([line 97](../learn/ch-00-setup-and-threat-model.md)).

## Step 4: prove it can be destroyed and rebuilt

The commands are wrapped in a [`Makefile`](/Makefile), with two deliberate details. `make up` is idempotent: if the cluster exists, it does nothing. And it waits until every node is `Ready` before it returns, so the next command never races a half-started cluster ([lines 106–107](../learn/ch-00-setup-and-threat-model.md)).

Then the chapter deletes the cluster and rebuilds it from the repository alone ([evidence: down](../evidence/ch-00/00-04-make-down.txt), [up](../evidence/ch-00/00-04-make-up.txt), [status](../evidence/ch-00/00-04-make-status.txt)). The new node ages prove it is a new cluster, and the node IP addresses changed, which is why later chapters refer to services by name and never by IP ([line 128](../learn/ch-00-setup-and-threat-model.md)).

## Step 5: the threat model

The rule this step sets is strict: every gate in later chapters must trace back to a threat written here, and a control that does not answer a listed threat is decoration ([line 132](../learn/ch-00-setup-and-threat-model.md)).

Threat modelling is framed as four questions: what are we building, what can go wrong, what are we going to do about it, and did we do a good job ([lines 134–139](../learn/ch-00-setup-and-threat-model.md)). Two tools help with the second question ([lines 143–144](../learn/ch-00-setup-and-threat-model.md)):

- **Trust boundaries**, the lines where data or control passes between parties that trust each other differently: the laptop and GitHub, a stranger's pull request and the pipeline, the registry and the cluster, the internet and the app.
- **STRIDE**, a checklist of six kinds of threat to ask about at each boundary: spoofing, tampering, repudiation, information disclosure, denial of service and elevation of privilege.

The result is [`docs/threat-model.md`](../threat-model.md). Its first version has 8 assets, 7 threat actors, 7 trust boundaries and 21 threats, each mapped to the OWASP Top 10:2025 or the OWASP CI/CD Top 10 and to the chapter that will address it. At this point every control is planned, and only the first threat, a committed secret, is partly in place ([line 155](../learn/ch-00-setup-and-threat-model.md)).

Three parts of it set the direction for the whole series.

**The boundary that matters most.** The chapter tells readers to start with TB4, the point where the cluster decides whether to trust an image: the heart of the project ([line 152](../learn/ch-00-setup-and-threat-model.md)). Two assets explain why. The signing identity matters because the cluster trusts whatever the pipeline signs, and write access to `main` matters because Argo CD deploys what `main` says ([threat model, lines 62–63](../threat-model.md)).

**The most likely attacker.** Of the seven threat actors, one is described as the most likely of all: the maintainer making a mistake ([threat model, line 79](../threat-model.md)). Chapter 0 had already supplied an example, the unscanned first commit.

**The uncomfortable tradeoff.** Threat T21 is the gate itself failing: the policy engine or signature check is down, so no deploy can happen, not even an emergency fix. The threat model calls it the project's uncomfortable tradeoff and leaves the decision, fail closed or fail open, to a later decision record ([threat model, line 146](../threat-model.md)).

The threat model is also explicit about what it does not defend: the developer's laptop itself, GitHub and the public Sigstore infrastructure, container escapes and kernel zero-days, large-scale DDoS, real personal data, and cloud IAM, each with a reason ([threat model, lines 150–161](../threat-model.md)). The chapter's advice is to read that section deliberately: honest limits are a sign of a serious threat model, not a weak one ([line 153](../learn/ch-00-setup-and-threat-model.md)).

## Five decisions, written down

The chapter records five decisions, each in its own decision record ([lines 168–174](../learn/ch-00-setup-and-threat-model.md)): one flagship project rather than two ([ADR-0001](../adr/0001-one-flagship-release-gate-and-owasp-pipeline.md)), documentation as Markdown in the repository ([ADR-0002](../adr/0002-documentation-as-code-in-the-repo.md)), a local kind cluster rather than a managed cloud one ([ADR-0003](../adr/0003-local-kind-cluster-not-managed-cloud.md)), separate application and platform pipelines with Argo CD applying changes ([ADR-0004](../adr/0004-separate-application-and-platform-pipelines.md)), and an expense-claims API as the workload ([ADR-0005](../adr/0005-expense-claims-api-as-the-workload.md)).

## What is not verified yet

The chapter ends with what it has not proven: the rebuild used the author's existing checkout, and a fresh clone on another machine has not been tested ([line 192](../learn/ch-00-setup-and-threat-model.md)).

That is the habit the whole series tries to keep: a claim is either linked to evidence, or listed as not yet verified.

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-00-setup-and-threat-model.md). Video walkthroughs of the series are on [YouTube](TODO-youtube-channel-url).

The next article is Chapter 1: the vulnerable app, its eleven planted flaws, and a pipeline that passes anyway.
