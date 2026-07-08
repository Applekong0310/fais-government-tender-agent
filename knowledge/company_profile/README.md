# Company Profile

Put FAIS's official **company profile document** here - the formatted
PDF/brochure a tender submission expects (company background, services,
organization chart, key personnel, etc.), not the structured YAML data in
`config/company_profile.yaml` (which is separate and still used by the
matching/scoring pipeline).

Any file placed in this folder is treated as evidence that FAIS has a
company profile document ready when the Proposal Readiness Checker
(`src/fais_agent/knowledge/`, `manual_review.assess_readiness()`) checks a
tender that requires a company profile.

- Filenames don't matter - the checker only looks at whether this folder
  has *any* file in it.
- Keep the profile current (registration number, address, services
  offered) - the checker only confirms a file exists, not that its
  contents are up to date.
- This folder is gitignored (except this README) - the real document is
  never committed to the repository.

See also `knowledge/portfolio/` for marketing/portfolio materials, which
is a separate, broader category not directly checked by the readiness
checker.
