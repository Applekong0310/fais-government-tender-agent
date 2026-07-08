# ISO Certificates

Put FAIS's current **ISO certification(s)** here (e.g. ISO 9001 Quality
Management, ISO 14001, or others FAIS holds) - a scanned/exported PDF of
each certificate.

Any file placed in this folder is treated as evidence that FAIS holds a
valid ISO certification when the Proposal Readiness Checker
(`src/fais_agent/knowledge/`, `manual_review.assess_readiness()`) checks a
tender that requires ISO certification.

- Filenames don't matter - the checker only looks at whether this folder
  has *any* file in it.
- Keep certificates current. An expired certificate here will still be
  detected as "present" - the checker does not read expiry dates, so
  double-check validity yourself before relying on a "Ready" result.
- This folder is gitignored (except this README) - real certificates are
  never committed to the repository.
