from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from django.conf import settings

class Department(models.Model):
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('INACTIVE', 'Inactive'),
    ]
    
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=50, unique=True)
    head = models.ForeignKey(
        'User', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='headed_departments'
    )
    parent = models.ForeignKey(
        'self', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='sub_departments'
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE')

    def __str__(self):
        return f"{self.name} ({self.code})"


class User(AbstractUser):
    ROLE_CHOICES = [
        ('ADMIN', 'Admin'),
        ('ASSET_MANAGER', 'Asset Manager'),
        ('DEPT_HEAD', 'Department Head'),
        ('EMPLOYEE', 'Employee'),
    ]
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('INACTIVE', 'Inactive'),
    ]
    
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, default='EMPLOYEE')
    department = models.ForeignKey(
        Department, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='employees'
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE')

    # Use email or username for auth
    REQUIRED_FIELDS = ['email']

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"


class AssetCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    fields_schema = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.name


class Asset(models.Model):
    CONDITION_CHOICES = [
        ('NEW', 'New'),
        ('GOOD', 'Good'),
        ('FAIR', 'Fair'),
        ('POOR', 'Poor'),
        ('DAMAGED', 'Damaged'),
    ]
    STATUS_CHOICES = [
        ('AVAILABLE', 'Available'),
        ('ALLOCATED', 'Allocated'),
        ('RESERVED', 'Reserved'),
        ('UNDER_MAINTENANCE', 'Under Maintenance'),
        ('LOST', 'Lost'),
        ('RETIRED', 'Retired'),
        ('DISPOSED', 'Disposed'),
    ]

    name = models.CharField(max_length=255)
    category = models.ForeignKey(AssetCategory, on_delete=models.CASCADE, related_name='assets')
    tag = models.CharField(max_length=50, unique=True, blank=True)
    serial_number = models.CharField(max_length=100, blank=True, null=True)
    acquisition_date = models.DateField(default=timezone.now)
    acquisition_cost = models.DecimalField(max_digits=12, decimal_places=2)
    condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, default='NEW')
    location = models.CharField(max_length=255)
    is_bookable = models.BooleanField(default=False, help_text="Designates if this is a shared/bookable resource")
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='AVAILABLE')
    
    current_holder = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='held_assets'
    )
    current_department = models.ForeignKey(
        Department, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='allocated_assets'
    )
    
    specs = models.JSONField(default=dict, blank=True, help_text="Dynamic values for category schema fields")

    def save(self, *args, **kwargs):
        if not self.tag:
            last_asset = Asset.objects.all().order_by('-id').first()
            if last_asset and last_asset.tag and last_asset.tag.startswith('AF-'):
                try:
                    num = int(last_asset.tag.split('-')[1])
                    self.tag = f"AF-{num + 1:04d}"
                except (ValueError, IndexError):
                    self.tag = "AF-0001"
            else:
                self.tag = "AF-0001"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.tag})"


class AssetAllocation(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='allocations')
    allocated_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='allocations')
    allocated_department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='allocations')
    allocated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='managed_allocations')
    allocation_date = models.DateTimeField(default=timezone.now)
    expected_return_date = models.DateField(null=True, blank=True)
    return_date = models.DateTimeField(null=True, blank=True)
    return_notes = models.TextField(blank=True, null=True)
    return_condition = models.CharField(max_length=50, blank=True, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        target = self.allocated_to.username if self.allocated_to else (self.allocated_department.name if self.allocated_department else "Unspecified")
        return f"Allocation: {self.asset.tag} to {target}"


class TransferRequest(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='transfers')
    requested_from = models.ForeignKey(User, on_delete=models.CASCADE, related_name='transfers_outgoing')
    requested_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name='transfers_incoming')
    requested_department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='transfers_incoming_dept')
    requested_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='transfers_initiated')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    request_date = models.DateTimeField(default=timezone.now)
    actioned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='transfers_approved')
    actioned_date = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Transfer Request: {self.asset.tag} from {self.requested_from.username} to {self.requested_to.username}"


class ResourceBooking(models.Model):
    STATUS_CHOICES = [
        ('UPCOMING', 'Upcoming'),
        ('ONGOING', 'Ongoing'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    ]

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='bookings')
    booked_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bookings')
    booked_department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='bookings')
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='UPCOMING')
    notes = models.TextField(blank=True, null=True)

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.start_time >= self.end_time:
            raise ValidationError("Start time must be before end time.")
        
        # Check overlaps
        overlapping = ResourceBooking.objects.filter(
            asset=self.asset,
            status__in=['UPCOMING', 'ONGOING'],
            start_time__lt=self.end_time,
            end_time__gt=self.start_time
        )
        if self.pk:
            overlapping = overlapping.exclude(pk=self.pk)
            
        if overlapping.exists():
            raise ValidationError("This resource is already booked during the selected time window.")

    def __str__(self):
        return f"Booking: {self.asset.name} by {self.booked_by.username}"


class MaintenanceRequest(models.Model):
    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('TECH_ASSIGNED', 'Technician Assigned'),
        ('IN_PROGRESS', 'In Progress'),
        ('RESOLVED', 'Resolved'),
    ]

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='maintenance_requests')
    raised_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='raised_maintenance')
    description = models.TextField()
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='MEDIUM')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    technician = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_maintenance')
    resolution_notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    actioned_date = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Maint. Request: {self.asset.tag} - {self.status}"


class AuditCycle(models.Model):
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
    ]

    name = models.CharField(max_length=255)
    department_scope = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    location_scope = models.CharField(max_length=255, null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DRAFT')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_audits')

    def __str__(self):
        return self.name


class AuditAsset(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('VERIFIED', 'Verified'),
        ('MISSING', 'Missing'),
        ('DAMAGED', 'Damaged'),
    ]

    audit_cycle = models.ForeignKey(AuditCycle, on_delete=models.CASCADE, related_name='audit_assets')
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='audit_records')
    auditor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='assigned_audits')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    notes = models.TextField(blank=True, null=True)
    verified_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"{self.audit_cycle.name} - {self.asset.tag}: {self.status}"


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    message = models.TextField()
    type = models.CharField(max_length=100) # e.g. OVERDUE, TRANSFER, MAINTENANCE, AUDIT, BOOKING
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"Notification for {self.user.username}: {self.message[:30]}"


class ActivityLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='activity_logs')
    action = models.CharField(max_length=255)
    details = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        username = self.user.username if self.user else "System"
        return f"{username} at {self.created_at}: {self.action}"
