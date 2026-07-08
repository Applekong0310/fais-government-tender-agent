# CIDB Certificates

Put FAIS's current **CIDB (Construction Industry Development Board)
Malaysia** registration certificate(s) here - e.g. a scanned/exported PDF
of the certificate itself.

Any file placed in this folder is treated as evidence that FAIS holds a
valid CIDB registration when the Proposal Readiness Checker
(`src/fais_agent/knowledge/`, `manual_review.assess_readiness()`) checks a
tender that requires CIDB registration.

- Filenames don't matter - the checker only looks at whether this folder
  has *any* file in it.
- Keep the certificate current. An expired certificate here will still be
  detected as "present" - the checker does not read expiry dates, so
  double-check validity yourself before relying on a "Ready" result.
- This folder is gitignored (except this README) - real certificates are
  never committed to the repository.
