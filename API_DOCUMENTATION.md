# GJ Spaces CRM - API Documentation

Comprehensive API documentation for the **GJ Spaces Centralized CRM Backend**, covering Authentication, Role-Based Access Control (RBAC), and Workforce Administration.

---

## 1. Overview & Setup

- **Base URL:** `http://localhost:8000`
- **Interactive Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Documentation:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **OpenAPI JSON Spec:** [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)

### Authentication Mechanism
Protected endpoints require a standard HTTP **Bearer Token** passed in the `Authorization` header:
```http
Authorization: Bearer <access_token>
```
The token is obtained via the `POST /auth/login` endpoint. It uses JSON Web Tokens (JWT) signed with HMAC-SHA256 (`HS256`) and has a default expiration of 120 minutes.

### Default Seeded Super Admin Credentials
On server startup, the database automatically initializes the default roles and seeds the initial Super Admin:
- **Email:** `ankita.patil@shakham.com`
- **Password:** `password1234`
- **Contact Number:** `+910000000000`

---

## 2. Roles & RBAC Matrix

| Role ID | Role Name | Description |
| :---: | :--- | :--- |
| **1** | `Super Admin` | Full root access across workforce, user creation, and soft-deletion. |
| **2** | `Manager` | Administrative access to view workforce users, roles, and profiles. Cannot create or delete users. |
| **3** | `Employee` | Standard workforce account. Can log in and view own profile (`/me`). |

### Permissions by Endpoint

| HTTP Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | Root service info |
| `GET` | `/health` | Public | Container health check |
| `POST` | `/auth/login` | Public | Step 1: Verify credentials & send 6-digit OTP to email |
| `POST` | `/auth/verify-otp` | Public | Step 2: Verify OTP & receive JWT access token |
| `POST` | `/auth/resend-otp` | Public | Resend fresh 6-digit OTP to email |
| `POST` | `/auth/forgot-password` | Public | Generate password reset token and email reset link |
| `GET` | `/auth/reset-password/validate` | Public | Validate a password reset token |
| `POST` | `/auth/reset-password` | Public | Reset password using a valid reset token |
| `GET` | `/me` (or `/auth/me`) | Super Admin, Manager, Employee | Retrieve own profile (clean profile details) |
| `GET` | `/users/roles` | Super Admin, Manager | List master roles (`id` and `role_name` only) |
| `POST` | `/users` | Super Admin | Create Manager or Employee (auto-emails credentials) |
| `GET` | `/users` | Super Admin, Manager | List all workforce users (with filters) |
| `GET` | `/users/{user_id}` | Super Admin, Manager | Retrieve user details by UUID |
| `DELETE` | `/users/{user_id}` | Super Admin | Soft delete user |
| `POST` | `/attendance/mark-present` | Super Admin, Manager, Employee | Mark present for today & capture `login_time` |
| `PUT` | `/attendance/tasks` | Super Admin, Manager, Employee | Upload / update today's `to_do_list` |
| `POST` | `/attendance/logout` | Super Admin, Manager, Employee | Clock out & capture `logout_time` |
| `GET` | `/attendance/today` | Super Admin, Manager, Employee | View today's attendance record & tasks |
| `GET` | `/attendance/my-history` | Super Admin, Manager, Employee | View own historical attendance logs |
| `GET` | `/attendance` | Super Admin, Manager | View all workforce attendance with user info |
| `POST` | `/lead-sources` | Super Admin | Create a new lead source |
| `GET` | `/lead-sources` | Super Admin | List all active lead sources |
| `PUT` | `/lead-sources/{id}` | Super Admin | Update lead source name/description |
| `DELETE` | `/lead-sources/{id}` | Super Admin | Soft delete lead source |
| `POST` | `/lead-categories` | Super Admin | Create a new lead category |
| `GET` | `/lead-categories` | Super Admin | List all active lead categories |
| `PUT` | `/lead-categories/{id}` | Super Admin | Update lead category name/description |
| `DELETE` | `/lead-categories/{id}` | Super Admin | Soft delete lead category |
| `POST` | `/lead-statuses` | Super Admin | Create a new lead status |
| `GET` | `/lead-statuses` | Super Admin | List all active lead statuses |
| `PUT` | `/lead-statuses/{id}` | Super Admin | Update lead status name/description |
| `DELETE` | `/lead-statuses/{id}` | Super Admin | Soft delete lead status |
| `GET` | `/forms/types` | Super Admin, Manager, Employee | List active form types |
| `POST` | `/forms/types` | Super Admin | Create a new form type |
| `PUT` | `/forms/types/{type_id}` | Super Admin | Update a form type |
| `DELETE` | `/forms/types/{type_id}` | Super Admin | Soft delete a custom form type |
| `POST` | `/forms` | Super Admin | Create a new configurable form (requires `form_type`) |
| `GET` | `/forms` | Super Admin, Manager, Employee | List all active forms (with field count) |
| `GET` | `/forms/{form_id}` | Super Admin, Manager, Employee | Get form structure with ordered fields |
| `PUT` | `/forms/{form_id}` | Super Admin | Update form title, description, or status |
| `DELETE` | `/forms/{form_id}` | Super Admin | Soft delete a form and its fields |
| `GET` | `/forms/{form_id}/fields` | Super Admin, Manager, Employee | List ordered fields for a form by `form_id` |
| `GET` | `/forms/fields/{field_id}` | Super Admin, Manager, Employee | Get a single form field by `field_id` |
| `POST` | `/forms/{form_id}/fields` | Super Admin | Add a field to a form |
| `PUT` | `/forms/fields/{field_id}` | Super Admin | Update field properties (name, type, options, etc.) |
| `DELETE` | `/forms/fields/{field_id}` | Super Admin | Soft delete a field |
| `PUT` | `/forms/{form_id}/reorder-fields` | Super Admin | Bulk reorder fields in a form |
| `GET` | `/crm/submissions/check-duplicate` | Super Admin, Manager, Employee | Check if a phone number already exists in CRM |
| `POST` | `/crm/submissions` | Super Admin, Manager, Employee | Submit form data into CRM (or override/add_new on duplicate phone) |
| `GET` | `/crm/submissions` | Super Admin, Manager, Employee | List CRM submissions (Employees see own created or assigned only) |
| `GET` | `/crm/submissions/{submission_id}` | Super Admin, Manager, Employee | Get full submission details (Employees: own/assigned only) |
| `PUT` | `/crm/submissions/{submission_id}` | Super Admin, Manager, Employee | Edit submitted form values (Employees: own/assigned only) |
| `DELETE` | `/crm/submissions/{submission_id}` | Super Admin | Soft delete a CRM submission |
| `POST` | `/raw-leads/import` | Super Admin, Manager | Import raw leads CSV into a `pending_review` batch |
| `GET` | `/raw-leads/batches` | Super Admin, Manager | List CSV import batches |
| `GET` | `/raw-leads/batches/{batch_id}/review` | Super Admin, Manager | Review proposed assignments & leads in a batch |
| `PATCH` | `/raw-leads/batches/{batch_id}/assignments` | Super Admin, Manager | Modify batch assignments during review |
| `POST` | `/raw-leads/batches/{batch_id}/confirm` | Super Admin, Manager | Confirm batch assignments & release to Employees |
| `PATCH` | `/raw-leads/assign` | Super Admin, Manager | Bulk assign or reassign raw leads |
| `GET` | `/raw-leads` | Super Admin, Manager, Employee | List raw leads (Employees: confirmed assigned leads only) |
| `GET` | `/raw-leads/{lead_id}` | Super Admin, Manager, Employee | Get raw lead details (Employees: confirmed assigned only) |
| `PATCH` | `/raw-leads/{lead_id}/status` | Super Admin, Manager, Employee | Update calling status and remarks |
| `DELETE` | `/raw-leads/{lead_id}` | Super Admin | Soft delete a raw lead |
| `POST` | `/enquiries/consultation` | Public | Submit a Real Estate Consultation enquiry |
| `POST` | `/enquiries/loan` | Public | Submit a Loan enquiry |
| `GET` | `/enquiries/consultation` | Super Admin | List Real Estate Consultation enquiries (paginated & filtered) |
| `GET` | `/enquiries/consultation/{enquiry_id}` | Super Admin | Get a single Consultation enquiry by UUID |
| `PATCH` | `/enquiries/consultation/{enquiry_id}/status` | Super Admin | Update Consultation enquiry status |
| `GET` | `/enquiries/loan` | Super Admin | List Loan enquiries (paginated & filtered) |
| `GET` | `/enquiries/loan/{enquiry_id}` | Super Admin | Get a single Loan enquiry by UUID |
| `PATCH` | `/enquiries/loan/{enquiry_id}/status` | Super Admin | Update Loan enquiry status |
| `GET` | `/leads` | Super Admin, Manager, Employee | List leads from `leads` table (Employees: own submitted or assigned only) |
| `GET` | `/leads/{lead_id}` | Super Admin, Manager, Employee | Get single lead record from `leads` |
| `GET` | `/projects` | Super Admin, Manager, Employee | List all residential projects from `projects` |
| `GET` | `/projects/{project_id}` | Super Admin, Manager, Employee | Get single residential project from `projects` (all employees allowed) |
| `GET` | `/plottings` | Super Admin, Manager, Employee | List plotting projects from `plottings` |
| `GET` | `/plottings/{plotting_id}` | Super Admin, Manager, Employee | Get single plotting project from `plottings` |
| `GET` | `/commercial-projects` | Super Admin, Manager, Employee | List commercial projects from `commercial_projects` |
| `GET` | `/commercial-projects/{project_id}` | Super Admin, Manager, Employee | Get single commercial project from `commercial_projects` |
| `GET` | `/loans` | Super Admin, Manager, Employee | List loan records from `loans` |
| `GET` | `/loans/{loan_id}` | Super Admin, Manager, Employee | Get single loan record from `loans` |
| `GET` | `/crm/records/{form_type}` | Super Admin, Manager, Employee | List records from a dynamically generated `custom_<form_type>` table |
| `GET` | `/crm/records/{form_type}/{record_id}` | Super Admin, Manager, Employee | Get a single record from a dynamically generated `custom_<form_type>` table |

