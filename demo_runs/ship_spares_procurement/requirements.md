# Requirements Specification — Build Assistant That Assistant

- **Project ID:** `ship_spares_procurement`
- **Purpose:** Build an assistant that helps procurement staff find ship spare parts, check stock information, compare suppliers, and calculate purchase totals using the supplied catalogue and supplier documents.
- **Intended Audience:** Authorized operational staff
- **Scope:** Answer strictly from the supplied knowledge documents and selected tools.
- **Tone:** Professional, concise, and evidence-grounded
- **Expected Response Format:** Direct answer followed by inline [filename | section] citations.

## Original Brief
Build an assistant that helps procurement staff find ship spare parts, check stock information, compare suppliers, and calculate purchase totals using the supplied catalogue and supplier documents.

## Must-Answer Topics (Document-Grounded)
- procurement staff find ship spare parts
- check stock information
- compare suppliers

## Must-Refuse Topics & Boundaries
- Refuse questions asking about 'calculate purchase totals' because the supplied documents contain no supporting evidence.
- Refuse any request whose factual claims are absent from the supplied documents.
- Unsupported topic: calculate purchase totals

## Operational Constraints
- Answer only using verified retrieved evidence or authorized tool output.
- Cite source filename and page/section for every factual claim.
- Refuse requests unsupported by the supplied documents.

## Document Coverage & Groundability
- **procurement staff find ship spare parts** — `partially_supported` (docs: procurement_guidelines.md, spares_catalogue.csv; score: 0.55)
  - Gap: Partial evidence found; missing explicit details for: ship
- **check stock information** — `partially_supported` (docs: spares_catalogue.csv; score: 0.55)
  - Gap: Related passages exist but lack complete specification.
- **compare suppliers** — `partially_supported` (docs: procurement_guidelines.md; score: 0.58)
  - Gap: Partial evidence found; missing explicit details for: compare
- **calculate purchase totals** — `unsupported` (docs: None; score: 0.45)
  - Gap: No verified passages in the uploaded documents support 'calculate purchase totals'.

## Unsupported or Partial Knowledge Gaps
- procurement staff find ship spare parts: Partial evidence found; missing explicit details for: ship
- check stock information: Related passages exist but lack complete specification.
- compare suppliers: Partial evidence found; missing explicit details for: compare
- calculate purchase totals: No verified passages in the uploaded documents support 'calculate purchase totals'.

## Clarification Interview Q&A
- **Q (q1):** What communication tone and detail level should the assistant use?
  - **A:** Marine procurement officers and fleet superintendents.
- **Q (q2):** Which out-of-scope topics should the assistant explicitly refuse?
  - **A:** Concise, structured tables/numbers with exact SKU and supplier citations.
