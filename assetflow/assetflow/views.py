from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import JsonResponse
from django.db.models import Q, Count
from django.core.exceptions import ValidationError
import json
from decimal import Decimal

from .models import (
    Department, User, AssetCategory, Asset, AssetAllocation, 
    TransferRequest, ResourceBooking, MaintenanceRequest, 
    AuditCycle, AuditAsset, Notification, ActivityLog
)

# Helper logs and notifications
def log_activity(user, action, details=""):
    ActivityLog.objects.create(user=user, action=action, details=details)

def notify_user(user, message, type="INFO"):
    Notification.objects.create(user=user, message=message, type=type)


# --- AUTHENTICATION VIEWS ---

def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, 'assetflow/auth/signup.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, "Username is already taken.")
            return render(request, 'assetflow/auth/signup.html')

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email is already registered.")
            return render(request, 'assetflow/auth/signup.html')

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role='EMPLOYEE' # Strictly creates Employee status by default
        )
        login(request, user)
        log_activity(user, "User Registered", f"Account created as an Employee: {username}")
        messages.success(request, f"Welcome to AssetFlow, {user.username}! Your account has been registered.")
        return redirect('dashboard')

    return render(request, 'assetflow/auth/signup.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=username, password=password)
        if user is not None:
            if user.status == 'INACTIVE':
                messages.error(request, "Your account has been deactivated. Please contact an administrator.")
                return render(request, 'assetflow/auth/login.html')
            
            login(request, user)
            log_activity(user, "User Login Successful")
            messages.success(request, f"Logged in successfully. Welcome back, {user.username}!")
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, 'assetflow/auth/login.html')


def logout_view(request):
    if request.method == 'POST' or request.method == 'GET': # support both for ease of testing
        if request.user.is_authenticated:
            log_activity(request.user, "User Logout Successful")
            logout(request)
            messages.success(request, "You have been logged out.")
        return redirect('login')


# --- DASHBOARD VIEW ---

@login_required
def dashboard(request):
    # Calculate stats
    kpis = {
        'available_assets': Asset.objects.filter(status='AVAILABLE').count(),
        'allocated_assets': Asset.objects.filter(status='ALLOCATED').count(),
        'maintenance_assets': Asset.objects.filter(status='UNDER_MAINTENANCE').count(),
        'active_bookings': ResourceBooking.objects.filter(status__in=['UPCOMING', 'ONGOING']).count(),
    }

    # Fetch overdue returns (expected return date < today)
    today = timezone.now().date()
    overdue_allocations_raw = AssetAllocation.objects.filter(
        is_active=True,
        expected_return_date__lt=today,
        return_date__isnull=True
    ).select_related('asset', 'allocated_to', 'allocated_department')
    
    overdue_allocations = []
    for alloc in overdue_allocations_raw:
        delta = today - alloc.expected_return_date
        alloc.days_overdue = delta.days
        overdue_allocations.append(alloc)

    # Gather charts data
    categories_stats = Asset.objects.values('category__name').annotate(count=Count('id'))
    category_labels = [item['category__name'] for item in categories_stats]
    category_values = [item['count'] for item in categories_stats]

    maint_stats = MaintenanceRequest.objects.values('priority').annotate(count=Count('id'))
    maint_labels = ['Critical', 'High', 'Medium', 'Low']
    maint_values = [0, 0, 0, 0]
    for stat in maint_stats:
        if stat['priority'] == 'CRITICAL':
            maint_values[0] = stat['count']
        elif stat['priority'] == 'HIGH':
            maint_values[1] = stat['count']
        elif stat['priority'] == 'MEDIUM':
            maint_values[2] = stat['count']
        elif stat['priority'] == 'LOW':
            maint_values[3] = stat['count']

    booking_stats = ResourceBooking.objects.values('status').annotate(count=Count('id'))
    booking_labels = ['Upcoming', 'Ongoing', 'Completed', 'Cancelled']
    booking_values = [0, 0, 0, 0]
    for stat in booking_stats:
        if stat['status'] == 'UPCOMING':
            booking_values[0] = stat['count']
        elif stat['status'] == 'ONGOING':
            booking_values[1] = stat['count']
        elif stat['status'] == 'COMPLETED':
            booking_values[2] = stat['count']
        elif stat['status'] == 'CANCELLED':
            booking_values[3] = stat['count']

    chart_data = {
        'categories': {'labels': category_labels, 'values': category_values},
        'maintenance': {'labels': maint_labels, 'values': maint_values},
        'bookings': {'labels': booking_labels, 'values': booking_values},
    }

    context = {
        'kpis': kpis,
        'overdue_allocations': overdue_allocations,
        'chart_data': chart_data
    }
    return render(request, 'assetflow/dashboard.html', context)


