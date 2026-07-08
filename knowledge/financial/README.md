# Financial Documents

Put FAIS's financial statements and bank guarantee capacity documents
here - audited financial statements, bank reference/facility letters,
bank guarantee confirmation letters, etc.

Any file placed in this folder is treated as evidence that FAIS can
support a bank guarantee / has the financial documents on hand when the
Proposal Readiness Checker (`src/fais_agent/knowledge/`,
`manual_review.assess_readiness()`) checks a tender that requires a bank
guarantee or financial statement.

- Filenames don't matter - the checker only looks at whether this folder
  has *any* file in it.
- Keep documents current (most tenders expect a recent financial year) -
  the checker only confirms a file exists, not that it's current.
- This folder is gitignored (except this README) - these are sensitive
  documents and are never committed to the repository.
