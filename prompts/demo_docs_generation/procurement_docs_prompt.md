# Synthesized Ship-Spares Procurement Document Generation Prompt

Generate a realistic multi-format procurement knowledge base for marine vessel spare parts:
1. `spares_catalogue.csv` — 12 marine spare parts with columns: `part_id`, `part_name`, `category`, `vessel_system`, `stock_qty`, `reorder_level`, `unit_price_usd`, `preferred_supplier`, `alt_supplier`, `lead_time_days`.
2. `supplier_nordic_marine.pdf` — Nordic Marine Spares AB supplier profile: pricing tier discounts (5% discount on orders >= 10 units, 10% on >= 25 units), 12-month warranty, port delivery fees (Rotterdam \$180 flat, Hamburg \$210 flat), and ISO 9001 / DNV-GL certification details.
3. `supplier_pacific_parts.pdf` — Pacific Marine Parts Pte Ltd supplier profile: express air-freight option (+ \$320, 3-day delivery), standard sea freight (\$95, 10-day delivery), bulk discount (8% for orders >= \$5,000), 6-month standard warranty, and Singapore/Busan hub terms.
4. `procurement_guidelines.md` — Approval thresholds (up to \$2,500 Procurement Officer; \$2,501–\$15,000 Fleet Superintendent; >\$15,000 VP Technical), mandatory dual-quote rule for purchases over \$3,000, and emergency stockout escalation protocol.

Ensure part numbers, prices, and supplier discounts cross-reference cleanly across the CSV and PDFs.