---

## 3. Endpoints Specification

### 3.1 System & Health

---

#### `GET /`
Returns service status and documentation URLs.

- **Access:** Public
- **Headers:** None
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "service": "GJ Spaces CRM API",
  "status": "online",
  "documentation": "/docs",
  "version": "1.0.0"
}
```

---

#### `GET /health`
Uptime health check endpoint.

- **Access:** Public
- **Headers:** None
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "status": "healthy"
}
```

---

### 3.2 Authentication & Session (`/auth`, `/me`)

---

#### `POST /auth/login`
**Step 1 of Login:** Validates user credentials (email/contact number and password). Upon success, generates a 6-digit verification OTP and delivers it to the user's registered email address (valid for 10 minutes).

- **Access:** Public
- **Headers:** `Content-Type: application/json`
- **Request Body Schema:**
  - `email` (string, required): Registered user email or contact number.
  - `password` (string, required): Plaintext password.

**Sample Request Body:**
```json
{
  "email": "ankita.patil@shakham.com",
  "password": "password1234"
}
```
*(Also valid: `"email": "+910000000000"`)*

**Response `200 OK`:**
```json
{
  "message": "Verification OTP has been sent to your registered email (ankita.patil@shakham.com).",
  "email": "ankita.patil@shakham.com",
  "otp_sent": true
}
```

**Common Error Responses:**
- `401 Unauthorized` (unregistered email):
  ```json
  {
    "detail": "Email address is not registered. Please register first."
  }
  ```
- `401 Unauthorized` (wrong password):
  ```json
  {
    "detail": "Incorrect email or password."
  }
  ```
- `403 Forbidden`:
  ```json
  {
    "detail": "Account is inactive. Please contact Super Admin."
  }
  ```

**cURL Example:**
```bash
curl -X POST "http://localhost:8000/auth/login" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "ankita.patil@shakham.com",
    "password": "password1234"
  }'
```

---

#### `POST /auth/verify-otp`
**Step 2 of Login:** Verifies the 6-digit OTP sent to the user's registered email. Upon successful verification, marks the OTP as used and issues the signed JWT access token.

- **Access:** Public
- **Headers:** `Content-Type: application/json`
- **Request Body Schema:**
  - `email` (string, required): Registered user email or contact number.
  - `otp` (string, 6 characters, required): The 6-digit verification code received via email.

**Sample Request Body:**
```json
{
  "email": "ankita.patil@shakham.com",
  "otp": "481920"
}
```

**Response `200 OK`:**
```json
{
  "message": "Authentication successful.",
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "role_name": "Super Admin",
  "email": "ankita.patil@shakham.com"
}
```

**Common Error Responses:**
- `400 Bad Request`:
  ```json
  {
    "detail": "Invalid or expired OTP. Please check the code or request a new one."
  }
  ```
- `404 Not Found`:
  ```json
  {
    "detail": "User with identifier 'ankita.patil@shakham.com' was not found."
  }
  ```

**cURL Example:**
```bash
curl -X POST "http://localhost:8000/auth/verify-otp" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "ankita.patil@shakham.com",
    "otp": "481920"
  }'
```

---

#### `POST /auth/resend-otp`
Invalidates any pending OTP and issues a fresh 6-digit verification OTP delivered to the registered email.

- **Access:** Public
- **Headers:** `Content-Type: application/json`
- **Request Body Schema:**
  - `email` (string, required): Registered user email or contact number.

**Sample Request Body:**
```json
{
  "email": "ankita.patil@shakham.com"
}
```

**Response `200 OK`:**
```json
{
  "message": "A fresh verification OTP has been sent to your registered email (ankita.patil@shakham.com).",
  "email": "ankita.patil@shakham.com",
  "otp_sent": true
}
```

**cURL Example:**
```bash
curl -X POST "http://localhost:8000/auth/resend-otp" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "ankita.patil@shakham.com"
  }'
```

---

#### `POST /auth/forgot-password`
Generates a single-use password reset token (valid for 15 minutes) and emails a reset link to the user's registered email address.

- **Access:** Public
- **Request Body:**
```json
{
  "email": "employee@gjspaces.com"
}
```
- **Response `200 OK`:**
```json
{
  "message": "Password reset link has been sent to your registered email (employee@gjspaces.com).",
  "email": "employee@gjspaces.com",
  "reset_link_sent": true
}
```

---

