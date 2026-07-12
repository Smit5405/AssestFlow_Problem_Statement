from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.core.exceptions import ValidationError
from decimal import Decimal
import datetime

from .models import (
    Department, User, AssetCategory, Asset, AssetAllocation,
    ResourceBooking, MaintenanceRequest, AuditCycle, AuditAsset
)

class AssetFlowSystemTests(TestCase):
    def setUp(self):
        # Create departments
        self.eng_dept = Department.objects.create(code="ENG", name="Engineering")
        self.hr_dept = Department.objects.create(code="HR", name="Human Resources")
        
        # Create users
        self.admin = User.objects.create_superuser(
            username="admin", email="admin@test.com", password="password123", role="ADMIN"
        )
        self.manager = User.objects.create_user(
            username="manager", email="mgr@test.com", password="password123", role="ASSET_MANAGER"
        )
        self.employee1 = User.objects.create_user(
            username="employee1", email="emp1@test.com", password="password123", role="EMPLOYEE", department=self.eng_dept
        )
        self.employee2 = User.objects.create_user(
            username="employee2", email="emp2@test.com", password="password123", role="EMPLOYEE", department=self.hr_dept
        )

        # Create categories
        self.electronics = AssetCategory.objects.create(
            name="Electronics", fields_schema={"warranty_months": "number"}
        )

        # Create assets
        self.laptop1 = Asset.objects.create(
            name="Laptop 1", category=self.electronics, serial_number="SN1001",
            acquisition_cost=Decimal("1000.00"), location="Room 1", status="AVAILABLE"
        )
        self.laptop2 = Asset.objects.create(
            name="Laptop 2", category=self.electronics, serial_number="SN1002",
            acquisition_cost=Decimal("1000.00"), location="Room 1", status="AVAILABLE",
            is_bookable=True
        )
        
        self.client = Client()

    def test_double_allocation_prevention(self):
        """Test that the system blocks checkout of an already allocated asset."""
        # Log in as manager
        self.client.login(username="manager", password="password123")
        
        # 1. First checkout succeeds
        response = self.client.post(reverse('checkout_asset'), {
            'asset_id': self.laptop1.id,
            'allocated_to_id': self.employee1.id,
        })
        self.assertEqual(response.status_code, 302)
        self.laptop1.refresh_from_db()
        self.assertEqual(self.laptop1.status, 'ALLOCATED')
        self.assertEqual(self.laptop1.current_holder, self.employee1)

        # 2. Second checkout of the same asset fails with error message
        response = self.client.post(reverse('checkout_asset'), {
            'asset_id': self.laptop1.id,
            'allocated_to_id': self.employee2.id,
        })
        self.assertEqual(response.status_code, 302)
        # Verify status did not change holder
        self.laptop1.refresh_from_db()
        self.assertEqual(self.laptop1.current_holder, self.employee1)

    def test_booking_overlap_validation(self):
        """Test that overlapping timeslots for resource bookings are rejected."""
        now = timezone.now()
        
        # 1. Create booking 1: 9:00 AM - 10:00 AM
        booking1 = ResourceBooking.objects.create(
            asset=self.laptop2,
            booked_by=self.employee1,
            start_time=now + datetime.timedelta(hours=1),
            end_time=now + datetime.timedelta(hours=2),
            status='UPCOMING'
        )
        
        # 2. Create overlapping booking: 9:30 AM - 10:30 AM (should fail validation)
        booking2 = ResourceBooking(
            asset=self.laptop2,
            booked_by=self.employee2,
            start_time=now + datetime.timedelta(hours=1.5),
            end_time=now + datetime.timedelta(hours=2.5),
            status='UPCOMING'
        )
        with self.assertRaises(ValidationError):
            booking2.clean()
            
        # 3. Consecutive booking: 10:00 AM - 11:00 AM (should succeed)
        booking3 = ResourceBooking(
            asset=self.laptop2,
            booked_by=self.employee2,
            start_time=now + datetime.timedelta(hours=2),
            end_time=now + datetime.timedelta(hours=3),
            status='UPCOMING'
        )
        try:
            booking3.clean()
        except ValidationError:
            self.fail("Consecutive time slots starting when previous ends should not raise ValidationError.")

    def test_role_based_access_control(self):
        """Verify role security checks block normal employees from Admin pages."""
        # 1. Admin login can access Org Setup
        self.client.login(username="admin", password="password123")
        response = self.client.get(reverse('org_setup'))
        self.assertEqual(response.status_code, 200)
        self.client.logout()

        # 2. Employee login redirected with access denied error
        self.client.login(username="employee1", password="password123")
        response = self.client.get(reverse('org_setup'))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('dashboard')))

    def test_maintenance_lifecycle(self):
        """Test maintenance ticket state transitions and status auto-updates."""
        self.client.login(username="manager", password="password123")
        
        # 1. Raise repair request
        req = MaintenanceRequest.objects.create(
            asset=self.laptop1, raised_by=self.employee1, description="Broken hinge", priority="HIGH", status="PENDING"
        )
        self.assertEqual(self.laptop1.status, 'AVAILABLE')
        
        # 2. Approve request moves asset to UNDER_MAINTENANCE
        self.client.post(reverse('approve_maintenance'), {
            'request_id': req.id,
            'technician_id': self.employee2.id,
        })
        maint = MaintenanceRequest.objects.get(id=req.id)
        self.assertEqual(maint.status, 'APPROVED')
        self.laptop1.refresh_from_db()
        self.assertEqual(self.laptop1.status, 'UNDER_MAINTENANCE')

        # 3. Resolve ticket moves asset back to AVAILABLE
        self.client.post(reverse('resolve_maintenance'), {
            'request_id': req.id,
            'asset_condition': 'GOOD',
            'resolution_notes': 'Hinge replaced.',
        })
        maint.refresh_from_db()
        self.assertEqual(maint.status, 'RESOLVED')
        self.laptop1.refresh_from_db()
        self.assertEqual(self.laptop1.status, 'AVAILABLE')
        self.assertEqual(self.laptop1.condition, 'GOOD')

    def test_audit_cycle_closure_status_updates(self):
        """Test that closing an audit cycle sets confirmed missing items to LOST."""
        # Create audit cycle
        cycle = AuditCycle.objects.create(
            name="Test Audit", start_date=timezone.now().date(), end_date=timezone.now().date(),
            status='IN_PROGRESS', created_by=self.admin
        )
        
        # Allocate laptop 1 to employee 1, so it is in scope
        self.laptop1.status = 'ALLOCATED'
        self.laptop1.current_holder = self.employee1
        self.laptop1.current_department = self.eng_dept
        self.laptop1.save()
        
        # Scope it in audit cycle
        item = AuditAsset.objects.create(
            audit_cycle=cycle, asset=self.laptop1, auditor=self.manager, status='PENDING'
        )

        # Manager marks it MISSING
        self.client.login(username="manager", password="password123")
        self.client.post(reverse('verify_audit_asset'), {
            'audit_asset_id': item.id,
            'status': 'MISSING',
            'notes': 'Could not locate in office.',
        })
        
        item.refresh_from_db()
        self.assertEqual(item.status, 'MISSING')
        self.assertEqual(self.laptop1.status, 'ALLOCATED') # Status shouldn't change until cycle is closed
        
        # Admin closes cycle
        self.client.login(username="admin", password="password123")
        self.client.post(reverse('close_audit', args=[cycle.id]))
        
        # Verify cycle is completed and asset is LOST
        cycle.refresh_from_db()
        self.assertEqual(cycle.status, 'COMPLETED')
        self.laptop1.refresh_from_db()
        self.assertEqual(self.laptop1.status, 'LOST')