# --- ORGANIZATION SETUP VIEWS (Admin only) ---

@login_required
def org_setup(request):
    if request.user.role != 'ADMIN':
        messages.error(request, "Access Denied: You must be an administrator to access organization settings.")
        return redirect('dashboard')

    departments = Department.objects.all().select_related('head', 'parent')
    categories = AssetCategory.objects.all()
    employees = User.objects.all().select_related('department')

    context = {
        'departments': departments,
        'categories': categories,
        'employees': employees
    }
    return render(request, 'assetflow/org_setup.html', context)


@login_required
def promote_employee(request, emp_id):
    if request.user.role != 'ADMIN':
        messages.error(request, "Access Denied: Only administrators can update employee roles.")
        return redirect('dashboard')

    if request.method == 'POST':
        employee = get_object_or_404(User, id=emp_id)
        role = request.POST.get('role')
        dept_id = request.POST.get('department')
        
        old_role = employee.role
        employee.role = role
        
        if dept_id:
            employee.department = get_object_or_404(Department, id=dept_id)
        else:
            employee.department = None
            
        employee.save()
        
        log_activity(
            request.user, 
            "Promoted Employee Role", 
            f"Employee {employee.username} promoted from {old_role} to {role} and assigned to dept ID {dept_id}"
        )
        notify_user(employee, f"Your system role has been updated to {employee.get_role_display()} by Admin.", "ROLE_PROMOTION")
        messages.success(request, f"Employee {employee.username} details successfully updated.")
        
    return redirect('org_setup')