#### `GET /auth/reset-password/validate?token=<reset_token>`
Verifies whether a password reset token is valid, unused, and unexpired.
- **Access:** Public
- **Response `200 OK`:**
```json
{
  "valid": true,
  "email": "employee@gjspaces.com",
  "message": "Password reset token is valid."
}
```

---

#### `POST /auth/reset-password`
Resets the user's password using a valid single-use reset token.
- **Access:** Public
- **Request Body:**
```json
{
  "token": "<reset_token_from_email>",
  "new_password": "NewSecurePassword123!",
  "confirm_password": "NewSecurePassword123!"
}
```
- **Response `200 OK`:**
```json
{
  "message": "Password has been reset successfully. You can now log in with your new password.",
  "email": "employee@gjspaces.com"
}
```

---

#### `GET /me` (or `GET /auth/me`)
Retrieves the logged-in user's profile information. Both URLs (`/me` and `/auth/me`) are supported.

- **Access:** Any authenticated active user (`Super Admin`, `Manager`, `Employee`)
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "role_name": "Super Admin",
  "first_name": "Super",
  "last_name": "Admin",
  "email": "ankita.patil@shakham.com",
  "contact_number": "+910000000000"
}
```

**Common Error Responses:**
- `401 Unauthorized`:
  ```json
  {
    "detail": "Could not validate credentials."
  }
  ```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/me" \
  -H "Authorization: Bearer <access_token>"
```

---

### 3.3 Workforce & User Administration (`/users`)

---

#### `GET /users/roles`
Retrieves available master roles for workforce assignment. Returns only `id` and `role_name`.

- **Access:** `Super Admin`, `Manager`
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Request Body:** None

**Response `200 OK`:**
```json
[
  {
    "id": 1,
    "role_name": "Super Admin"
  },
  {
    "id": 2,
    "role_name": "Manager"
  },
  {
    "id": 3,
    "role_name": "Employee"
  }
]
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/users/roles" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `POST /users`
Super Admin endpoint to create new Managers or Employees.
- **Automated Credential Email:** Asynchronously sends an onboarding email to the new user's registered email with their portal URL, email address, assigned role, and plaintext initial password.
- `status` defaults to `"active"` automatically.
- `role_id` defaults to `3` (`Employee`) if omitted, or you can specify `2` for `Manager`.
- You can alternatively provide `"role_name": "Manager"` instead of `role_id`.

- **Access:** `Super Admin` only
- **Headers:** 
  - `Content-Type: application/json`
  - `Authorization: Bearer <access_token>`
- **Request Body Fields:**
  - `first_name` (string, required): Letters, spaces, dots, apostrophes, or hyphens only (must start with a letter).
  - `last_name` (string, optional): Letters, spaces, dots, apostrophes, or hyphens only.
  - `email` (string, required): Valid unique email address (case-insensitive; reusable after user soft-deletion).
  - `contact_number` (string, required): Strictly 10-digit numeric phone number (reusable after user soft-deletion).
  - `password` (string, required, min 6 chars): Password.
  - `role_id` (integer, optional, default: `3`): `2` for Manager, `3` for Employee.
  - `role_name` (string, optional): Alternatively pass `"Manager"` or `"Employee"`.
  - `status` (string, optional, default: `"active"`): `"active"` or `"inactive"`.

**Sample Request Body (Creating a Manager):**
```json
{
  "first_name": "Rajesh",
  "last_name": "Kumar",
  "email": "rajesh.kumar@gjspaces.com",
  "contact_number": "9876543210",
  "password": "SecurePassword123!",
  "role_id": 2
}
```

**Sample Request Body (Creating an Employee - minimal):**
```json
{
  "first_name": "Priya",
  "last_name": "Sharma",
  "email": "priya.sharma@gjspaces.com",
  "contact_number": "9876543211",
  "password": "SecurePassword123!"
}
```
*(Automatically assigns `role_name`: "Employee" and `status`: "active")*

**Response `201 Created`:**
```json
{
  "id": "7b0a7082-f54e-4e31-8bc4-72945d8b8a01",
  "first_name": "Rajesh",
  "last_name": "Kumar",
  "email": "rajesh.kumar@gjspaces.com",
  "contact_number": "9876543210",
  "role_name": "Manager",
  "status": "active"
}
```

**Common Error Responses:**
- `400 Bad Request` (Invalid role):
  ```json
  {
    "detail": "Role with ID '99' does not exist."
  }
  ```
- `403 Forbidden` (Attempting to create another Super Admin):
  ```json
  {
    "detail": "Secondary Super Admin users cannot be created via this endpoint."
  }
  ```
- `409 Conflict` (Email or Contact already in use):
  ```json
  {
    "detail": "Email 'rajesh.kumar@gjspaces.com' is already registered."
  }
  ```

**cURL Example:**
```bash
curl -X POST "http://localhost:8000/users" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <access_token>" \
  -d '{
    "first_name": "Rajesh",
    "last_name": "Kumar",
    "email": "rajesh.kumar@gjspaces.com",
    "contact_number": "+919876543210",
    "password": "SecurePassword123!",
    "role_id": 2
  }'
```

---

#### `GET /users`
Lists active workforce users.

- **Access:** `Super Admin`, `Manager`
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Query Parameters (Optional):**
  - `role_id` (integer): Filter by Role ID (`?role_id=2` or `?role_id=3`)
  - `status` (string): Filter by user status (`?status=active`)
- **Request Body:** None

**Response `200 OK`:**
```json
[
  {
    "id": "7b0a7082-f54e-4e31-8bc4-72945d8b8a01",
    "first_name": "Rajesh",
    "last_name": "Kumar",
    "email": "rajesh.kumar@gjspaces.com",
    "contact_number": "+919876543210",
    "role_name": "Manager",
    "status": "active"
  }
]
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/users" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `GET /users/{user_id}`
Retrieves a single user's profile and assigned role by UUID.

- **Access:** `Super Admin`, `Manager`
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Path Parameters:**
  - `user_id` (UUID string, required)
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "id": "7b0a7082-f54e-4e31-8bc4-72945d8b8a01",
  "first_name": "Rajesh",
  "last_name": "Kumar",
  "email": "rajesh.kumar@gjspaces.com",
  "contact_number": "+919876543210",
  "role_name": "Manager",
  "status": "active"
}
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/users/7b0a7082-f54e-4e31-8bc4-72945d8b8a01" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `DELETE /users/{user_id}`
Soft deletes a user record (sets `is_deleted = true`, `status = 'inactive'`).

- **Access:** `Super Admin` only
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Path Parameters:**
  - `user_id` (UUID string, required)
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "message": "User 'Rajesh Kumar' soft-deleted successfully.",
  "user_id": "7b0a7082-f54e-4e31-8bc4-72945d8b8a01"
}
```

**cURL Example:**
```bash
curl -X DELETE "http://localhost:8000/users/7b0a7082-f54e-4e31-8bc4-72945d8b8a01" \
  -H "Authorization: Bearer <access_token>"
