# ADR-0009: The pipeline signs the hardened image keylessly; the cluster runs only that signature

- **Status:** Accepted
- **Date:** 2026-12-26
- **Decided by:** Lucien Tanyi

## Context

Chapter 5 proved the hardened app stops all 11 attacks. Nothing yet proves that the image running in the cluster is the one that passed those gates. Anyone who can push an image or edit a manifest could run something else under the same name. Chapter 6 needs two things: the pipeline must sign exactly the image it tested and scanned, and the cluster must refuse any image of ours that was not signed that way.

Until now the hardened image was copied into kind with `kind load`. A Cosign signature is not stored inside the image; it is a separate object in the registry, next to the image. Kyverno verifies by asking the registry for it. An image that exists only inside kind has nowhere for a signature to live, so the image has to come from a real registry.

Constraints: $0, no long-lived secrets (ADR-0003, D-043), and the repository is public.

## Options considered

### Where the signing identity comes from

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Keyless Cosign with GitHub's OIDC identity | No private key exists to leak or rotate; the certificate names the exact repo, workflow and branch; every signature is recorded in the public Rekor log | Depends on public Sigstore services (Fulcio, Rekor) and on GitHub's token service |
| B. Cosign key pair stored as a GitHub secret | Works offline; no third-party log | A private key to protect and rotate; whoever reads the secret can sign anything, from anywhere |

### Where the image lives

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Public GHCR package | Cluster pulls anonymously: no credential in the cluster; how real clusters work; free for public repos | Package visibility must be switched to public once, by hand |
| B. Private GHCR + pull secret | Image not publicly downloadable | A GitHub token in the cluster for pulls and for Kyverno's signature lookups, to protect an image whose source is already public |
| C. Local registry inside kind | No external pull | Relies on `cosign copy`, deprecated in Cosign v3.0.5; the signature still names GitHub, so no real independence |

## Decision

Keyless Cosign (option A) and a public GHCR package (option A).

- `hardened-ci.yml` gains a `publish` job that runs only on a push to `main` and only after `test`, `sast` and `build` pass. It loads the exact image the `build` job scanned (image ID checked), pushes it as `ghcr.io/lucien95/owasp-gated-release/claims-api:sha-<commit>`, signs the **digest** with Cosign v3.1.7 (binary pinned and checksum-verified), then runs `cosign verify` with the same identity the cluster requires.
- The identity: subject `https://github.com/lucien95/owasp-gated-release/.github/workflows/hardened-ci.yml@refs/heads/main`, issuer `https://token.actions.githubusercontent.com`.
- Kyverno `ImageValidatingPolicy` (`policies.kyverno.io/v1`) refuses pods whose images match our GHCR repository unless they carry that signature.

## Why

The trust statement becomes "built and tested by this repo's main-branch pipeline", not "signed by whoever holds key X". There is no signing key on any laptop or in any secret store.

## Rejected alternative

A key pair in a GitHub secret. It is the familiar pattern, but a key that can sign from anywhere is exactly what an attacker wants to steal, and it would be the most valuable secret in the repo.

## Consequences

- The cluster must reach `ghcr.io` and Sigstore's public services to admit the hardened API. Offline, the hardened API cannot start (fails closed).
- The vulnerable app is not signed and keeps using `kind load` (ADR-0007: only the hardened image is ever signed).
- **Limit:** the policy covers images from our GHCR repository only. Postgres (`mirror.gcr.io`) and any other registry are not verified. Restricting which registries are allowed at all is a separate rule.
- **Limit:** a signature proves where an image was built, not that it is safe. It is only as good as the gates before it (Chapters 2–5).
- **Open risk:** Cosign v3 stores signatures in the new Sigstore bundle format; Kyverno v1.20 reading them from GHCR is verified in Chapter 6's evidence, not assumed.