@login_required
def add_department(request):
    if request.user.role != 'ADMIN':
        messages.error(request, "Access Denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        code = request.POST.get('code').upper()
        name = request.POST.get('name')
        parent_id = request.POST.get('parent')
        head_id = request.POST.get('head')

        if Department.objects.filter(code=code).exists():
            messages.error(request, f"Department code {code} already exists.")
            return redirect('org_setup')

        dept = Department(code=code, name=name)
        if parent_id:
            dept.parent = get_object_or_404(Department, id=parent_id)
        if head_id:
            dept.head = get_object_or_404(User, id=head_id)
            
        dept.save()
        log_activity(request.user, "Created Department", f"Created department {name} ({code})")
        messages.success(request, f"Department {name} created successfully.")
        
    return redirect('org_setup')


@login_required
def edit_department(request):
    if request.user.role != 'ADMIN':
        messages.error(request, "Access Denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        dept_id = request.POST.get('id')
        dept = get_object_or_404(Department, id=dept_id)
        
        dept.code = request.POST.get('code').upper()
        dept.name = request.POST.get('name')
        
        parent_id = request.POST.get('parent')
        if parent_id:
            dept.parent = get_object_or_404(Department, id=parent_id)
        else:
            dept.parent = None
            
        head_id = request.POST.get('head')
        if head_id:
            dept.head = get_object_or_404(User, id=head_id)
        else:
            dept.head = None
            
        dept.status = request.POST.get('status')
        dept.save()
        
        log_activity(request.user, "Updated Department", f"Modified department details: {dept.name}")
        messages.success(request, f"Department {dept.name} details updated successfully.")
        
    return redirect('org_setup')


@login_required
def add_category(request):
    if request.user.role != 'ADMIN':
        messages.error(request, "Access Denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        
        # Parse dynamic schemas fields
        schema_keys = request.POST.getlist('schema_keys')
        schema_types = request.POST.getlist('schema_types')
        
        fields_schema = {}
        for key, val_type in zip(schema_keys, schema_types):
            clean_key = key.lower().replace(" ", "_").strip()
            if clean_key:
                fields_schema[clean_key] = val_type

        if AssetCategory.objects.filter(name__iexact=name).exists():
            messages.error(request, f"Category '{name}' already exists.")
            return redirect('org_setup')

        cat = AssetCategory.objects.create(name=name, description=description, fields_schema=fields_schema)
        log_activity(request.user, "Created Asset Category", f"Added category '{name}' with specs schema: {fields_schema}")
        messages.success(request, f"Asset Category '{name}' created.")
        
    return redirect('org_setup')


# --- ASSET DIRECTORY VIEWS ---

@login_required
def assets(request):
    query = request.GET.get('q')
    category_id = request.GET.get('category')
    status = request.GET.get('status')
    bookable = request.GET.get('bookable')

    assets_list = Asset.objects.all().select_related('category', 'current_holder', 'current_department')

    if query:
        assets_list = assets_list.filter(
            Q(name__icontains=query) |
            Q(tag__icontains=query) |
            Q(serial_number__icontains=query) |
            Q(location__icontains=query)
        )
    if category_id:
        assets_list = assets_list.filter(category_id=category_id)
    if status:
        assets_list = assets_list.filter(status=status)
    if bookable:
        assets_list = assets_list.filter(is_bookable=True)

    categories = AssetCategory.objects.all()
    status_choices = Asset.STATUS_CHOICES

    context = {
        'assets': assets_list,
        'categories': categories,
        'status_choices': status_choices,
        'query': query,
        'selected_category': category_id,
        'selected_status': status,
        'selected_bookable': bookable
    }
    return render(request, 'assetflow/assets.html', context)


@login_required
def register_asset(request):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied: Only Admins or Asset Managers can register assets.")
        return redirect('assets')

    if request.method == 'POST':
        name = request.POST.get('name')
        cat_id = request.POST.get('category')
        serial_number = request.POST.get('serial_number')
        location = request.POST.get('location')
        acquisition_date = request.POST.get('acquisition_date')
        acquisition_cost = request.POST.get('acquisition_cost')
        condition = request.POST.get('condition')
        is_bookable = request.POST.get('is_bookable') == '1'

        category = get_object_or_404(AssetCategory, id=cat_id)
        
        # Parse custom specs starting with spec_
        specs = {}
        for key in request.POST.keys():
            if key.startswith('spec_'):
                clean_key = key.replace('spec_', '')
                specs[clean_key] = request.POST.get(key)

        asset = Asset.objects.create(
            name=name,
            category=category,
            serial_number=serial_number,
            location=location,
            acquisition_date=acquisition_date,
            acquisition_cost=Decimal(acquisition_cost),
            condition=condition,
            is_bookable=is_bookable,
            specs=specs,
            status='AVAILABLE'
        )
        
        log_activity(request.user, "Asset Registered", f"Registered new asset: {asset.name} ({asset.tag})")
        messages.success(request, f"Asset {asset.name} successfully registered with Tag: {asset.tag}")
        
    return redirect('assets')


@login_required
def asset_history(request, asset_id):
    asset = get_object_or_404(Asset, id=asset_id)
    history = []
    
    # 1. Registration log
    # Find active log details containing this tag
    logs = ActivityLog.objects.filter(details__icontains=asset.tag).order_by('created_at')
    for log in logs:
        history.append({
            'action': log.action,
            'date': log.created_at.strftime("%b %d, %Y %I:%M %p"),
            'details': log.details
        })
        
    # 2. Allocations details
    allocs = AssetAllocation.objects.filter(asset=asset).order_by('allocation_date')
    for alloc in allocs:
        holder = alloc.allocated_to.username if alloc.allocated_to else (alloc.allocated_department.name if alloc.allocated_department else "Organization")
        history.append({
            'action': "Asset Checked Out",
            'date': alloc.allocation_date.strftime("%b %d, %Y %I:%M %p"),
            'details': f"Allocated to {holder} by manager {alloc.allocated_by.username}."
        })
        if alloc.return_date:
            history.append({
                'action': "Asset Returned",
                'date': alloc.return_date.strftime("%b %d, %Y %I:%M %p"),
                'details': f"Checked back in. Condition: {alloc.return_condition}. Notes: {alloc.return_notes}."
            })
            
    # Sort history chronological
    history.sort(key=lambda x: x['date'], reverse=True)
    return JsonResponse({'history': history})


# --- ALLOCATIONS & TRANSFERS VIEWS ---

@login_required
def allocations(request):
    active_allocations = AssetAllocation.objects.filter(is_active=True).select_related('asset', 'allocated_to', 'allocated_department')
    pending_transfers = TransferRequest.objects.filter(status='PENDING').select_related('asset', 'requested_from', 'requested_to', 'requested_by')
    
    # Context helpers for checkout select inputs
    all_assets = Asset.objects.all()
    employees = User.objects.filter(status='ACTIVE')
    departments = Department.objects.filter(status='ACTIVE')

    # Flag overdue logic
    today = timezone.now().date()
    for alloc in active_allocations:
        if alloc.expected_return_date and alloc.expected_return_date < today:
            alloc.is_overdue = True
        else:
            alloc.is_overdue = False

    context = {
        'active_allocations': active_allocations,
        'pending_transfers': pending_transfers,
        'all_assets': all_assets,
        'employees': employees,
        'departments': departments
    }
    return render(request, 'assetflow/allocations.html', context)


@login_required
def checkout_asset(request):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied: Only Admins or Asset Managers can checkout assets.")
        return redirect('allocations')

    if request.method == 'POST':
        asset_id = request.POST.get('asset_id')
        user_id = request.POST.get('allocated_to_id')
        dept_id = request.POST.get('allocated_dept_id')
        expected_return_date = request.POST.get('expected_return_date') or None

        asset = get_object_or_404(Asset, id=asset_id)
        
        # Double checkout prevention validation
        if asset.status == 'ALLOCATED':
            messages.error(request, f"Conflict: Asset {asset.tag} is already checked out. Please initiate a Transfer Request.")
            return redirect('allocations')

        allocated_to = None
        allocated_dept = None
        target_name = ""
        
        if user_id:
            allocated_to = get_object_or_404(User, id=user_id)
            target_name = allocated_to.username
        elif dept_id:
            allocated_dept = get_object_or_404(Department, id=dept_id)
            target_name = f"Dept: {allocated_dept.code}"
        else:
            messages.error(request, "You must select an Employee or Department target.")
            return redirect('allocations')

        # Perform allocation
        alloc = AssetAllocation.objects.create(
            asset=asset,
            allocated_to=allocated_to,
            allocated_department=allocated_dept,
            allocated_by=request.user,
            expected_return_date=expected_return_date,
            is_active=True
        )

        asset.status = 'ALLOCATED'
        asset.current_holder = allocated_to
        asset.current_department = allocated_dept
        asset.save()

        log_activity(request.user, "Asset Allocated", f"Allocated {asset.tag} to {target_name}. Expected return: {expected_return_date}")
        if allocated_to:
            notify_user(allocated_to, f"Asset {asset.name} ({asset.tag}) has been checked out to you by {request.user.username}.", "ALLOCATION")
            
        messages.success(request, f"Asset {asset.tag} successfully allocated to {target_name}.")
        
    return redirect('allocations')


@login_required
def return_asset(request):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied.")
        return redirect('allocations')

    if request.method == 'POST':
        alloc_id = request.POST.get('allocation_id')
        return_condition = request.POST.get('return_condition')
        return_notes = request.POST.get('return_notes')

        alloc = get_object_or_404(AssetAllocation, id=alloc_id)
        asset = alloc.asset

        # Process return check-in
        alloc.return_date = timezone.now()
        alloc.return_condition = return_condition
        alloc.return_notes = return_notes
        alloc.is_active = False
        alloc.save()

        # Update asset status
        asset.status = 'AVAILABLE'
        old_holder = asset.current_holder
        asset.current_holder = None
        asset.current_department = None
        asset.condition = return_condition
        asset.save()

        log_activity(request.user, "Asset Returned", f"Processed check-in for {asset.tag}. Notes: {return_notes}")
        if old_holder:
            notify_user(old_holder, f"Asset {asset.name} ({asset.tag}) return has been approved and checked-in.", "RETURN")

        messages.success(request, f"Asset {asset.tag} successfully returned and marked available.")
        
    return redirect('allocations')


@login_required
def request_transfer(request):
    if request.method == 'POST':
        asset_id = request.POST.get('asset_id')
        requested_to_id = request.POST.get('requested_to_id')

        asset = get_object_or_404(Asset, id=asset_id)
        requested_to = get_object_or_404(User, id=requested_to_id)
        
        if not asset.current_holder:
            messages.error(request, "This asset is not currently allocated. You can check it out directly.")
            return redirect('allocations')
            
        if asset.current_holder == requested_to:
            messages.error(request, "Proposed holder already owns this asset.")
            return redirect('allocations')

        transfer = TransferRequest.objects.create(
            asset=asset,
            requested_from=asset.current_holder,
            requested_to=requested_to,
            requested_by=request.user,
            status='PENDING'
        )

        log_activity(request.user, "Requested Asset Transfer", f"Requested transfer of {asset.tag} from {asset.current_holder.username} to {requested_to.username}")
        
        # Notify current owner & managers
        notify_user(asset.current_holder, f"Transfer request raised: {request.user.username} wants to transfer {asset.name} ({asset.tag}) to {requested_to.username}.", "TRANSFER")
        notify_user(requested_to, f"You are the target of an asset transfer request for {asset.name} ({asset.tag}). Pending approval.", "TRANSFER")
        
        messages.success(request, f"Transfer request for {asset.tag} successfully submitted.")
        
    return redirect('allocations')


@login_required
def process_transfer(request, req_id, action):
    transfer = get_object_or_404(TransferRequest, id=req_id)
    
    # Verify authority: Admin, Asset Manager, or Department Head of outgoing holder
    is_authorized = (
        request.user.role in ['ADMIN', 'ASSET_MANAGER'] or 
        (request.user.role == 'DEPT_HEAD' and request.user.department == transfer.requested_from.department)
    )
    if not is_authorized:
        messages.error(request, "Access Denied: You do not have permissions to action this transfer request.")
        return redirect('allocations')

    if request.method == 'POST':
        if action == 'approve':
            transfer.status = 'APPROVED'
            transfer.actioned_by = request.user
            transfer.actioned_date = timezone.now()
            transfer.save()

            # 1. Close current active allocation
            active_alloc = AssetAllocation.objects.filter(asset=transfer.asset, is_active=True).first()
            if active_alloc:
                active_alloc.return_date = timezone.now()
                active_alloc.return_notes = f"Closed due to approved transfer to {transfer.requested_to.username}."
                active_alloc.return_condition = transfer.asset.condition
                active_alloc.is_active = False
                active_alloc.save()

            # 2. Create new allocation
            AssetAllocation.objects.create(
                asset=transfer.asset,
                allocated_to=transfer.requested_to,
                allocated_by=request.user,
                is_active=True
            )

            # 3. Update asset details
            asset = transfer.asset
            asset.current_holder = transfer.requested_to
            asset.current_department = transfer.requested_to.department
            asset.save()

            log_activity(request.user, "Approved Asset Transfer", f"Transferred {asset.tag} ownership to {transfer.requested_to.username}")
            notify_user(transfer.requested_from, f"Transfer complete: {asset.tag} has been transferred to {transfer.requested_to.username}.", "TRANSFER")
            notify_user(transfer.requested_to, f"Transfer complete: {asset.name} ({asset.tag}) is now allocated to you.", "TRANSFER")
            
            messages.success(request, f"Transfer request for {asset.tag} approved and completed.")
        
        elif action == 'reject':
            transfer.status = 'REJECTED'
            transfer.actioned_by = request.user
            transfer.actioned_date = timezone.now()
            transfer.save()

            log_activity(request.user, "Rejected Asset Transfer", f"Rejected transfer of {transfer.asset.tag} to {transfer.requested_to.username}")
            notify_user(transfer.requested_by, f"Transfer request for {transfer.asset.tag} was rejected by {request.user.username}.", "TRANSFER")
            messages.warning(request, f"Transfer request for {transfer.asset.tag} rejected.")
            
    return redirect('allocations')


# --- RESOURCE BOOKING VIEWS ---

@login_required
def bookings(request):
    bookable_resources = Asset.objects.filter(is_bookable=True)
    asset_id = request.GET.get('asset_id')
    selected_asset = None
    active_bookings = []
    
    if asset_id:
        selected_asset = get_object_or_404(Asset, id=asset_id)
        active_bookings = ResourceBooking.objects.filter(
            asset=selected_asset
        ).select_related('booked_by').order_by('start_time')

    user_bookings = ResourceBooking.objects.filter(booked_by=request.user).select_related('asset').order_by('-start_time')

    context = {
        'bookable_resources': bookable_resources,
        'selected_asset': selected_asset,
        'active_bookings': active_bookings,
        'user_bookings': user_bookings
    }
    return render(request, 'assetflow/bookings.html', context)


@login_required
def create_booking(request):
    if request.method == 'POST':
        asset_id = request.POST.get('asset_id')
        start_time_str = request.POST.get('start_time')
        end_time_str = request.POST.get('end_time')
        notes = request.POST.get('notes')

        asset = get_object_or_404(Asset, id=asset_id)
        start_time = timezone.make_aware(timezone.datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M"))
        end_time = timezone.make_aware(timezone.datetime.strptime(end_time_str, "%Y-%m-%dT%H:%M"))

        booking = ResourceBooking(
            asset=asset,
            booked_by=request.user,
            booked_department=request.user.department,
            start_time=start_time,
            end_time=end_time,
            notes=notes,
            status='UPCOMING'
        )

        try:
            booking.clean() # Run overlap validation
            booking.save()
            log_activity(request.user, "Created Resource Booking", f"Booked {asset.name} from {start_time} to {end_time}")
            messages.success(request, f"Booking reservation for '{asset.name}' confirmed successfully!")
        except ValidationError as e:
            messages.error(request, f"Booking Conflict: {e.message}")
            
    return redirect(f'/bookings/?asset_id={asset_id}')


@login_required
def cancel_booking(request, booking_id):
    booking = get_object_or_404(ResourceBooking, id=booking_id)
    if booking.booked_by != request.user and request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied: You cannot cancel someone else's booking.")
        return redirect('bookings')

    if request.method == 'POST':
        booking.status = 'CANCELLED'
        booking.save()
        log_activity(request.user, "Cancelled Resource Booking", f"Cancelled booking for {booking.asset.name}")
        messages.success(request, f"Booking reservation for '{booking.asset.name}' has been cancelled.")
        
    return redirect('bookings')


# --- MAINTENANCE VIEWS ---

@login_required
def maintenance(request):
    requests_list = MaintenanceRequest.objects.all().select_related('asset', 'raised_by', 'technician').order_by('-created_at')
    
    # Helper context values
    user_assets = Asset.objects.filter(current_holder=request.user)
    employees = User.objects.filter(status='ACTIVE')

    context = {
        'requests': requests_list,
        'user_assets': user_assets,
        'employees': employees
    }
    return render(request, 'assetflow/maintenance.html', context)


@login_required
def raise_maintenance(request):
    if request.method == 'POST':
        asset_id = request.POST.get('asset_id')
        priority = request.POST.get('priority')
        description = request.POST.get('description')

        asset = get_object_or_404(Asset, id=asset_id)
        
        maint = MaintenanceRequest.objects.create(
            asset=asset,
            raised_by=request.user,
            priority=priority,
            description=description,
            status='PENDING'
        )

        log_activity(request.user, "Raised Maintenance Request", f"Reported fault for {asset.tag}. Priority: {priority}")
        
        # Notify Managers
        managers = User.objects.filter(role__in=['ADMIN', 'ASSET_MANAGER'])
        for mgr in managers:
            notify_user(mgr, f"New Maintenance Ticket: {request.user.username} reported issue on {asset.tag}.", "MAINTENANCE")

        messages.success(request, "Repair ticket raised successfully. Status pending approval.")
        
    return redirect('maintenance')


@login_required
def approve_maintenance(request):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied.")
        return redirect('maintenance')

    if request.method == 'POST':
        req_id = request.POST.get('request_id')
        tech_id = request.POST.get('technician_id')

        maint = get_object_or_404(MaintenanceRequest, id=req_id)
        tech = get_object_or_404(User, id=tech_id)

        maint.status = 'APPROVED'
        maint.technician = tech
        maint.actioned_date = timezone.now()
        maint.save()

        # Update Asset Status to Under Maintenance
        asset = maint.asset
        asset.status = 'UNDER_MAINTENANCE'
        asset.save()

        log_activity(request.user, "Approved Maintenance Ticket", f"Approved repair of {asset.tag} and assigned to tech {tech.username}")
        notify_user(maint.raised_by, f"Your repair ticket for {asset.tag} was approved. Staff assigned: {tech.username}.", "MAINTENANCE")
        notify_user(tech, f"New task assigned: You are tasked to repair asset {asset.name} ({asset.tag}).", "MAINTENANCE")

        messages.success(request, f"Repair ticket for {asset.tag} approved and assigned.")
        
    return redirect('maintenance')


@login_required
def assign_technician(request):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied.")
        return redirect('maintenance')

    if request.method == 'POST':
        req_id = request.POST.get('request_id')
        tech_id = request.POST.get('technician_id')

        maint = get_object_or_404(MaintenanceRequest, id=req_id)
        tech = get_object_or_404(User, id=tech_id)

        maint.technician = tech
        if maint.status == 'APPROVED':
            maint.status = 'TECH_ASSIGNED'
        maint.save()

        log_activity(request.user, "Re-assigned Tech", f"Assigned technician {tech.username} to repair {maint.asset.tag}")
        notify_user(tech, f"You have been assigned to repair asset {maint.asset.tag}.", "MAINTENANCE")
        messages.success(request, "Technician assigned successfully.")
        
    return redirect('maintenance')


@login_required
def process_maintenance(request, req_id, action):
    maint = get_object_or_404(MaintenanceRequest, id=req_id)
    if maint.technician != request.user and request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied.")
        return redirect('maintenance')

    if request.method == 'POST':
        if action == 'start_progress':
            maint.status = 'IN_PROGRESS'
            maint.save()
            log_activity(request.user, "Started Repair Work", f"Tech {request.user.username} started repairs on {maint.asset.tag}")
            messages.success(request, "Work status updated to In Progress.")
        elif action == 'reject':
            maint.status = 'REJECTED'
            maint.actioned_date = timezone.now()
            maint.save()
            log_activity(request.user, "Rejected Maintenance Ticket", f"Rejected repair for {maint.asset.tag}")
            notify_user(maint.raised_by, f"Your repair ticket for {maint.asset.tag} was rejected.", "MAINTENANCE")
            messages.warning(request, "Ticket marked as Rejected.")
            
    return redirect('maintenance')


@login_required
def resolve_maintenance(request):
    if request.method == 'POST':
        req_id = request.POST.get('request_id')
        notes = request.POST.get('resolution_notes')
        condition = request.POST.get('asset_condition')

        maint = get_object_or_404(MaintenanceRequest, id=req_id)
        if maint.technician != request.user and request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
            messages.error(request, "Access Denied.")
            return redirect('maintenance')

        maint.status = 'RESOLVED'
        maint.resolution_notes = notes
        maint.save()

        # Update Asset Status to Available
        asset = maint.asset
        asset.status = 'AVAILABLE'
        asset.condition = condition
        asset.save()

        log_activity(request.user, "Resolved Maintenance Ticket", f"Completed repair of {asset.tag}. Notes: {notes}")
        notify_user(maint.raised_by, f"Repair complete: Asset {asset.tag} is repaired and marked available.", "MAINTENANCE")

        messages.success(request, f"Repair ticket resolved. Asset {asset.tag} is now marked Available.")
        
    return redirect('maintenance')


# --- AUDITS VIEWS ---

@login_required
def audits(request):
    cycles = AuditCycle.objects.all().select_related('department_scope', 'created_by').order_by('-start_date')
    selected_id = request.GET.get('cycle_id')
    selected_cycle = None
    audit_assets = []
    discrepancies = []

    if selected_id:
        selected_cycle = get_object_or_404(AuditCycle, id=selected_id)
        audit_assets = AuditAsset.objects.filter(audit_cycle=selected_cycle).select_related('asset', 'auditor')
        discrepancies = audit_assets.filter(status__in=['MISSING', 'DAMAGED'])

    # Setup context options for cycle creation
    departments = Department.objects.filter(status='ACTIVE')
    employees = User.objects.filter(status='ACTIVE')

    context = {
        'cycles': cycles,
        'selected_cycle': selected_cycle,
        'audit_assets': audit_assets,
        'discrepancies': discrepancies,
        'departments': departments,
        'employees': employees
    }
    return render(request, 'assetflow/audits.html', context)


@login_required
def create_audit(request):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied.")
        return redirect('audits')

    if request.method == 'POST':
        name = request.POST.get('name')
        dept_id = request.POST.get('department_id')
        loc_scope = request.POST.get('location_scope') or None
        start_date = request.POST.get('start_date')
        end_date = request.POST.get('end_date')
        auditor_id = request.POST.get('auditor_id')

        dept = None
        if dept_id:
            dept = get_object_or_404(Department, id=dept_id)

        auditor = get_object_or_404(User, id=auditor_id)

        # 1. Create Cycle
        cycle = AuditCycle.objects.create(
            name=name,
            department_scope=dept,
            location_scope=loc_scope,
            start_date=start_date,
            end_date=end_date,
            status='IN_PROGRESS',
            created_by=request.user
        )

        # 2. Gather matching assets in scope
        scoped_assets = Asset.objects.all()
        if dept:
            scoped_assets = scoped_assets.filter(current_department=dept)
        if loc_scope:
            scoped_assets = scoped_assets.filter(location__icontains=loc_scope)

        # Generate AuditAsset rows
        for asset in scoped_assets:
            AuditAsset.objects.create(
                audit_cycle=cycle,
                asset=asset,
                auditor=auditor,
                status='PENDING'
            )

        log_activity(request.user, "Created Audit Cycle", f"Initiated cycle '{name}'. Scoped assets: {scoped_assets.count()}")
        notify_user(auditor, f"You are assigned as auditor for cycle: {cycle.name}.", "AUDIT")

        messages.success(request, f"Audit cycle '{cycle.name}' initiated with {scoped_assets.count()} assets in scope.")
        
    return redirect(f'/audits/?cycle_id={cycle.id}')


@login_required
def verify_audit_asset(request):
    if request.method == 'POST':
        audit_asset_id = request.POST.get('audit_asset_id')
        status = request.POST.get('status')
        notes = request.POST.get('notes')

        item = get_object_or_404(AuditAsset, id=audit_asset_id)
        
        # Verify permissions: must be assigned auditor or Admin/Manager
        is_auditor = (request.user == item.auditor or request.user.role in ['ADMIN', 'ASSET_MANAGER'])
        if not is_auditor:
            messages.error(request, "Access Denied: You are not the assigned auditor.")
            return redirect('audits')

        item.status = status
        item.notes = notes
        item.verified_at = timezone.now()
        item.save()

        log_activity(request.user, "Verified Asset in Audit", f"Marked {item.asset.tag} as {status} in cycle '{item.audit_cycle.name}'")
        
        # If discrepancy, notify managers
        if status in ['MISSING', 'DAMAGED']:
            managers = User.objects.filter(role__in=['ADMIN', 'ASSET_MANAGER'])
            for mgr in managers:
                notify_user(mgr, f"Audit Discrepancy Flagged: Asset {item.asset.tag} reported as {status} in cycle {item.audit_cycle.name}.", "AUDIT")

        messages.success(request, f"Asset {item.asset.tag} verification state saved.")
        
    return redirect(f'/audits/?cycle_id={item.audit_cycle.id}')


@login_required
def close_audit(request, cycle_id):
    if request.user.role not in ['ADMIN', 'ASSET_MANAGER']:
        messages.error(request, "Access Denied.")
        return redirect('audits')

    if request.method == 'POST':
        cycle = get_object_or_404(AuditCycle, id=cycle_id)
        
        # 1. Close status
        cycle.status = 'COMPLETED'
        cycle.save()

        # 2. Lock cycle and apply status transitions (e.g. set confirmed-missing to LOST)
        missing_items = AuditAsset.objects.filter(audit_cycle=cycle, status='MISSING')
        for item in missing_items:
            asset = item.asset
            asset.status = 'LOST'
            asset.save()
            log_activity(None, "Asset Status Lost in Audit", f"Asset {asset.tag} set to LOST based on audit confirmation.")

        log_activity(request.user, "Closed Audit Cycle", f"Locked verification cycle '{cycle.name}'. Confirmed missing items: {missing_items.count()}")
        messages.success(request, f"Audit cycle '{cycle.name}' closed. Status transitions applied.")
        
    return redirect(f'/audits/?cycle_id={cycle.id}')


# --- LOGS & NOTIFICATIONS VIEWS ---

@login_required
def notifications_logs(request):
    notifs = Notification.objects.filter(user=request.user).order_by('-created_at')
    
    # Admins see full log, others see their own actions
    if request.user.role == 'ADMIN':
        logs = ActivityLog.objects.all().select_related('user').order_by('-created_at')
    else:
        logs = ActivityLog.objects.filter(user=request.user).order_by('-created_at')

    context = {
        'notifications': notifs,
        'logs': logs
    }
    return render(request, 'assetflow/notifications_logs.html', context)


@login_required
def mark_read(request, notif_id):
    if request.method == 'POST':
        notif = get_object_or_404(Notification, id=notif_id, user=request.user)
        notif.is_read = True
        notif.save()
    return redirect('notifications_logs')


@login_required
def mark_all_read(request):
    if request.method == 'POST' or request.method == 'GET':
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        messages.success(request, "All notifications dismissed.")
    return redirect('notifications_logs')
