# Role & Permission Management Components

This directory contains the components for the Role & Permission
Management UI.

## Components

### RoleList.tsx

- Table component listing all roles
- Supports search and pagination
- Provides create / edit / delete / manage-permissions actions
- Shows the permission count for each role

### RoleForm.tsx

- Form for creating and editing a role
- Uses react-hook-form and zod for validation
- Accepts a role name and description

### RoleDetailDialog.tsx

- Dialog showing a role's detail
- Displays basic info and the full permission set
- Permissions are grouped by `resource`

### AssignPermissionsDialog.tsx

- Dialog for managing a role's permissions
- Supports searching permissions
- Permissions grouped by `resource`
- Supports select-all / clear-all
- Multi-select with checkboxes

## API Integration

### Roles API (`/lib/api/roles.ts`)

- `list()` — list roles (pagination + search)
- `get()` — fetch a role's detail
- `create()` — create a role
- `update()` — update a role
- `delete()` — delete a role
- `getPermissions()` — fetch the permissions for a role
- `assignPermissions()` — assign permissions to a role
- `removePermission()` — remove a permission from a role

### Permissions API (`/lib/api/permissions.ts`)

- `list()` — list permissions (pagination + filtering)
- `get()` — fetch a permission's detail
- `create()` — create a permission
- `update()` — update a permission
- `delete()` — delete a permission

## Types

### Role Types (`/types/role.ts`)

- `RoleFilters` — list filter parameters
- `CreateRoleRequest` — create payload
- `UpdateRoleRequest` — update payload
- `AssignPermissionsRequest` — permission-assignment payload

### Permission Types (`/types/permission.ts`)

- `PermissionFilters` — list filter parameters
- `CreatePermissionRequest` — create payload
- `UpdatePermissionRequest` — update payload

### Auth Types (`/types/auth.ts`)

- `Role` — role schema
- `Permission` — permission schema
- `RoleWithPermissions` — role schema with expanded permissions

## UI Primitives Added

To support this feature, the following shadcn/ui primitives were
added:

- `form.tsx` — form primitives (built on react-hook-form)
- `textarea.tsx` — textarea
- `scroll-area.tsx` — scroll container
- `separator.tsx` — separator

## Usage

In `/app/(dashboard)/roles/page.tsx`:

```tsx
import { RoleList } from "@/components/roles/RoleList";
import { RoleForm } from "@/components/roles/RoleForm";
import { RoleDetailDialog } from "@/components/roles/RoleDetailDialog";
import { AssignPermissionsDialog } from "@/components/roles/AssignPermissionsDialog";

// Use these components inside the page component.
```

## Features

1. **Role management**
   - Create, edit, delete roles
   - View role detail
   - Search and paginate

2. **Permission management**
   - Assign permissions to roles
   - Permissions grouped by resource
   - Search + select-all / clear-all

3. **User experience**
   - Live search
   - Loading states
   - Error handling with toast notifications
   - Responsive layout

## Requirements Coverage

- Requirement 2: User Authorization and RBAC
- Requirement 16: User Interface Navigation and Layout
