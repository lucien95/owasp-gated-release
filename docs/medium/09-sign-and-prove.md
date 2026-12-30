---
title: Same Pod, Two Images: Signed Is Allowed, Unsigned Is Denied
title_alt: Keyless Image Signing in a Lab, and the Refusal That Proves It Works
canonical: docs/medium/09-sign-and-prove.md
seo_title: Keyless Cosign Signing and Kyverno Image Verification in a Lab
seo_description: Chapter 6 of a Kubernetes security lab: images signed with no private key, verified at admission, and the same pod allowed when signed and denied when not.
slug: same-pod-two-images-signed-allowed-unsigned-denied
topics: Supply Chain Security, Kubernetes, DevSecOps, GitHub Actions, Sigstore
---
# Same Pod, Two Images: Signed Is Allowed, Unsigned Is Denied

*Chapter 6 of a lab release path: the pipeline signs the exact image it tested, with no private key anywhere, and the cluster runs it only if the signature names this repository's pipeline on main*

Chapter 5 of this series proved that the hardened app stops all eleven planted attacks, but only for the image that passed its pipeline. Nothing yet tied the image *running in the cluster* to that pipeline. Anyone able to push to the registry, or to edit a manifest, could run something else under the same name ([Chapter 6, line 12](../learn/ch-06-sign-and-prove.md)).

A signature closes that gap: the cluster stops trusting names and starts checking evidence. It is the "prove it" half of a release: not "the tests passed, trust me", but a statement the cluster verifies for itself ([line 14](../learn/ch-06-sign-and-prove.md)).

Everything below is a lab: a public GitHub repository, free GitHub runners, a public container package and a local kind cluster.

## Four ideas first

The chapter starts with the concepts it depends on ([lines 20–24](../learn/ch-06-sign-and-prove.md)):

- **A signature lives next to the image, not inside it.** Cosign stores it in the registry, linked to the image's digest. That is why an image loaded straight into kind could no longer be used: it has nowhere for a signature to live.
- **Keyless signing.** The pipeline asks GitHub for a short-lived identity token. Sigstore's certificate authority exchanges it for a certificate valid for about ten minutes, naming this repository, this workflow and this branch. Cosign signs with it, records the signature in a public transparency log and throws the key away. There is no private key to store, rotate or leak.
- **Sign the digest, never the tag.** A tag can be moved to other content; a digest is the content.
- **A policy that can only say yes proves nothing.** The check that matters is the refusal.

## Two decisions

The chapter records two decisions in [ADR-0009](../adr/0009-keyless-signing-and-image-verification.md) ([lines 36–39](../learn/ch-06-sign-and-prove.md)):

- **Keyless signing with GitHub's identity,** not a key pair in a GitHub secret. A key that can sign from anywhere is exactly what an attacker wants to steal.
- **A public package on GitHub Container Registry,** not a private one with a pull token in the cluster, which would be a credential to protect for an image whose source is already public.

Cosign is pinned and checksum-verified, the same way as the secret and image scanners in earlier chapters ([line 41](../learn/ch-06-sign-and-prove.md)).

## Push what was scanned, then sign the digest

The pipeline now builds the image twice, natively: once on an Intel runner and once on an ARM runner, because the lab's kind cluster runs on an Apple Silicon laptop ([lines 45–50](../learn/ch-06-sign-and-prove.md)). Each build job runs every Chapter 3 and Chapter 5 gate on its own image. Then, on a push to `main` only, it pushes the image **it just scanned**, and hands the **digest**, not the tag, to the next job ([line 52](../learn/ch-06-sign-and-prove.md)).

A `publish` job runs only on `main`, and only after the tests, the code scan and both builds pass. It is the only job with `id-token: write`, the permission that makes signing possible ([line 58](../learn/ch-06-sign-and-prove.md)). It combines the two images into one multi-architecture index, refuses to sign unless both CPU types are in it, signs the index by digest, and then verifies the signature with exactly the two values the cluster will check: the workflow identity on `main`, and GitHub's token issuer. If CI cannot verify it, the cluster would refuse it too ([lines 60–69](../learn/ch-06-sign-and-prove.md)). The run summary records both architectures and `verified` ([line 71](../learn/ch-06-sign-and-prove.md), [evidence](../evidence/ch-06/06-01-ci-sign-and-verify.txt)).

