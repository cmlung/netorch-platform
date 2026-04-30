# User Management Components

This directory contains all components for the User Management UI.

## Components

### UserList.tsx

User list component. Features:

- Table of all users
- Search (by username or email)
- Pagination
- Per-user action menu:
  - Edit user
  - Assign roles
  - Activate / deactivate
  - Delete
- Shows user status (active / inactive)
- Shows assigned roles
- Shows last login and created-at timestamps

### UserForm.tsx

Create / edit user form. Features:

- Create a new user (with password)
- Edit an existing user (password not editable here)
- Validation:
  - Username required
  - Email required and well-formed
  - Password ≥ 8 characters (on create)
  - Confirm password must match (on create)
- Toggle active / inactive state
- Toggle admin privilege

### UserDetailDialog.tsx

Dialog showing detail for a single user:

- Basic info (username, email, status)
- Admin flag indicator
- Assigned roles
- Timestamps (created at, last login)

### AssignRolesDialog.tsx

Dialog for assigning roles. Features:

- Shows every available role
- Displays each role's description
- Multi-select via checkboxes
- Shows the user's currently assigned roles
- Persists role changes

## API Integration

All components use React Query for request and cache management.

### Users API (`lib/api/users.ts`)

- `usersApi.list()` — list users (filtering + pagination)
- `usersApi.get()` — fetch a single user
- `usersApi.create()` — create a user
- `usersApi.update()` — update a user
- `usersApi.delete()` — delete a user
- `usersApi.activate()` — activate a user
- `usersApi.deactivate()` — deactivate a user
- `usersApi.getRoles()` — fetch a user's roles
- `usersApi.assignRoles()` — assign roles to a user

### Roles API (`lib/api/roles.ts`)

- `rolesApi.list()` — list roles
- `rolesApi.get()` — fetch a role's detail

## Usage

Inside `app/(dashboard)/users/page.tsx`:

```tsx
import { UserList } from "@/components/users/UserList";
import { UserForm } from "@/components/users/UserForm";
import { UserDetailDialog } from "@/components/users/UserDetailDialog";
import { AssignRolesDialog } from "@/components/users/AssignRolesDialog";

export default function UsersPage() {
  const [selectedUser, setSelectedUser] = useState<User | null>(null);
  // ... dialog states

  return (
    <div>
      <UserList
        onCreateUser={handleCreateUser}
        onEditUser={handleEditUser}
        onViewUser={handleViewUser}
        onAssignRoles={handleAssignRoles}
      />

      <UserForm open={createDialogOpen} onClose={...} />
      <UserForm user={selectedUser} open={editDialogOpen} onClose={...} />
      <UserDetailDialog user={selectedUser} open={detailDialogOpen} onClose={...} />
      <AssignRolesDialog user={selectedUser} open={assignRolesDialogOpen} onClose={...} />
    </div>
  );
}
```

## Dependencies

- `@tanstack/react-query` — API state management
- `date-fns` — date formatting
- `lucide-react` — icons
- `sonner` — toast notifications
- `shadcn/ui` — UI primitives (Table, Dialog, Button, Input, Badge,
  Switch, Checkbox, etc.)

## Requirements Coverage

- **Requirement 2: User Authorization and RBAC**
  - Supports role management and assignment
  - Displays a user's assigned roles
- **Requirement 16: User Interface Navigation and Layout**
  - Clean user-management interface
  - Admin-only access (enforced in page.tsx)

## Feature Summary

- User list with search + pagination
- Create user form with validation
- Edit user form
- User detail view
- Activate / deactivate user
- Delete user
- Assign roles to user
- Show status + roles in the list
- Show last login and creation time
- Admin-only access control