```

---

### 3.4 Attendance & Daily Tasks (`/attendance`)

---

#### `POST /attendance/mark-present`
Employee marks their attendance as present for today, capturing `login_time`. Optionally accepts `to_do` or `to_do_list`.

- **Access:** Any authenticated user (`Super Admin`, `Manager`, `Employee`)
- **Headers:** 
  - `Content-Type: application/json` (optional if passing body)
  - `Authorization: Bearer <access_token>`
- **Request Body Fields (All Optional):**
  - `to_do` (string, optional): Initial daily tasks or to-do list for today.
  - `to_do_list` (string, optional): Alias for `to_do`.

**Sample Request Body (Optional - leave empty `{}` or omit if no to-do yet):**
```json
{
  "to_do": "1. Review sprint tasks\n2. Work on CRM attendance module"
}
```

**Response `201 Created`:**
```json
{
  "attendance_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "user_id": "0a84de0f-982e-47b0-880b-bd80e55d3de6",
  "login_time": "2026-11-19T09:30:00Z",
  "logout_time": null,
  "to_do_list": "1. Review sprint tasks\n2. Work on CRM attendance module"
}
```

**Common Error Responses:**
- `400 Bad Request` (Attempting to mark present after already checking out):
  ```json
  {
    "detail": "You have already checked out for today at 18:00:00. Cannot mark attendance again today."
  }
  ```
- `409 Conflict` (Attempting to mark present multiple times):
  ```json
  {
    "detail": "Attendance already marked present for today at 09:30:00. Attendance can only be marked once per day."
  }
  ```

**cURL Example:**
```bash
curl -X POST "http://localhost:8000/attendance/mark-present" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `PUT /attendance/tasks`
Submits or updates the employee's daily `to_do_list` / task deliverables for today's active attendance record.

- **Access:** Any authenticated user (`Super Admin`, `Manager`, `Employee`)
- **Headers:** 
  - `Content-Type: application/json`
  - `Authorization: Bearer <access_token>`
- **Request Body Fields:**
  - `to_do_list` (string, required): Summary or bullet points of daily tasks / deliverables.

**Sample Request Body:**
```json
{
  "to_do_list": "1. Implemented attendance API module\n2. Tested mark-present and logout flows\n3. Updated documentation"
}
```

**Response `200 OK`:**
```json
{
  "attendance_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "user_id": "0a84de0f-982e-47b0-880b-bd80e55d3de6",
  "login_time": "2026-11-19T09:30:00Z",
  "logout_time": null,
  "to_do_list": "1. Implemented attendance API module\n2. Tested mark-present and logout flows\n3. Updated documentation"
}
```

**Common Error Responses:**
- `400 Bad Request` (Empty task content):
  ```json
  {
    "detail": "Task content cannot be empty."
  }
  ```
- `400 Bad Request` (Attempting to update tasks after check-out):
  ```json
  {
    "detail": "Cannot update tasks after check-out. You have already logged out today at 18:00:00."
  }
  ```
- `404 Not Found`:
  ```json
  {
    "detail": "No attendance record found for today. Please mark present first."
  }
  ```

**cURL Example:**
```bash
curl -X PUT "http://localhost:8000/attendance/tasks" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <access_token>" \
  -d '{
    "to_do_list": "1. Implemented attendance API\n2. Verified database schema"
  }'
```

---

#### `POST /attendance/logout`
Clocks out the employee for the workday, capturing the `logout_time`.

- **Access:** Any authenticated user (`Super Admin`, `Manager`, `Employee`)
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "message": "Logged out successfully.",
  "attendance_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "login_time": "2026-11-19T09:30:00Z",
  "logout_time": "2026-11-19T18:00:00Z",
  "to_do_list": "1. Implemented attendance API module\n2. Tested mark-present and logout flows\n3. Updated documentation"
}
```

**Common Error Responses:**
- `400 Bad Request` (Already checked out):
  ```json
  {
    "detail": "Already logged out today at 18:00:00. You cannot check out multiple times."
  }
  ```
- `404 Not Found` (Never marked present today):
  ```json
  {
    "detail": "No attendance record found for today. You must mark present before checking out."
  }
  ```
- `400 Bad Request` (Already clocked out):
  ```json
  {
    "detail": "Already logged out today at 18:00:00 UTC."
  }
  ```

**cURL Example:**
```bash
curl -X POST "http://localhost:8000/attendance/logout" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `GET /attendance/today`
Retrieves the logged-in employee's active attendance record and tasks for today.

- **Access:** Any authenticated user (`Super Admin`, `Manager`, `Employee`)
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Request Body:** None

**Response `200 OK`:**
```json
{
  "attendance_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "user_id": "0a84de0f-982e-47b0-880b-bd80e55d3de6",
  "login_time": "2026-11-19T09:30:00Z",
  "logout_time": "2026-11-19T18:00:00Z",
  "to_do_list": "1. Implemented attendance API module\n2. Tested mark-present and logout flows\n3. Updated documentation"
}
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/attendance/today" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `GET /attendance/my-history`
Retrieves the logged-in employee's past attendance records.

- **Access:** Any authenticated user (`Super Admin`, `Manager`, `Employee`)
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Query Parameters (Optional):**
  - `limit` (integer, default `30`, min `1`, max `100`): Max records to return.
- **Request Body:** None

**Response `200 OK`:**
```json
[
  {
    "attendance_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "user_id": "0a84de0f-982e-47b0-880b-bd80e55d3de6",
    "login_time": "2026-11-19T09:30:00Z",
    "logout_time": "2026-11-19T18:00:00Z",
    "to_do_list": "1. Implemented attendance API module"
  }
]
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/attendance/my-history?limit=10" \
  -H "Authorization: Bearer <access_token>"
```

---

#### `GET /attendance`
Super Admin and Manager endpoint to view workforce attendance across all employees, enriched with employee name and email.

- **Access:** `Super Admin`, `Manager`
- **Headers:** 
  - `Authorization: Bearer <access_token>`
- **Query Parameters (Optional):**
  - `target_date` (string, format `YYYY-MM-DD`): Filter attendance on a specific calendar date (e.g. `?target_date=2026-11-19`).
  - `user_id` (UUID): Filter attendance for a specific employee.
- **Request Body:** None

**Response `200 OK`:**
```json
[
  {
    "attendance_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "user_id": "0a84de0f-982e-47b0-880b-bd80e55d3de6",
    "employee_name": "Priya Sharma",
    "email": "priya.sharma@gjspaces.com",
    "login_time": "2026-11-19T09:30:00Z",
    "logout_time": "2026-11-19T18:00:00Z",
    "to_do_list": "1. Implemented attendance API module"
  }
]
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/attendance?target_date=2026-11-19" \
  -H "Authorization: Bearer <access_token>"
