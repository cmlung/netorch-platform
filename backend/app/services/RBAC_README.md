# RBAC (Role-Based Access Control) System

The RBAC system in NetOrch Platform provides full permission management,
including Permission, Role, and User administration.

## Core Concepts

### Permission

A Permission defines the right to perform an action on a resource. It is
composed of a `resource` and an `action`:

- **resource**: the resource type (e.g. `device`, `task`, `user`)
- **action**: the operation type (e.g. `create`, `read`, `update`,
  `delete`)

Examples:

- `device:read` — read device information
- `task:execute` — execute a task
- `user:delete` — delete a user

### Role

A Role is a named bundle of Permissions that simplifies permission
management:

- A Role can hold many Permissions.
- A User can hold many Roles.
- Users receive Permissions indirectly through their Roles.

Common Role examples:

- **admin** — full system access
- **operator** — device and task management
- **viewer** — read-only access

### User

A User obtains Permissions via Roles:

- A User can hold multiple Roles.
- A Superuser implicitly has every Permission (no explicit grant
  required).
- A User's effective permissions are the union of all Permissions from
  every assigned Role.

## Usage

### 1. Permission Management

```python
from app.services.permission_service import PermissionService

# Construct the service
perm_service = PermissionService(db_session)

# Create a single permission
permission = await perm_service.create_permission(
    resource="device",
    action="read",
    description="Read device information"
)

# Batch create permissions
permissions = await perm_service.batch_create_permissions([
    ("device", "create", "Create devices"),
    ("device", "read", "Read devices"),
    ("device", "update", "Update devices"),
    ("device", "delete", "Delete devices"),
])

# Look up a permission
perm = await perm_service.get_permission_by_resource_action("device", "read")

# List permissions (supports filtering)
all_perms = await perm_service.list_permissions()
device_perms = await perm_service.list_permissions(resource="device")
read_perms = await perm_service.list_permissions(action="read")

# Update
updated = await perm_service.update_permission(
    permission_id=perm.id,
    description="Updated description"
)

# Delete
success = await perm_service.delete_permission(permission_id)
```

### 2. Role Management

```python
from app.services.role_service import RoleService

# Construct the service
role_service = RoleService(db_session)

# Create a role
role = await role_service.create_role(
    name="operator",
    description="Device and task operator"
)

# Attach a permission to a role
await role_service.add_permission_to_role(role.id, permission.id)

# Replace a role's entire permission set
await role_service.set_role_permissions(
    role.id,
    [perm1.id, perm2.id, perm3.id]
)

# Fetch a role's permissions
permissions = await role_service.get_role_permissions(role.id)

# Remove a permission from a role
await role_service.remove_permission_from_role(role.id, permission.id)

# Look up
role = await role_service.get_role(role_id)
role = await role_service.get_role_by_name("operator")

# List all
roles = await role_service.list_roles()

# Update
updated = await role_service.update_role(
    role_id=role.id,
    name="senior_operator",
    description="Updated description"
)

# Delete
success = await role_service.delete_role(role_id)
```

### 3. User–Role Management

```python
# Assign a role to a user
await role_service.add_role_to_user(user.id, role.id)

# Replace a user's entire role set
await role_service.set_user_roles(
    user.id,
    [role1.id, role2.id]
)

# Fetch a user's roles
roles = await role_service.get_user_roles(user.id)

# Remove a role from a user
await role_service.remove_role_from_user(user.id, role.id)

# Find all users with a specific role
users = await role_service.get_users_with_role(role.id)
```

### 4. Permission Checks

```python
from app.core.rbac import check_permission, check_role

# Check whether a user has a specific permission
has_perm = check_permission(user, "device", "read")

# Check whether a user has a specific role
has_role = check_role(user, "admin")

# Enumerate a user's permissions
from app.core.rbac import get_user_permissions
permissions = get_user_permissions(user)  # set of (resource, action) tuples

# Enumerate a user's role names
from app.core.rbac import get_user_roles
roles = get_user_roles(user)  # set of role name strings
```

