"""Generate clean, realistic PDF, DOCX, CSV, and MD documents for both mandatory demonstrations."""

from __future__ import annotations

from pathlib import Path
import pymupdf
from docx import Document as DocxDocument
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _write_pdf(path: Path, title: str, pages: list[tuple[str, list[str]]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    doc.set_metadata({"title": title, "author": "ForgeAI Demo Corpus Generator"})
    for heading, paragraphs in pages:
        page = doc.new_page()
        y = 54
        page.insert_text((50, y), heading, fontsize=14, fontname="helv")
        y += 26
        for para in paragraphs:
            rect = pymupdf.Rect(50, y, 545, 780)
            rc = page.insert_textbox(rect, para, fontsize=10.5, fontname="helv", align=0)
            # Estimate consumed vertical space safely
            lines_est = max(2, (len(para) // 78) + 2)
            y += lines_est * 14 + 8
            if rc < 0:
                page = doc.new_page()
                y = 54
    doc.save(str(path))
    doc.close()


def generate_hr_demo_docs(docs_dir: Path) -> None:
    docs_dir.mkdir(parents=True, exist_ok=True)

    # 1. PDF: Leave and Attendance Policy
    _write_pdf(
        docs_dir / "shore_leave_and_attendance_policy.pdf",
        "OceanLine Shore Staff Leave & Attendance Policy",
        [
            (
                "Section 1: Leave Entitlements (Shore Staff)",
                [
                    "1.1 Annual Paid Leave: Full-time shore staff accrue 22 working days of paid annual leave per calendar year, accrued monthly at 1.83 days per month. Up to 5 unused annual leave days may carry over into the next calendar year and must be used by March 31.",
                    "1.2 Sick Leave: Employees receive 12 paid sick leave days per year. Absences of 3 or more consecutive working days require a licensed medical practitioner certificate submitted to HR within 48 hours of return.",
                    "1.3 Parental Leave: Primary caregivers are entitled to 16 weeks of fully paid parental leave; secondary caregivers receive 4 weeks of paid parental leave within 12 months of birth or adoption.",
                    "1.4 Public Holidays: Shore offices observe 11 statutory public holidays per year according to the regional office calendar.",
                ],
            ),
            (
                "Section 2: Attendance, Core Hours & Hybrid Work",
                [
                    "2.1 Core Working Hours: Standard shore office hours are 09:00 to 17:30 Monday through Friday, with a 60-minute lunch break. Core collaboration hours are 10:00 to 16:00.",
                    "2.2 Attendance Grace Period & Tardiness: A 15-minute grace period applies at shift start. Arrivals after 09:15 without prior manager notification are logged as late attendance; three unexcused late arrivals in a month trigger an HR attendance review.",
                    "2.3 Hybrid Remote Work: Eligible shore employees who have completed their 3-month onboarding may work remotely up to 2 days per week (Tuesday or Thursday preferred) with written line-manager approval.",
                    "2.4 Overtime Policy: Non-exempt shore staff pre-authorized for overtime receive 1.5x hourly compensation on weekdays and 2.0x on statutory holidays.",
                ],
            ),
        ],
    )

    # 2. DOCX: Reimbursement Policy
    doc = DocxDocument()
    doc.add_heading("OceanLine Shore Staff Expense Reimbursement Policy", level=1)
    doc.add_heading("1. Travel Per Diem and Meals", level=2)
    doc.add_paragraph(
        "Employees on approved shore business travel receive a daily meal and incidental per diem of $75 USD for domestic trips and $120 USD for international trips. Itemized receipts are mandatory for any single expense above $25 USD."
    )
    doc.add_heading("2. Local Transit and Mileage", level=2)
    doc.add_paragraph(
        "Standard economy rail, bus, and ride-share fares for client or port visits are 100% reimbursable. Personal vehicle mileage is reimbursed at $0.62 USD per kilometer when pre-approved."
    )
    doc.add_heading("3. Submission Deadlines and Approval Matrix", level=2)
    doc.add_paragraph(
        "All expense claims must be submitted in the HR Expense Portal within 30 calendar days of the expense date. Claims up to $500 USD require line-manager approval; claims exceeding $500 USD require additional approval from the Finance Director. Reimbursements are paid out in the next bi-weekly payroll cycle."
    )
    doc.add_heading("4. Non-Reimbursable Expenses", level=2)
    doc.add_paragraph(
        "Alcoholic beverages, first-class or business-class airfare upgrades without VP sign-off, personal entertainment, traffic fines, and family companion travel are strictly non-reimbursable."
    )
    doc.save(str(docs_dir / "shore_reimbursement_policy.docx"))

    # 3. Markdown: Employee Benefits Guide
    (docs_dir / "shore_employee_benefits_guide.md").write_text(
        """# OceanLine Shore Staff Employee Benefits Guide

## Health, Dental, and Vision Insurance
Full-time shore staff are enrolled from day one in the Group Medical Plan with 90% employer premium coverage for the employee and 75% for eligible dependents. Dental and vision coverage is included at $2,000 annual dental cap and $400 biennial vision allowance.

## Annual Wellness Stipend
Employees receive a $600 USD annual wellness stipend reimbursable for gym memberships, fitness equipment, or mental-health coaching apps.

## Learning and Certification Budget
Each shore employee has an annual $1,500 USD professional development budget for job-relevant courses, maritime logistics certifications, or technical conferences with manager sign-off.

## Retirement Savings Match
After completing the 6-month probation period, OceanLine matches employee 401(k)/pension contributions dollar-for-dollar up to 5% of base annual salary.

## Commuter Pass Subsidy
Shore staff commuting to regional offices qualify for a 50% monthly public transit pass subsidy up to $150 USD per month.
""",
        encoding="utf-8",
    )


def generate_procurement_demo_docs(docs_dir: Path) -> None:
    docs_dir.mkdir(parents=True, exist_ok=True)

    # 1. CSV: Ship Spares Catalogue
    rows = [
        {"part_id": "SP-1001", "part_name": "Main Engine Fuel Injector Nozzle", "category": "Propulsion", "vessel_system": "Main Diesel Engine", "stock_qty": 18, "reorder_level": 6, "unit_price_usd": 420.00, "preferred_supplier": "Nordic Marine Spares AB", "alt_supplier": "Pacific Marine Parts Pte Ltd", "lead_time_days": 7},
        {"part_id": "SP-1002", "part_name": "Centrifugal Bilge Pump Impeller", "category": "Pumps", "vessel_system": "Bilge & Ballast", "stock_qty": 9, "reorder_level": 4, "unit_price_usd": 265.00, "preferred_supplier": "Pacific Marine Parts Pte Ltd", "alt_supplier": "Nordic Marine Spares AB", "lead_time_days": 5},
        {"part_id": "SP-1003", "part_name": "Turbocharger Bearing Kit", "category": "Propulsion", "vessel_system": "Turbocharger", "stock_qty": 3, "reorder_level": 4, "unit_price_usd": 1150.00, "preferred_supplier": "Nordic Marine Spares AB", "alt_supplier": "Pacific Marine Parts Pte Ltd", "lead_time_days": 10},
        {"part_id": "SP-1004", "part_name": "Hydraulic Steering Relief Valve", "category": "Hydraulics", "vessel_system": "Steering Gear", "stock_qty": 14, "reorder_level": 5, "unit_price_usd": 310.00, "preferred_supplier": "Nordic Marine Spares AB", "alt_supplier": "Pacific Marine Parts Pte Ltd", "lead_time_days": 6},
        {"part_id": "SP-1005", "part_name": "Plate Heat Exchanger Gasket Set", "category": "Cooling", "vessel_system": "Freshwater Cooling", "stock_qty": 25, "reorder_level": 8, "unit_price_usd": 145.00, "preferred_supplier": "Pacific Marine Parts Pte Ltd", "alt_supplier": "Nordic Marine Spares AB", "lead_time_days": 4},
        {"part_id": "SP-1006", "part_name": "Cylinder Liner O-Ring Pack", "category": "Propulsion", "vessel_system": "Main Diesel Engine", "stock_qty": 40, "reorder_level": 12, "unit_price_usd": 85.00, "preferred_supplier": "Pacific Marine Parts Pte Ltd", "alt_supplier": "Nordic Marine Spares AB", "lead_time_days": 3},
        {"part_id": "SP-1007", "part_name": "Auxiliary Generator AVR Module", "category": "Electrical", "vessel_system": "Aux Power Gen", "stock_qty": 2, "reorder_level": 3, "unit_price_usd": 890.00, "preferred_supplier": "Nordic Marine Spares AB", "alt_supplier": "Pacific Marine Parts Pte Ltd", "lead_time_days": 9},
        {"part_id": "SP-1008", "part_name": "Lube Oil Purifier Bowl Seal", "category": "Separation", "vessel_system": "Fuel & Lube Purifier", "stock_qty": 22, "reorder_level": 6, "unit_price_usd": 110.00, "preferred_supplier": "Pacific Marine Parts Pte Ltd", "alt_supplier": "Nordic Marine Spares AB", "lead_time_days": 4},
        {"part_id": "SP-1009", "part_name": "Sea Water Suction Strainer Basket", "category": "Piping", "vessel_system": "Sea Water Cooling", "stock_qty": 7, "reorder_level": 3, "unit_price_usd": 340.00, "preferred_supplier": "Nordic Marine Spares AB", "alt_supplier": "Pacific Marine Parts Pte Ltd", "lead_time_days": 8},
        {"part_id": "SP-1010", "part_name": "Exhaust Gas Temperature Thermocouple", "category": "Sensors", "vessel_system": "Main Diesel Engine", "stock_qty": 30, "reorder_level": 10, "unit_price_usd": 95.00, "preferred_supplier": "Pacific Marine Parts Pte Ltd", "alt_supplier": "Nordic Marine Spares AB", "lead_time_days": 3},
    ]
    pd.DataFrame(rows).to_csv(docs_dir / "spares_catalogue.csv", index=False)

    # 2. PDF: Supplier 1 — Nordic Marine Spares AB
    _write_pdf(
        docs_dir / "supplier_nordic_marine.pdf",
        "Supplier Profile: Nordic Marine Spares AB",
        [
            (
                "Nordic Marine Spares AB — Commercial Terms & Pricing",
                [
                    "Supplier ID: SUP-NORDIC | HQ: Gothenburg, Sweden | Certifications: ISO 9001, DNV-GL Class Approved.",
                    "Volume Discounts: Orders of 10 to 24 units of the same SKU receive a 5% unit discount. Orders of 25 or more units receive a 10% unit discount.",
                    "Port Delivery & Freight: Flat-rate courier delivery is $180 USD to Rotterdam port and $210 USD to Hamburg port. Standard European port dispatch lead time is 5 to 10 business days.",
                    "Warranty & Returns: All OEM propulsion, hydraulic, and electrical spares supplied by Nordic Marine Spares AB include a 12-month manufacturer warranty and 30-day unused return window.",
                ],
            )
        ],
    )

    # 3. PDF: Supplier 2 — Pacific Marine Parts Pte Ltd
    _write_pdf(
        docs_dir / "supplier_pacific_parts.pdf",
        "Supplier Profile: Pacific Marine Parts Pte Ltd",
        [
            (
                "Pacific Marine Parts Pte Ltd — Commercial Terms & Pricing",
                [
                    "Supplier ID: SUP-PACIFIC | HQ: Singapore | Hub Ports: Singapore & Busan | Certifications: ISO 9001, Lloyd's Register Approved.",
                    "Order Value Discount: Purchase orders with a merchandise subtotal of $5,000 USD or greater qualify for an 8% total merchandise discount.",
                    "Freight Options: Standard sea freight is $95 USD per shipment with 10-day transit. Express air-freight is $320 USD per shipment with guaranteed 3-day delivery to major Asian ports.",
                    "Warranty & Returns: Pacific Marine Parts provides a 6-month standard warranty on pumps, gaskets, seals, and sensors. Restocking fee of 15% applies to opened non-defective returns.",
                ],
            )
        ],
    )

    # 4. Markdown: Procurement Guidelines
    (docs_dir / "procurement_guidelines.md").write_text(
        """# Vessel Spares Procurement Guidelines

## Approval Authority Thresholds
- Up to $2,500 USD total order value: Approved by Procurement Officer.
- $2,501 to $15,000 USD total order value: Requires Fleet Superintendent approval.
- Above $15,000 USD total order value: Requires VP Technical Operations approval.

## Competitive Quote Requirement
Any single purchase order exceeding $3,000 USD requires written price and lead-time comparison between at least two approved suppliers (such as Nordic Marine Spares AB and Pacific Marine Parts Pte Ltd).

## Low-Stock Reorder Escalation
Items whose `stock_qty` is below `reorder_level` (for example SP-1003 Turbocharger Bearing Kit and SP-1007 Auxiliary Generator AVR Module) must be flagged as urgent replenishment items.
""",
        encoding="utf-8",
    )


if __name__ == "__main__":
    demo_root = ROOT / "demo_runs"
    generate_hr_demo_docs(demo_root / "hr_policy_assistant" / "documents")
    generate_procurement_demo_docs(demo_root / "ship_spares_procurement" / "documents")
    print("Generated HR and Procurement demo document collections.")
