import os
import django
from decimal import Decimal
from django.utils import timezone
import datetime

# Configure settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'assetflow_project.settings')
django.setup()

from assetflow.models import Department, User, AssetCategory, Asset, AssetAllocation, ResourceBooking, MaintenanceRequest, AuditCycle, AuditAsset, ActivityLog

def seed():
    print("Starting database seeding...")
    
    # Clear existing data to allow re-runs
    ActivityLog.objects.all().delete()
    AuditAsset.objects.all().delete()
    AuditCycle.objects.all().delete()
    MaintenanceRequest.objects.all().delete()
    ResourceBooking.objects.all().delete()
    AssetAllocation.objects.all().delete()
    Asset.objects.all().delete()
    AssetCategory.objects.all().delete()
    User.objects.all().delete()
    Department.objects.all().delete()

    print("Data cleaned.")

    # 1. Create Departments
    exec_dept = Department.objects.create(code="EXEC", name="Executive Leadership")
    eng_dept = Department.objects.create(code="ENG", name="Engineering & Development")
    hr_dept = Department.objects.create(code="HR", name="Human Resources")
    fin_dept = Department.objects.create(code="FIN", name="Finance & Accounting")
    mkt_dept = Department.objects.create(code="MKT", name="Sales & Marketing")
    print("Departments seeded.")

    # 2. Create Users
    admin_user = User.objects.create_superuser(
        username="admin", 
        email="admin@assetflow.com", 
        password="password123",
        first_name="Alice", 
        last_name="Smith",
        role="ADMIN"
    )
    
    manager = User.objects.create_user(
        username="manager", 
        email="manager@assetflow.com", 
        password="password123",
        first_name="Bob", 
        last_name="Jones",
        role="ASSET_MANAGER"
    )
    
    exec_head = User.objects.create_user(
        username="exechead", 
        email="exechead@assetflow.com", 
        password="password123",
        first_name="Charles", 
        last_name="Darwin",
        role="DEPT_HEAD",
        department=exec_dept
    )
    
    eng_head = User.objects.create_user(
        username="enghead", 
        email="enghead@assetflow.com", 
        password="password123",
        first_name="Diana", 
        last_name="Prince",
        role="DEPT_HEAD",
        department=eng_dept
    )
    
    emp1 = User.objects.create_user(
        username="employee1", 
        email="employee1@assetflow.com", 
        password="password123",
        first_name="Edward", 
        last_name="Nygma",
        role="EMPLOYEE",
        department=eng_dept
    )
    
    emp2 = User.objects.create_user(
        username="employee2", 
        email="employee2@assetflow.com", 
        password="password123",
        first_name="Fiona", 
        last_name="Gallagher",
        role="EMPLOYEE",
        department=hr_dept
    )
    
    emp3 = User.objects.create_user(
        username="employee3", 
        email="employee3@assetflow.com", 
        password="password123",
        first_name="Gary", 
        last_name="Oldman",
        role="EMPLOYEE",
        department=fin_dept
    )
    
    # Assign Heads back to department models
    exec_dept.head = exec_head
    exec_dept.save()
    eng_dept.head = eng_head
    eng_dept.save()
    print("Users and department link seeded.")

    # 3. Create Categories
    electronics = AssetCategory.objects.create(
        name="Electronics",
        description="Laptops, smartphones, tablets, monitors, and networking peripherals.",
        fields_schema={"warranty_period_months": "number", "power_rating_watts": "number"}
    )
    
    vehicles = AssetCategory.objects.create(
        name="Vehicles",
        description="Company cars, delivery vans, and electric shuttles.",
        fields_schema={"license_plate": "text", "fuel_type": "text", "last_service_date": "date"}
    )
    
    furniture = AssetCategory.objects.create(
        name="Furniture",
        description="Ergonomic chairs, sit-stand desks, bookshelves, and tables.",
        fields_schema={"material": "text", "dimensions": "text"}
    )
    print("Asset Categories seeded.")

    # 4. Create Assets
    # Available laptop
    asset1 = Asset.objects.create(
        name="MacBook Pro 16 M3 Max",
        category=electronics,
        serial_number="C02GG123PM",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=100),
        acquisition_cost=Decimal("3499.00"),
        condition="NEW",
        location="IT Storage Room 102",
        status="AVAILABLE",
        specs={"warranty_period_months": 24, "power_rating_watts": 140}
    )
    
    # Allocated laptop
    asset2 = Asset.objects.create(
        name="Lenovo ThinkPad T14 Gen 4",
        category=electronics,
        serial_number="PF43X123",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=200),
        acquisition_cost=Decimal("1250.00"),
        condition="GOOD",
        location="Engineering Room 204",
        status="ALLOCATED",
        current_holder=emp1,
        current_department=eng_dept,
        specs={"warranty_period_months": 12, "power_rating_watts": 65}
    )
    
    # Bookable tablet
    asset3 = Asset.objects.create(
        name="iPad Pro 11-inch M2",
        category=electronics,
        serial_number="DLXFG987",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=150),
        acquisition_cost=Decimal("899.00"),
        condition="GOOD",
        location="AV Equipment Locker B",
        status="AVAILABLE",
        is_bookable=True,
        specs={"warranty_period_months": 12, "power_rating_watts": 20}
    )
    
    # Available monitor
    asset4 = Asset.objects.create(
        name="Dell UltraSharp 27 Monitor U2723QE",
        category=electronics,
        serial_number="CN-0F3910-1234",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=300),
        acquisition_cost=Decimal("549.99"),
        condition="GOOD",
        location="IT Storage Room 102",
        status="AVAILABLE",
        specs={"warranty_period_months": 36, "power_rating_watts": 90}
    )
    
    # Allocated furniture
    asset5 = Asset.objects.create(
        name="Herman Miller Aeron Chair",
        category=furniture,
        serial_number="HM-AERON-992",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=400),
        acquisition_cost=Decimal("1450.00"),
        condition="GOOD",
        location="HR Desk 12",
        status="ALLOCATED",
        current_holder=emp2,
        current_department=hr_dept,
        specs={"material": "Mesh/Aluminum", "dimensions": "68x68x104 cm"}
    )
    
    # Bookable vehicle
    asset6 = Asset.objects.create(
        name="Tesla Model 3 Long Range",
        category=vehicles,
        serial_number="5YJ3E1EA12345",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=730),
        acquisition_cost=Decimal("45990.00"),
        condition="GOOD",
        location="Garage Space 14",
        status="AVAILABLE",
        is_bookable=True,
        specs={"license_plate": "CA-9928X", "fuel_type": "Electric", "last_service_date": "2026-05-15"}
    )
    
    # Bookable Conference Room (represented as bookable Asset)
    asset7 = Asset.objects.create(
        name="Executive Boardroom A",
        category=furniture,
        serial_number="ROOM-EXEC-A",
        acquisition_date=timezone.now().date() - datetime.timedelta(days=1000),
        acquisition_cost=Decimal("25000.00"),
        condition="GOOD",
        location="HQ Building 3rd Floor",
        status="AVAILABLE",
        is_bookable=True,
        specs={"material": "Teak Wood / Smart Glass", "dimensions": "800x400 cm"}
    )
    print("Assets seeded.")

    # 5. Create Allocations (Active and Past History)
    # Active allocation for ThinkPad
    alloc1 = AssetAllocation.objects.create(
        asset=asset2,
        allocated_to=emp1,
        allocated_department=eng_dept,
        allocated_by=manager,
        allocation_date=timezone.now() - datetime.timedelta(days=30),
        expected_return_date=timezone.now().date() + datetime.timedelta(days=60),
        is_active=True
    )
    
    # Active allocation for HM Chair
    alloc2 = AssetAllocation.objects.create(
        asset=asset5,
        allocated_to=emp2,
        allocated_department=hr_dept,
        allocated_by=manager,
        allocation_date=timezone.now() - datetime.timedelta(days=45),
        expected_return_date=timezone.now().date() - datetime.timedelta(days=5), # OVERDUE!
        is_active=True
    )
    
    # Past completed allocation
    alloc_old = AssetAllocation.objects.create(
        asset=asset1,
        allocated_to=emp3,
        allocated_department=fin_dept,
        allocated_by=manager,
        allocation_date=timezone.now() - datetime.timedelta(days=90),
        expected_return_date=timezone.now().date() - datetime.timedelta(days=60),
        return_date=timezone.now() - datetime.timedelta(days=62),
        return_condition="GOOD",
        return_notes="Returned on time. Staff transitioned desks.",
        is_active=False
    )
    print("Allocations history seeded.")

    # 6. Create Bookings
    booking1 = ResourceBooking.objects.create(
        asset=asset7,
        booked_by=emp1,
        booked_department=eng_dept,
        start_time=timezone.now() + datetime.timedelta(days=1, hours=9),
        end_time=timezone.now() + datetime.timedelta(days=1, hours=10),
        status="UPCOMING",
        notes="Sprint Planning Review & Demos"
    )
    
    booking2 = ResourceBooking.objects.create(
        asset=asset6,
        booked_by=emp2,
        booked_department=hr_dept,
        start_time=timezone.now() - datetime.timedelta(hours=2),
        end_time=timezone.now() + datetime.timedelta(hours=2),
        status="ONGOING",
        notes="Offsite recruiting interviews"
    )
    print("Resource bookings seeded.")

    # 7. Create Maintenance Requests
    # Resolved ticket
    maint_old = MaintenanceRequest.objects.create(
        asset=asset2,
        raised_by=emp1,
        description="Keyboard key 'E' is sticking and missing keystrokes.",
        priority="LOW",
        status="RESOLVED",
        technician=admin_user,
        resolution_notes="Cleaned switch with isopropyl alcohol and blew with compressed air. Restored operation.",
        created_at=timezone.now() - datetime.timedelta(days=15),
        actioned_date=timezone.now() - datetime.timedelta(days=14)
    )
    
    # Pending ticket
    maint_new = MaintenanceRequest.objects.create(
        asset=asset4,
        raised_by=manager,
        description="Display flickers randomly and sometimes shows vertical lines.",
        priority="HIGH",
        status="PENDING",
        created_at=timezone.now() - datetime.timedelta(days=1)
    )
    print("Maintenance history seeded.")

    # 8. Create Audit Cycle
    audit_cycle = AuditCycle.objects.create(
        name="Q3 2026 Electronics Audit",
        department_scope=eng_dept,
        location_scope="Engineering",
        start_date=timezone.now().date() - datetime.timedelta(days=2),
        end_date=timezone.now().date() + datetime.timedelta(days=10),
        status="IN_PROGRESS",
        created_by=admin_user
    )
    
    # Add scoped assets
    AuditAsset.objects.create(
        audit_cycle=audit_cycle,
        asset=asset2, # Thinkpad (allocated to emp1 in eng_dept)
        auditor=manager,
        status="PENDING"
    )
    print("Audit Cycle seeded.")

    # 9. Create Activity Logs
    ActivityLog.objects.create(
        user=admin_user,
        action="System Seeding Done",
        details="Pre-loaded test database for Odoo Hackathon 2026."
    )
    
    ActivityLog.objects.create(
        user=manager,
        action="Asset Checked Out",
        details=f"Checked out Lenovo ThinkPad ({asset2.tag}) to {emp1.username}."
    )
    print("Activity logs seeded.")
    print("Database seeding completed successfully with zero errors!")

if __name__ == '__main__':
    seed()