```

---

### 3.5 Lead Master Configuration (`/lead-sources`, `/lead-categories`, `/lead-statuses`)

Master configuration endpoints for managing lead dropdowns and taxonomy in the CRM.

---

#### 1. Lead Sources (`/lead-sources`)

##### `POST /lead-sources`
Adds a new lead source (e.g. *Instagram, Website, Justdial*).
- **Access:** `Super Admin` only
- **Headers:** 
  - `Content-Type: application/json`
  - `Authorization: Bearer <access_token>`
- **Request Body:**
```json
{
  "name": "LinkedIn Ads",
  "description": "Leads from LinkedIn B2B campaigns"
}
```
- **Response `201 Created`:**
```json
{
  "id": 7,
  "name": "LinkedIn Ads",
  "description": "Leads from LinkedIn B2B campaigns",
  "is_active": true
}
```

##### `GET /lead-sources`
Retrieves all active lead sources for dropdown options.
- **Access:** `Super Admin` only
- **Headers:** `Authorization: Bearer <access_token>`
- **Response `200 OK`:**
```json
[
  { "id": 1, "name": "Instagram", "description": "Leads from Instagram ads & page", "is_active": true },
  { "id": 2, "name": "Website", "description": "Organic form inquiries from company website", "is_active": true },
  { "id": 3, "name": "Justdial", "description": "Inquiries from Justdial listings", "is_active": true },
  { "id": 4, "name": "Facebook", "description": "Leads from Facebook ad campaigns", "is_active": true },
  { "id": 5, "name": "Referral", "description": "Word-of-mouth or customer referral", "is_active": true },
  { "id": 6, "name": "Direct Walk-in", "description": "Walk-in inquiries at project office", "is_active": true }
]
```

##### `PUT /lead-sources/{id}`
Updates a lead source's name, description, or active status.
- **Access:** `Super Admin` only
- **Path Parameter:** `id` (integer)
- **Request Body:**
```json
{
  "name": "Instagram Influencers",
  "description": "Updated description",
  "is_active": true
}
```

##### `DELETE /lead-sources/{id}`
Soft deletes a lead source.
- **Access:** `Super Admin` only
- **Response `200 OK`:**
```json
{
  "message": "Lead Source 'LinkedIn Ads' deleted successfully.",
  "id": 7
}
```

---

#### 2. Lead Categories (`/lead-categories`)

##### `POST /lead-categories`
Adds a new lead category (e.g. *Hot, Warm, Cold*).
- **Access:** `Super Admin` only
- **Request Body:**
```json
{
  "name": "Ultra Hot",
  "description": "Immediate decision maker ready to book"
}
```
- **Response `201 Created`:**
```json
{
  "id": 4,
  "name": "Ultra Hot",
  "description": "Immediate decision maker ready to book",
  "is_active": true
}
```

##### `GET /lead-categories`
Retrieves all active lead categories.
- **Access:** `Super Admin` only
- **Response `200 OK`:**
```json
[
  { "id": 1, "name": "Hot", "description": "High purchase intent, immediate follow-up required", "is_active": true },
  { "id": 2, "name": "Warm", "description": "Interested buyer evaluating options", "is_active": true },
  { "id": 3, "name": "Cold", "description": "Low engagement or future prospect", "is_active": true }
]
```

##### `PUT /lead-categories/{id}`
Updates a lead category.
- **Access:** `Super Admin` only

##### `DELETE /lead-categories/{id}`
Soft deletes a lead category.
- **Access:** `Super Admin` only

---

#### 3. Lead Statuses (`/lead-statuses`)

##### `POST /lead-statuses`
Adds a new lead lifecycle status.
- **Access:** `Super Admin` only
- **Request Body:**
```json
{
  "name": "Token Advance Paid",
  "description": "Client paid booking token amount"
}
```
- **Response `201 Created`:**
```json
{
  "id": 9,
  "name": "Token Advance Paid",
  "description": "Client paid booking token amount",
  "is_active": true
}
```

##### `GET /lead-statuses`
Retrieves all active lead statuses.
- **Access:** `Super Admin` only
- **Response `200 OK`:**
```json
[
  { "id": 1, "name": "New Lead", "description": "Newly created lead, not contacted yet", "is_active": true },
  { "id": 2, "name": "Contacted", "description": "First call/message delivered to lead", "is_active": true },
  { "id": 3, "name": "Follow-up", "description": "Follow-up conversation in progress", "is_active": true },
  { "id": 4, "name": "Site Visit Scheduled", "description": "Appointment booked for property tour", "is_active": true },
  { "id": 5, "name": "Site Visit Completed", "description": "Client attended property walkthrough", "is_active": true },
  { "id": 6, "name": "Negotiation", "description": "Price or terms negotiation underway", "is_active": true },
  { "id": 7, "name": "Closed Won", "description": "Booking finalized and deal closed", "is_active": true },
  { "id": 8, "name": "Lost", "description": "Lead dropped or opted out", "is_active": true }
]
```

##### `PUT /lead-statuses/{id}`
Updates a lead status.
- **Access:** `Super Admin` only

##### `DELETE /lead-statuses/{id}`
Soft deletes a lead status.
- **Access:** `Super Admin` only

---

## 4. End-to-End Testing Workflow

```mermaid
flowchart TD
    A["1. Login Employee<br/>POST /auth/login"] --> B["2. Mark Attendance<br/>POST /attendance/mark-present"]
    B --> C["3. Upload Tasks / To-Do<br/>PUT /attendance/tasks"]
    C --> D["4. Check Status<br/>GET /attendance/today"]
    D --> E["5. Clock Out<br/>POST /attendance/logout"]
    E --> F["6. Manager Monitoring<br/>GET /attendance"]
```

### 1. Login as Employee
```bash
curl -s -X POST "http://localhost:8000/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email": "priya.sharma@gjspaces.com", "password": "Password123!"}'
```

### 2. Mark Attendance as Present (Check-In)
Captures `login_time`:
```bash
curl -s -X POST "http://localhost:8000/attendance/mark-present" \
  -H "Authorization: Bearer <EMPLOYEE_TOKEN>"
```

### 3. Upload Daily Tasks / To-Do List
```bash
curl -s -X PUT "http://localhost:8000/attendance/tasks" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <EMPLOYEE_TOKEN>" \
  -d '{
    "to_do_list": "1. Client onboarding\n2. Code review\n3. Tested endpoints"
  }'
```

### 4. Verify Today's Attendance
```bash
curl -s -X GET "http://localhost:8000/attendance/today" \
  -H "Authorization: Bearer <EMPLOYEE_TOKEN>"
```

### 5. Clock Out (Log Out)
Captures `logout_time`:
```bash
curl -s -X POST "http://localhost:8000/attendance/logout" \
  -H "Authorization: Bearer <EMPLOYEE_TOKEN>"
```

### 6. Manager Review (Super Admin / Manager Token)
Inspect workforce attendance:
```bash
curl -s -X GET "http://localhost:8000/attendance" \
  -H "Authorization: Bearer <SUPER_ADMIN_TOKEN>"
