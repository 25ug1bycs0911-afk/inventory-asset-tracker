"""Add sample records for the demonstration. Run once: python seed_data.py"""
from backend import crud
from backend.database import init_db
from backend.schemas import AllocationCreate, Asset

SAMPLES = [
    ("Dell Latitude 5440", "Computer", "DL-5440-001", "2025-06-12", "Good", "CSE Lab 1"),
    ("HP ProDesk 400", "Computer", "HP-400-014", "2024-08-03", "Fair", "CSE Lab 2"),
    ("Epson EB-X49", "Projector", "EP-X49-002", "2025-01-20", "Good", "Seminar Hall"),
    ("Cisco Catalyst 2960", "Networking Device", "CS-2960-007", "2023-11-15", "Good", "Server Room"),
    ("TP-Link Access Point", "Networking Device", "TP-AP-021", "2024-02-09", "Needs Repair", "CSE Lab 1"),
    ("Digital Oscilloscope", "Laboratory Equipment", "OSC-100-003", "2025-09-01", "New", "Electronics Lab"),
]

init_db()
if crud.list_assets():
    raise SystemExit("Database already has assets. Nothing added.")
for row in SAMPLES:
    crud.create_asset(Asset(**dict(zip(Asset.model_fields, row))))
crud.allocate(AllocationCreate(asset_id=1, assigned_to="Prof. Anita Rao", assigned_date="2026-07-01"))
crud.allocate(AllocationCreate(asset_id=3, assigned_to="Mr. Kiran Kumar", assigned_date="2026-11-10"))
print("Sample data added.")
