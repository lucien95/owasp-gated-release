# Chapter 6: Sign and prove

> **Status:** Done (tag `ch-06`)
> **Time:** about 3 hours · **Cost:** $0 (public GHCR package, free GitHub runners) · **You will need:** the repository at tag `ch-05`, the kind cluster with Kyverno from Chapter 4, a GitHub account

## Goal

By the end of this chapter, `hardened-ci` pushes the exact images it tested and scanned to GitHub Container Registry, combines them into one multi-architecture image and signs it with no private key anywhere, and the cluster runs our image only if that signature names this repository's pipeline on `main`.

## Why this matters

Chapter 5 proved the hardened app stops all 11 attacks. But only for the image that passed `hardened-ci`. Nothing yet tied the image *running in the cluster* to that pipeline. Anyone able to push to the registry, or to edit a manifest, could run something else under the same name.

A signature closes that gap: the cluster stops trusting names and starts checking evidence. It is the "prove it" half of a release: not "the tests passed, trust me", but a statement the cluster verifies for itself.

Maps to: OWASP Top 10:2025 **A08 Software or Data Integrity Failures** and **A03 Software Supply Chain Failures**.

## Concepts first

- **A signature lives next to the image, not inside it.** Cosign stores it in the registry, linked to the image's digest. That is why `kind load` could not be used any more: an image that exists only inside kind has nowhere for a signature to live.
- **Keyless signing.** The pipeline asks GitHub for a short-lived identity token (OIDC). Sigstore's certificate authority (Fulcio) exchanges it for a certificate valid for about ten minutes, naming *this repo, this workflow, this branch*. Cosign signs with it, records the signature in a public transparency log (Rekor) and throws the key away. There is no private key to store, rotate or leak. Same idea as Workload Identity Federation in Google Cloud: trust *who is asking*, not *who holds a key*.
- **Sign the digest, never the tag.** A tag like `latest` can be moved to other content; a digest (`sha256:…`) is the content.
- **A multi-architecture image** is an index pointing at one image per CPU type. A machine pulling it gets the one for its own CPU.
- **A policy that can only say yes proves nothing.** The check that matters is the refusal.

## Before you start

- Starting point: `git checkout ch-05`
- `kubectl get validatingpolicies` shows both Chapter 4 policies `READY true`.
- The hardened app runs in `claims-hardened` (Chapter 5).

## Steps

### Step 1: Decide where the identity and the image come from

Two decisions, recorded in [ADR-0009](../adr/0009-keyless-signing-and-image-verification.md):

- **Keyless Cosign with GitHub's identity**, not a key pair in a GitHub secret. A key that can sign from anywhere is exactly what an attacker wants to steal.
- **A public GHCR package**, not a private one with a pull token in the cluster (a credential to protect, for an image whose source code is already public), and not a local registry (it would rely on `cosign copy`, deprecated in Cosign v3).

Versions checked on 2026-12-26 against the official releases: **Cosign v3.1.7** (published 2026-12-17), binary pinned and checksum-verified, the same way Gitleaks and Trivy are installed.

### Step 2: Build on Intel and ARM, push what was scanned

[`.github/workflows/hardened-ci.yml`](../../.github/workflows/hardened-ci.yml) now builds the image twice, natively, in a matrix:

| Job | Runner | Why |
| --- | --- | --- |
| `build (amd64)` | `ubuntu-latest` (Intel) | Most servers and CI machines |
| `build (arm64)` | `ubuntu-24.04-arm` | Apple Silicon laptops, including the lab's kind cluster |

Each build job runs every Chapter 3 and 5 gate on its own image (non-root check, Trivy dependency and Dockerfile gates, image report, SBOM). Then, on a push to `main` only, it pushes the image **it just scanned** as an unsigned per-architecture tag, and hands the **digest** (not the tag) to the next job.

The image carries the label `org.opencontainers.image.source=https://github.com/lucien95/owasp-gated-release`, which links the GHCR package to the repository.

### Step 3: Combine, then sign

The `publish` job runs only on `main` and only after `test`, `sast` and both builds pass. It is the only job with `id-token: write`, the permission that makes signing possible.

```bash
docker buildx imagetools create -t "$IMAGE:sha-<commit>" "$amd64_digest" "$arm64_digest"
# refuse to sign unless linux/amd64 AND linux/arm64 are in the index
cosign sign --yes "$IMAGE@$index_digest"
cosign verify "$IMAGE@$index_digest" \
  --certificate-identity "https://github.com/lucien95/owasp-gated-release/.github/workflows/hardened-ci.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"
```

The last step verifies with exactly the two values the cluster will check: if CI cannot verify it, the cluster would refuse it too.

Evidence: [06-01](../evidence/ch-06/06-01-ci-sign-and-verify.txt), the run summary: `linux/amd64, linux/arm64`, `Cosign v3.1.7: verified`.

After the first push, the package was switched to **Public** in its GitHub settings, so the cluster pulls it anonymously.

### Step 4: Teach the cluster to check the signature

[`verify-hardened-image-signature.yaml`](../../infrastructure/k8s/policies/verify-hardened-image-signature.yaml) is a Kyverno `ImageValidatingPolicy` (`policies.kyverno.io/v1`):

- **Which images:** those matching `ghcr.io/lucien95/owasp-gated-release/*`.
- **Who must have signed:** subject `…/.github/workflows/hardened-ci.yml@refs/heads/main`, issuer `https://token.actions.githubusercontent.com`. A signature from another branch, another workflow of this repo, or anyone else does not match.
- **`mutateDigest: true`:** Kyverno replaces a tag with the digest it verified, so the pod runs exactly the bytes that were checked.
- **`failurePolicy: Fail`:** if Kyverno cannot reach the registry or Sigstore, the pod is refused, not allowed.