```

---

## 3.6 Configurable Forms (`/forms`)

Provides a dynamic form configuration engine where Super Admin can define, modify, reorder, and soft-delete forms and their fields.
Pre-seeded with the 5 core `FormTypeEnum` types (`lead_form`, `loan_form`, `project_form`, `plotting_form`, `commercial_project_form`) and the client's 5 Google Forms:
1. **Lead Format** (`lead_form`, 26 fields)
2. **Project Form** (`project_form`, 29 fields)
3. **Plotting Form** (`plotting_form`, 12 fields)
4. **Commercial Project Form** (`commercial_project_form`, 21 fields)
5. **Loan Format** (`loan_form`, 9 fields)

---

### `GET /forms/types`
Lists all active form types (`5` core enum types + any custom types created by Super Admin).

- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params:** `is_active` (boolean, optional)

---

### `POST /forms/types`
Creates a new `form_type` before creating a form of that type.

- **Access:** `Super Admin` only

**Request Body:**
```json
{
  "form_type": "site_visit_form",
  "is_active": true
}
```

---

### `PUT /forms/types/{type_id}`
Updates a custom `form_type` or toggles `is_active`.

- **Access:** `Super Admin` only

---

### `DELETE /forms/types/{type_id}`
Soft deletes a custom `form_type` (core enum types and types in use by active forms cannot be deleted).

- **Access:** `Super Admin` only

---

### `GET /forms`
Retrieves all active configured forms with their active field counts.

- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params:** `is_active` (boolean, optional), `form_type` (string, optional)

**Response `200 OK`:**
```json
[
  {
    "id": "5521e888-269f-49dd-a532-f00415468cb9",
    "form_type": "lead_form",
    "form_title": "Lead Format",
    "description": "Client lead capture form for prospective property buyers",
    "is_active": true,
    "field_count": 26,
    "created_at": "2026-11-20T11:09:22.460000Z",
    "updated_at": "2026-11-20T11:09:22.460000Z"
  },
  {
    "id": "291bda47-a609-463c-852b-35fbdb1668f4",
    "form_type": "project_form",
    "form_title": "Project Form",
    "description": "Residential project details and developer registration form",
    "is_active": true,
    "field_count": 29,
    "created_at": "2026-11-20T11:09:22.460000Z",
    "updated_at": "2026-11-20T11:09:22.460000Z"
  }
]
```

---

### `GET /forms/{form_id}`
Retrieves a complete form definition along with all its active fields sorted by `display_order`.

- **Access:** `Super Admin`, `Manager`, `Employee`

**Response `200 OK`:**
```json
{
  "id": "5521e888-269f-49dd-a532-f00415468cb9",
  "form_title": "Lead Format",
  "description": "Client lead capture form for prospective property buyers",
  "is_active": true,
  "field_count": 26,
  "created_at": "2026-11-20T11:09:22.460000Z",
  "updated_at": "2026-11-20T11:09:22.460000Z",
  "fields": [
    {
      "id": "c1397bd7-d52a-4d64-af98-3f0af84cf26d",
      "form_id": "5521e888-269f-49dd-a532-f00415468cb9",
      "field_name": "Customer Name",
      "field_type": "text",
      "is_required": true,
      "display_order": 1,
      "options": null,
      "is_active": true,
      "created_at": "2026-11-20T11:09:22.460000Z",
      "updated_at": "2026-11-20T11:09:22.460000Z"
    },
    {
      "id": "90e1f487-b5ca-4a0b-9dfc-2ea90098bc14",
      "form_id": "5521e888-269f-49dd-a532-f00415468cb9",
      "field_name": "Configuration",
      "field_type": "select",
      "is_required": true,
      "display_order": 4,
      "options": ["1 BHK", "2 BHK", "3 BHK", "4 BHK", "Plotting", "Commercial (Shop,office space)", "Other"],
      "is_active": true,
      "created_at": "2026-11-20T11:09:22.460000Z",
      "updated_at": "2026-11-20T11:09:22.460000Z"
    }
  ]
}
```

---

### `POST /forms`
Creates a new custom form. Requires an active `form_type` (create new types first via `POST /forms/types`).

- **Access:** `Super Admin` only

**Request Body:**
```json
{
  "form_type": "site_visit_form",
  "form_title": "Site Visit Feedback Form",
  "description": "Feedback form collected after customer site visit",
  "is_active": true
}
```

---

### `PUT /forms/{form_id}`
Updates a form's `form_type`, title, description, or `is_active` status.

- **Access:** `Super Admin` only

**Request Body:**
```json
{
  "form_type": "site_visit_form",
  "form_title": "Updated Site Visit Feedback",
  "description": "Updated description",
  "is_active": true
}
```

---

### `DELETE /forms/{form_id}`
Soft deletes a form and all associated fields.

- **Access:** `Super Admin` only

---

### `GET /forms/{form_id}/fields`
Retrieves ordered non-deleted fields for a specific form.

- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params:** `is_active` (`true`/`false`, optional)

---

### `GET /forms/fields/{field_id}`
Retrieves a single form field by `field_id`.

- **Access:** `Super Admin`, `Manager`, `Employee`

---

### `POST /forms/{form_id}/fields`
Adds a new field to an existing form.
- **Validation Rules:**
  - `field_name`: Required, non-empty, unique within the form (`409` on duplicate), max `255` characters, meaningful text required.
  - `field_type`: Allowed values: `text`, `textarea`, `number`, `select`, `multiselect`, `radio`, `date`, `boolean`, `phone`, `email`, `checkbox`.
  - `options`: At least one non-empty option is required when `field_type` is `select`, `multiselect`, or `radio`.
  - `display_order`: Integer `>= 0` (`0` auto-appends to end).
  - `is_required`, `is_active`: Strictly JSON boolean (`true`/`false`).

- **Access:** `Super Admin` only

**Request Body:**
```json
{
  "field_name": "Overall Rating",
  "field_type": "select",
  "is_required": true,
  "display_order": 1,
  "options": ["Excellent", "Good", "Average", "Poor"],
  "is_active": true
}
```

---

### `PUT /forms/fields/{field_id}`
Updates a field's properties (enforces non-empty unique `field_name`, valid `field_type`, non-empty `options` for choice types, `display_order >= 0`, and strict booleans).

- **Access:** `Super Admin` only

**Request Body:**
```json
{
  "field_name": "Overall Rating (1 to 5 Stars)",
  "options": ["1 Star", "2 Stars", "3 Stars", "4 Stars", "5 Stars"],
  "is_required": true
}
```

---

### `DELETE /forms/fields/{field_id}`
Soft deletes a specific field.

- **Access:** `Super Admin` only

---

### `PUT /forms/{form_id}/reorder-fields`
Bulk updates the display order of fields in a form. *(Canonical path is `/reorder-fields`, not `/recorder-fields`.)*

- **Access:** `Super Admin` only

**Request Body:**
```json
{
  "orders": [
    {
      "field_id": "c1397bd7-d52a-4d64-af98-3f0af84cf26d",
      "display_order": 1
    },
    {
      "field_id": "90e1f487-b5ca-4a0b-9dfc-2ea90098bc14",
      "display_order": 2
    }
  ]
}
```

---

## 3.7 CRM Form Submissions (`/crm/submissions`)

Allows Employees, Managers, and Super Admins to submit dynamic forms into the CRM, detect and resolve duplicate phone numbers (`override` vs `add_new`), and view or edit submitted data.

### Role Visibility & Editing Rules
- **Employee:** Sees and edits **only** submissions they created (`submitted_by`) or are assigned to (`assigned_to`), across all form types.
- **Manager & Super Admin:** Can view and edit all submissions. Only **Super Admin** can soft-delete submissions.

---

### `GET /crm/submissions/check-duplicate`
Pre-flight check to see if a phone number already exists in CRM.

- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params:** `phone` (string, required, min 7 chars), `form_id` (UUID, optional)

---

### `POST /crm/submissions`
Validates and saves a dynamic form submission into the database, and dual-syncs the record into its corresponding core domain table (`leads`, `projects`, `plottings`, `commercial_projects`, `loans`) or dynamically created `custom_<form_type>` table.

- **Access:** `Super Admin`, `Manager`, `Employee`
- **Request Body:**
  - `form_id` (UUID, required)
  - `raw_lead_id` (UUID, optional — when provided after an employee's initial call on a confirmed `raw_leads` row, prefills omitted Customer Name / Contact fields from `raw_leads` and marks the raw lead as `converted` with `converted_submission_id` set; no separate `/convert` endpoint needed)
  - `values` (object mapping `field_id` UUID → answer value, required)
  - `duplicate_action` (string, optional: `"check"` [default], `"override"`, `"add_new"`)
  - `override_submission_id` (UUID, optional target when `duplicate_action="override"`)

**Sample Request Body:**
```json
{
  "form_id": "5521e888-269f-49dd-a532-f00415468cb9",
  "raw_lead_id": "9f1c2d3e-4a5b-6c7d-8e9f-0a1b2c3d4e5f",
  "values": {
    "b036ad34-153b-47e7-ab3d-293e931184f7": "Amit Sharma",
    "c5acfe1a-67c0-4854-b65a-774e3f15441c": "9876543210"
  },
  "duplicate_action": "check"
}
```

**Response `409 Conflict` (Duplicate Phone Detected when `duplicate_action="check"`):**
```json
{
  "is_duplicate": true,
  "normalized_phone": "9876543210",
  "message": "Duplicate phone number detected. Choose 'override' to update existing data or 'add_new' to create a new record.",
  "prompt_options": ["override", "add_new"],
  "matches": [
    {
      "submission_id": "a1b2c3d4-...",
      "form_id": "5521e888-...",
      "form_title": "Lead Format",
      "primary_name": "Amit Verma",
      "primary_contact": "9876543210",
      "submitted_by_name": "Rahul Talwalkar",
      "assigned_to_name": "Rahul Talwalkar",
      "can_override": true,
      "created_at": "2026-11-26T05:30:00Z",
      "updated_at": "2026-11-26T05:30:00Z"
    }
  ]
}
```
- **Response `201 Created`**: Created new submission (`action_taken: "created"`).
- **Response `200 OK`**: Overrode existing submission (`action_taken: "overridden"`).

---

### `GET /crm/submissions`
Retrieves paginated CRM submissions scoped by user role.

- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params:** `form_id` (UUID, optional), `form_type` (string, optional), `search` (string, optional), `page` (default `1`), `limit` (default `20`, max `100`).

---

### `GET /crm/submissions/{submission_id}`
Retrieves full submission details including ordered field values.

- **Access:** `Super Admin`, `Manager`, `Employee` (owner/assignee only)

---

### `PUT /crm/submissions/{submission_id}`
Edits submitted field values on an existing submission.

- **Access:** `Super Admin`, `Manager`, `Employee` (owner/assignee only)

**Sample Request Body:**
```json
{
  "values": {
    "b036ad34-153b-47e7-ab3d-293e931184f7": "Amit R. Sharma"
  }
}
```

---

### `DELETE /crm/submissions/{submission_id}`
Soft deletes a CRM submission.

- **Access:** `Super Admin` only

---

## 3.8 Raw Leads CSV / Excel Import & Assignment (`/raw-leads`)

Allows **Super Admins** and **Managers** to import raw leads from `.csv` or `.xlsx` files (automatically distributed `round_robin` by default), review and adjust employee assignments while the batch is in `pending_review`, and confirm the batch so assigned Employees can start calling.

### Workflow
1. **`POST /raw-leads/import`** — Upload `.csv` or `.xlsx` (`multipart/form-data`). Creates a batch with `assignment_status: "pending_review"`. Employees **cannot** see these leads yet.
2. **`GET /raw-leads/batches/{batch_id}/review`** — Inspect per-employee assignment counts and paginated leads in the batch.
3. **`PATCH /raw-leads/batches/{batch_id}/assignments`** — Adjust individual lead assignments, transfer leads from one employee to another, or re-distribute round-robin.
4. **`POST /raw-leads/batches/{batch_id}/confirm`** — Marks the batch as `confirmed` and releases assigned leads to Employees in `GET /raw-leads`.

---

### `POST /raw-leads/import`
- **Access:** `Super Admin`, `Manager`
- **Content-Type:** `multipart/form-data`
- **Form Fields:**
  - `file` (required `.csv` or `.xlsx` file, e.g. `NAME,ADDRESS,MOBILE NO`)
  - `source_label` (optional string)
  - `assignment_mode` (`round_robin` [default, auto-assigns across active Employees], `single`, `unassigned`)
  - `assigned_to` (Employee UUID, required if `assignment_mode="single"`)
  - `employee_ids` (optional list or comma-separated Employee UUIDs for `round_robin`; defaults to all active Employees)
  - `duplicate_policy` (`skip` [default] or `allow`)

---

### `GET /raw-leads/batches`
Lists uploaded CSV batches (optional query param: `assignment_status=pending_review|confirmed`).
- **Access:** `Super Admin`, `Manager`

---

### `GET /raw-leads/batches/{batch_id}/review`
Returns per-employee assignment counts (`assignment_breakdown`), `unassigned_count`, and paginated `items[]` for review.
- **Access:** `Super Admin`, `Manager`
- **Query Params:** `assigned_to`, `unassigned`, `search`, `page`, `limit`

---

### `PATCH /raw-leads/batches/{batch_id}/assignments`
Modifies lead assignments in a batch using `overrides`, `transfer_from_employee_id`/`transfer_to_employee_id`, or `recalculate_mode` (`round_robin`, `single`, `unassigned`).
- **Access:** `Super Admin`, `Manager`

**Sample Request Body:**
```json
{
  "overrides": [
    { "lead_id": "uuid-1", "assigned_to": "emp-uuid-2" },
    { "lead_id": "uuid-2", "assigned_to": null }
  ]
}
```

---

### `POST /raw-leads/batches/{batch_id}/confirm`
Confirms batch assignments (empty body, `{}` JSON, or optional final `overrides[]`) and releases leads to Employees.
- **Access:** `Super Admin`, `Manager`

**Sample Request Body (`application/json`, optional):**
```json
{}
```

---

### `PATCH /raw-leads/assign`
Bulk assigns or reassigns specific `lead_ids` or leads in a `batch_id`.
- **Access:** `Super Admin`, `Manager`

**Sample Request Body:**
```json
{
  "lead_ids": ["uuid-1", "uuid-2"],
  "assignment_mode": "single",
  "assigned_to": "emp-uuid-1"
}
```

---

### `GET /raw-leads`
Lists raw leads. Employees see **only** leads assigned to them from **confirmed** batches; Managers and Super Admins see all.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params:** `batch_id`, `assigned_to`, `unassigned`, `status`, `assignment_status`, `search`, `page`, `limit`

---

### `GET /raw-leads/{lead_id}`
Retrieves a single raw lead (`Employee`: own confirmed assigned leads only).
- **Access:** `Super Admin`, `Manager`, `Employee`

---

### `PATCH /raw-leads/{lead_id}/status`
Updates calling `status` (`new`, `called`, `interested`, `not_interested`, `no_answer`, `converted`) and `remarks`.
- **Access:** `Super Admin`, `Manager`, `Employee` (own confirmed assigned leads only)

**Sample Request Body:**
```json
{
  "status": "interested",
  "remarks": "Spoke with client, requested site visit."
}
```

---

### `DELETE /raw-leads/{lead_id}`
Soft deletes a raw lead.
- **Access:** `Super Admin` only

---

## 3.9 Website Enquiries (`/enquiries`)

Public lead-capture APIs for **Real Estate Consultation** and **Loan Enquiries** (stored with standard UUIDs), plus Super Admin listing/status APIs.

- **Consultation Admin Email:** Sent to `TO_EMAIL` (fallback `ADMIN_EMAIL`) from `.env` with all submitted form details.
- **Loan Admin Email:** Sent to `LOAN_ENQUIRY_EMAIL` (fallback `TO_EMAIL` / `ADMIN_EMAIL`) from `.env` with all submitted form details.
- **Client Notification Email:** Sends a simple confirmation notification to the user's `email` when provided (`clientEmailStatus: "queued"`), or skips when omitted (`"skipped_no_email"`).

---

### `POST /enquiries/consultation`
- **Access:** Public
- **Sample Request Body:**
```json
{
  "fullName": "Aarav Mehta",
  "phone": "+91 9876543210",
  "service": "Residential Properties",
  "email": "aarav@example.com",
  "location": "Baner, Pune",
  "budget": "₹1.5 Crore - ₹5 Crore",
  "description": "Looking for a 3 BHK residence near Baner Highway.",
  "agreePrivacy": true
}
```
- **Response `201 Created`:**
```json
{
  "success": true,
  "enquiryId": "a1b2c3d4-e5f6-4789-abcd-1234567890ef",
  "message": "Thank you for your enquiry! Our team will contact you shortly.",
  "notifications": {
    "adminEmailStatus": "queued",
    "clientEmailStatus": "queued"
  },
  "createdAt": "2026-12-03T10:15:00Z"
}
```

---

### `POST /enquiries/loan`
- **Access:** Public
- **Sample Request Body:**
```json
{
  "fullName": "Priya Kulkarni",
  "mobileNumber": "9876543210",
  "email": "priya@example.com",
  "city": "Pune",
  "loanRequirement": "Home Loan",
  "loanAmount": "₹50 Lakhs–1 Crore",
  "employmentType": "Salaried",
  "agreeConsent": true
}
```
- **Response `201 Created`:**
```json
{
  "success": true,
  "enquiryId": "f1e2d3c4-b5a6-4789-abcd-0987654321fe",
  "message": "Thank you for your enquiry! Our team will contact you shortly.",
  "notifications": {
    "adminEmailStatus": "queued",
    "clientEmailStatus": "queued"
  },
  "createdAt": "2026-12-03T10:15:00Z"
}
```

---

### `GET /enquiries/consultation`
Lists Real Estate Consultation enquiries.
- **Access:** `Super Admin` only
- **Query Params:** `service`, `budget`, `status` (`new` | `contacted` | `in_progress` | `closed`), `search`, `page` (`1`), `limit` (`20`)

---

### `GET /enquiries/consultation/{enquiry_id}`
Retrieves a single Consultation enquiry by UUID.
- **Access:** `Super Admin` only

---

### `PATCH /enquiries/consultation/{enquiry_id}/status`
Updates Consultation enquiry status (`new`, `contacted`, `in_progress`, `closed`).
- **Access:** `Super Admin` only

---

### `GET /enquiries/loan`
Lists Loan enquiries.
- **Access:** `Super Admin` only
- **Query Params:** `loan_requirement`, `loan_amount`, `employment_type`, `city`, `status` (`new` | `contacted` | `in_progress` | `closed`), `search`, `page` (`1`), `limit` (`20`)

---

### `GET /enquiries/loan/{enquiry_id}`
Retrieves a single Loan enquiry by UUID.
- **Access:** `Super Admin` only

---

### `PATCH /enquiries/loan/{enquiry_id}/status`
Updates Loan enquiry status (`new`, `contacted`, `in_progress`, `closed`).
- **Access:** `Super Admin` only

---

## 3.10 CRM Domain Tables & Dynamic Custom Tables

Every form submission (`POST /crm/submissions`, `PUT /crm/submissions/{submission_id}`, `DELETE /crm/submissions/{submission_id}`) automatically syncs to either its structured domain table (for the 5 core `form_type` values) or its auto-managed PostgreSQL table `custom_<form_type>` (for any custom `form_type` created via `POST /forms/types` and fields added via `POST /forms/{form_id}/fields`):

| `form_type` | Backing PostgreSQL Table | Dedicated Endpoints |
| :--- | :--- | :--- |
| `lead_form` | `leads` | `GET /leads`, `GET /leads/{lead_id}` |
| `project_form` | `projects` | `GET /projects`, `GET /projects/{project_id}` |
| `plotting_form` | `plottings` | `GET /plottings`, `GET /plottings/{plotting_id}` |
| `commercial_project_form` | `commercial_projects` | `GET /commercial-projects`, `GET /commercial-projects/{project_id}` |
| `loan_form` | `loans` | `GET /loans`, `GET /loans/{loan_id}` |
| `<custom_type>` | `custom_<custom_type>` (auto-created + auto-altered) | `GET /crm/records/{form_type}`, `GET /crm/records/{form_type}/{record_id}` |

**RBAC Scoping:** `Super Admin` and `Manager` can list and inspect all non-deleted records across every table. `Employee` can view **all** residential projects via `GET /projects` and `GET /projects/{project_id}`; on `/leads`, `/plottings`, `/commercial-projects`, `/loans`, and `/crm/records/{form_type}`, `Employee` can only list and inspect records where `submitted_by` or `assigned_to` matches their user ID (`403 Forbidden` otherwise).

---

### `GET /leads` & `GET /leads/{lead_id}`
Lists or retrieves converted/submitted lead records stored in the `leads` table.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params (`GET /leads`):** `preferred_location`, `configuration`, `tentative_budget`, `want_loan` (`true`/`false`), `next_call_date` (`YYYY-MM-DD`), `lead_status_id` (`int`), `lead_category_id` (`int`), `search`, `page` (`1`), `limit` (`20`)

---

### `GET /projects` & `GET /projects/{project_id}`
Lists or retrieves residential project records from `projects`.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params (`GET /projects`):** `preferred_location`, `builder_name`, `fos_name`, `search`, `page` (`1`), `limit` (`20`)

---

### `GET /plottings` & `GET /plottings/{plotting_id}`
Lists or retrieves plotting project records from `plottings`.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params (`GET /plottings`):** `plotting_type`, `preferred_location`, `investor_deal_available`, `search`, `page` (`1`), `limit` (`20`)

---

### `GET /commercial-projects` & `GET /commercial-projects/{project_id}`
Lists or retrieves commercial project records from `commercial_projects`.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params (`GET /commercial-projects`):** `commercial_type`, `preferred_location`, `tentative_roi`, `search`, `page` (`1`), `limit` (`20`)

---

### `GET /loans` & `GET /loans/{loan_id}`
Lists or retrieves loan records from `loans`.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params (`GET /loans`):** `loan_type`, `employment_status`, `next_call_date` (`YYYY-MM-DD`), `search`, `page` (`1`), `limit` (`20`)

---

### `GET /crm/records/{form_type}` & `GET /crm/records/{form_type}/{record_id}`
Lists or retrieves rows directly from the dynamically created `custom_<form_type>` table for any custom form type created via `POST /forms/types`.
- **Access:** `Super Admin`, `Manager`, `Employee`
- **Query Params (`GET /crm/records/{form_type}`):** `page` (`1`), `limit` (`20`)
- **Note:** Passing one of the 5 core `form_type` keys returns `400 Bad Request` directing clients to `/leads`, `/projects`, `/plottings`, `/commercial-projects`, or `/loans`.