## The cluster checks the signature

A Kyverno image policy, [`verify-hardened-image-signature.yaml`](/infrastructure/k8s/policies/verify-hardened-image-signature.yaml), tells the cluster what to require ([lines 79–82](../learn/ch-06-sign-and-prove.md)):

- **Which images:** those in this repository's container package.
- **Who must have signed:** this repository's `hardened-ci.yml` workflow on `refs/heads/main`, with GitHub's token issuer. A signature from another branch, another workflow of this repository or anyone else does not match.
- **The digest it verified:** Kyverno replaces a tag with the digest it checked, so the pod runs exactly the bytes that were checked.
- **Fail closed:** if Kyverno cannot reach the registry or Sigstore, the pod is refused.

The hardened app's manifest now references the signed image by digest, and the deploy target no longer builds or loads anything locally. The pod runs the image from the registry, pinned by digest ([lines 91–99](../learn/ch-06-sign-and-prove.md), [evidence](../evidence/ch-06/06-02-deploy-signed-image.txt)).

## Prove it can say no

A policy that allows a good image looks exactly like a policy that allows everything ([line 103](../learn/ch-06-sign-and-prove.md)). So [a script](/scripts/check_image_signatures.sh) sends the **same** well-behaved pod twice, as a server-side dry run: admission runs, and nothing is created. The pod passes the Chapter 4 policies, so the only difference between the two requests is the image's signature. The result ([lines 109–112](../learn/ch-06-sign-and-prove.md), [evidence](../evidence/ch-06/06-03-signed-allowed-unsigned-denied.txt)):

- **The multi-architecture image signed by the pipeline on `main`:** expected allowed, and **allowed**.
- **An unsigned ARM-only tag from the same repository:** expected denied, and **denied**, with `no signatures found`.

That pair is the chapter's proof: an image in the project's own repository that the pipeline never signed is refused at admission, before any pod exists ([lines 118–121](../learn/ch-06-sign-and-prove.md)).

## What broke

The chapter lists five failures on the way ([lines 135–139](../learn/ch-06-sign-and-prove.md)):

1. **The first commit committed nothing,** twice: `git add` was skipped.
2. **The registry refused the first push,** because the new package was not linked to the repository. A label on the image now links them.
3. **Cosign tried to sign an image on Docker Hub.** The script took the first digest Docker listed, which was a local name with no registry, so Cosign assumed Docker Hub. Nothing was signed. The script now picks the registry digest by matching it, and fails if there is none. The chapter's lesson: never take "item 0" from a list you did not build.
4. **The signed image could not run on the Mac.** CI runners are Intel and the kind cluster is ARM, which never showed while the image was built on the laptop. That is why the pipeline now builds both.
5. **The pipeline refused to sign its own image.** An earlier design moved the ARM image between jobs as a saved file, and on an Intel runner its ID changed, so "the same image that was scanned" could not be checked. The check was right and the design was wrong; each build job now pushes its own image ([line 130](../learn/ch-06-sign-and-prove.md)). The chapter's rule: never weaken a safety check to make a pipeline pass.

## What a signature does not prove

The chapter is explicit about the limits ([lines 143–146](../learn/ch-06-sign-and-prove.md)):

- **Only this project's images are checked.** The database image comes from a public mirror and is not verified by this policy.
- **No freshness, no revocation.** Any image this workflow ever signed on `main` stays acceptable, including the first, Intel-only image signed during this chapter. The policy checks *who* signed, not *how recently*.
- **A signature proves where an image was built, not that it is safe.** It is only as good as the gates before it.
- **The cluster needs the internet** to admit the hardened API. Offline, it fails closed.

That third limit becomes the subject of Chapter 9. The cluster checks *who* signed; it does not check that the gates passed.

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-06-sign-and-prove.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 7: the release decision and GitOps. Argo CD becomes the only thing that changes the cluster, deploying from Git what the pipeline signed.