```bash
kubectl apply -f infrastructure/k8s/policies/verify-hardened-image-signature.yaml
kubectl get imagevalidatingpolicies.policies.kyverno.io
```

### Step 5: Run the signed image

[`20-api.yaml`](../../infrastructure/k8s/hardened/20-api.yaml) now references the signed multi-arch image by digest, and `make hardened` no longer builds or `kind load`s anything:

```bash
make hardened
kubectl get pod -n claims-hardened -l app=claims-api \
  -o jsonpath='{.items[0].spec.containers[0].image}{"\n"}'
```

Expected: the pod runs `ghcr.io/lucien95/owasp-gated-release/claims-api@sha256:c04fcd28…`. Evidence: [06-02](../evidence/ch-06/06-02-deploy-signed-image.txt).

### Step 6: Prove it can say no

A policy that allows a good image looks exactly like a policy that allows everything. [`scripts/check_image_signatures.sh`](../../scripts/check_image_signatures.sh) sends the **same** well-behaved pod twice, as a server-side dry run (admission runs, nothing is created). The pod passes the Chapter 4 policies, so the only difference is the signature:

```bash
bash scripts/check_image_signatures.sh "sha-$(git rev-parse --short=12 HEAD)-arm64"
```

| Image | Expected | Result |
| --- | --- | --- |
| The multi-arch image signed by `hardened-ci` on `main` | ALLOWED | ALLOWED |
| The unsigned ARM-only tag from the same repository | DENIED | DENIED: `no signatures found` |

Evidence: [06-03](../evidence/ch-06/06-03-signed-allowed-unsigned-denied.txt).

## Break it, catch it, fix it, prove it

1. **Break it:** an image in our own repository that the pipeline never signed.
2. **Catch it:** the cluster refuses it at admission, before any pod exists.
3. **Fix it:** the only way in is through `hardened-ci` on `main`: every gate, then the signature.
4. **Prove it:** the same pod, signed vs unsigned: allowed vs denied.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| Signing identity | Keyless (GitHub OIDC + Sigstore) | Key pair in a GitHub secret | No key to steal or rotate; the certificate names repo, workflow and branch |
| Image home | Public GHCR package | Private GHCR + pull token; local registry in kind | No credential in the cluster; `cosign copy` is deprecated |
| CPU architectures | Native Intel + ARM builds, one signed index | ARM only; Intel + QEMU emulation | ARM-only breaks reproduction on Intel machines; emulation pulls images from Docker Hub, which refused our runners in Chapter 4 |
| Getting the scanned image to the publish job | Each build job pushes its own image | `docker save` → artifact → `docker load` | On an Intel runner the ARM image's ID changed, so "same image that was scanned" could not be checked |
| Policy scope | Our GHCR repository only | Every image in the cluster | Postgres comes from `mirror.gcr.io` and is not ours to sign; written down as a limit |

## What broke

1. **The first commit committed nothing.** `git add` was skipped, so `git commit` had nothing staged (`no changes added to commit`). Twice.
2. **GHCR refused the push** (`denied`, run #3): the new package was not linked to the repository. Fixed by granting the repository Write access in the package settings, then for good with the `org.opencontainers.image.source` label.
3. **Cosign tried to sign an image on Docker Hub** (run #4). The script took the first digest Docker listed, which was a local name with no registry; Cosign assumed Docker Hub. Nothing was signed. Lesson: never take "item 0" from a list you did not build. The script now picks the `ghcr.io` digest by matching it, and fails if there is none.
4. **The signed image could not run on the Mac.** `docker pull` said `no matching manifest for linux/arm64/v8`: CI runners are Intel, the kind cluster is ARM. Before this chapter the image was built on the laptop, so this never showed.
5. **The pipeline refused to sign its own image** (run #5). The ARM image's ID changed after `docker save`/`docker load` on an Intel runner. The check was right; the design was wrong. Never weaken a safety check to make a pipeline pass.

## Known limits

- **Only our images are checked.** Postgres and any other registry are not verified by this policy.
- **No freshness, no revocation.** Any image this workflow ever signed on `main` stays acceptable, including the first, Intel-only image signed during this chapter. The policy checks *who* signed, not *how recently*.
- **A signature proves where an image was built, not that it is safe.** It is only as good as the gates before it (Chapters 2 to 5).
- **The cluster needs the internet** (GHCR and Sigstore) to admit the hardened API. Offline, it fails closed.

## Checkpoint

- [x] `hardened-ci` builds natively on Intel and ARM; each build pushes the image it scanned
- [x] `publish` signs one multi-arch index, keyless, and verifies it with the cluster's identity
- [x] Kyverno `ImageValidatingPolicy` `READY true`
- [x] The hardened app runs the signed GHCR image, pinned by digest
- [x] Same pod: signed image allowed, unsigned image from the same repository denied

## Check your understanding

1. Why could the hardened image no longer be loaded with `kind load` once signatures were checked?
2. What exactly does the certificate in a keyless signature say, and which two of its values does the policy compare?
3. Why sign the digest and not the tag `sha-<commit>`?
4. The `publish` job has `id-token: write`; the build jobs do not. What could someone do with `id-token: write` in a job that runs on every pull request?
5. The policy allowed the signed image. Why was that not enough to trust it, and what was the test that was?
6. Name one image the policy would still admit that you would not want running.

## Clean up

Nothing to clean up; the policy and the signed app stay for the next chapters. To remove the policy: `kubectl delete imagevalidatingpolicy verify-hardened-image-signature`. The GHCR package can be deleted from its settings page on GitHub.

## Next

Chapter 7: The release decision and GitOps. Argo CD becomes the only thing that changes the cluster, deploying from Git what the pipeline signed.