### 5. Protecting API Endpoints

Use decorators to guard API endpoints:

```python
from fastapi import APIRouter, Depends
from app.core.rbac import require_permission, require_role
from app.core.deps import get_current_user

router = APIRouter()

# Require a specific permission
@router.get("/devices")
@require_permission("device", "read")
async def get_devices(current_user: User = Depends(get_current_user)):
    # Only users with "device:read" may enter
    pass

# Require a specific role
@router.delete("/users/{user_id}")
@require_role("admin")
async def delete_user(
    user_id: UUID,
    current_user: User = Depends(get_current_user)
):
    # Admins only
    pass

# Require any one of several permissions
from app.core.rbac import require_any_permission

@router.get("/devices")
@require_any_permission([("device", "read"), ("device", "admin")])
async def get_devices(current_user: User = Depends(get_current_user)):
    # "device:read" OR "device:admin" is sufficient
    pass

# Require every permission in a list
from app.core.rbac import require_all_permissions

@router.post("/devices/{device_id}/execute")
@require_all_permissions([("device", "read"), ("task", "execute")])
async def execute_task(current_user: User = Depends(get_current_user)):
    # Must hold BOTH "device:read" AND "task:execute"
    pass

# Require any one of several roles
from app.core.rbac import require_any_role

@router.get("/admin/dashboard")
@require_any_role(["admin", "superadmin"])
async def admin_dashboard(current_user: User = Depends(get_current_user)):
    # "admin" OR "superadmin" is sufficient
    pass
```

## Permission-Check Semantics

### Superuser

- Superusers (`is_superuser=True`) implicitly have every permission.
- No explicit Role or Permission assignment is needed.
- `check_permission()` and `check_role()` always return `True` for a
  superuser.

### Regular User

- Gains permissions exclusively through Roles.
- Effective permissions are the union across all assigned Roles.
- A check passes if any Role contains the required Permission.

### Access Denial

When a User lacks the required permission:

- `check_permission()` returns `False`.
- Decorators raise `HTTPException` with `403 Forbidden`.

## Best Practices

### 1. Permission Naming Conventions

Use consistent naming:

- **resource** — lowercase with underscores (e.g. `device`,
  `device_group`, `api_key`).
- **action** — standard CRUD (`create`, `read`, `update`, `delete`) or
  domain-specific verbs (`execute`, `export`, `import`).

### 2. Role Design

- Design Roles around job responsibilities (e.g. `admin`, `operator`,
  `viewer`).
- Avoid over-fragmenting Roles.
- Use descriptive Role names and descriptions.

### 3. Principle of Least Privilege

- Grant only the minimum permissions needed for the task.
- Periodically audit and update Role Permissions.
- Do not use Superuser for day-to-day work.

### 4. Where to Check

- Protect API endpoints with decorators.
- Layer additional business-rule checks in the service layer.
- Do not perform permission checks in the model layer.

### 5. Testing

- Write permission tests for every protected endpoint.
- Cover both positive cases (has permission) and negative cases
  (missing permission).
- Test Superuser's special behavior.

## Examples

See: `backend/examples/rbac_example.py`

Run it:

```bash
cd backend
uv run python examples/rbac_example.py
```

## Tests

Run the RBAC test suites:

```bash
cd backend
uv run pytest tests/test_rbac_services.py -v
uv run pytest tests/test_rbac_functions.py -v
```

## Related Files

- **Services**:
  - `app/services/role_service.py`
  - `app/services/permission_service.py`
- **Models**:
  - `app/models/role.py`
  - `app/models/permission.py`
  - `app/models/user.py`
- **RBAC helpers**:
  - `app/core/rbac.py`
- **Tests**:
  - `tests/test_rbac_services.py`
  - `tests/test_rbac_functions.py`
- **Examples**:
  - `examples/rbac_example.py`
