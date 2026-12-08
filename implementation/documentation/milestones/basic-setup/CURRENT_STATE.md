# Swiss SPC System - Basic Setup Milestone

**Date:** March 4, 2026
**Status:** Completed
**Version:** 1.0

---

## Table of Contents

1. [Overview](#overview)
2. [Technology Stack](#technology-stack)
3. [Frontend Architecture](#frontend-architecture)
4. [Backend Architecture](#backend-architecture)
5. [Authentication & Authorization](#authentication--authorization)
6. [Database Schema](#database-schema)
7. [API Endpoints](#api-endpoints)
8. [Key Features](#key-features)
9. [Deployment](#deployment)
10. [Current Status](#current-status)

---

## Overview

The Swiss SPC (Sustainable Procurement Criteria) system is a full-stack web application designed to help users generate and manage sustainable procurement criteria using AI models. The system supports multiple user roles (regular users and administrators) and provides a comprehensive template management system.

### Core Functionality

- **User Authentication**: Secure JWT-based authentication with token refresh mechanism
- **User Management**: Admin interface for managing users and permissions
- **Prompt Template System**: Two-tier template architecture (global and user-specific)
- **AI Model Configuration**: Interface for selecting AI models and configuring API keys
- **Document Upload**: File upload functionality for reference documents

---

## Technology Stack

### Frontend

- **Framework**: React 18
- **UI Library**: Material-UI (MUI) v5
- **Routing**: React Router v6
- **State Management**: React Context API
- **HTTP Client**: Fetch API with custom authentication wrapper
- **Build Tool**: Vite
- **Styling**: Material-UI theming system

### Backend

- **Framework**: Flask (Python)
- **ORM**: SQLAlchemy
- **Database**: SQLite (development/production)
- **Authentication**: Flask-JWT-Extended
- **Password Hashing**: bcrypt (12 rounds)
- **CORS**: Flask-CORS
- **Validation**: Custom validators

### Deployment

- **Platform**: Railway.app
- **Containerization**: Docker
- **Frontend**: Nginx serving static build
- **Backend**: Gunicorn WSGI server

---

## Frontend Architecture

### Directory Structure

```
frontend/src/
├── components/
│   ├── admin/                    # Admin-specific components
│   │   ├── UserListCard.jsx
│   │   ├── CreateUserCard.jsx
│   │   ├── EditUserCard.jsx
│   │   └── GlobalTemplatesCard.jsx
│   ├── generatecriteria/         # Criteria generation components
│   │   ├── ConfigurationCard.jsx
│   │   ├── TemplateManager.jsx
│   │   ├── FileUploader.jsx
│   │   ├── CreateTemplateDialog.jsx
│   │   ├── EditTemplateDialog.jsx
│   │   └── DeleteTemplateDialog.jsx
│   ├── Header.jsx                # Navigation bar (responsive)
│   ├── Layout.jsx                # Page wrapper
│   ├── Content.jsx               # Content area wrapper
│   ├── ProtectedRoute.jsx        # Authentication guard
│   └── AdminRoute.jsx            # Admin access guard
├── context/
│   └── AuthContext.jsx           # Global authentication state
├── hooks/
│   ├── admin/
│   │   ├── useUsers.js           # User management hook
│   │   └── useGlobalTemplates.js # Global templates hook
│   └── generatecriteria/
│       └── useTemplates.js       # Template management hook
├── pages/
│   ├── LandingPage.jsx           # Public welcome page
│   ├── LoginPage.jsx             # Authentication page
│   ├── Dashboard.jsx             # User homepage
│   ├── GenerateCriteria.jsx      # Main feature page
│   ├── AdminDashboard.jsx        # Admin panel
│   └── InfoPage.jsx              # Information page
├── services/
│   ├── adminService.js           # Admin API client
│   ├── templateService.js        # Template API client
│   └── modelService.js           # Model API client
├── App.jsx                       # Main routing
├── theme.js                      # MUI theme configuration
└── config.js                     # API configuration
```

### Pages

#### 1. LandingPage (`/`)
- Public welcome page
- Navigation to login and info pages
- Unauthenticated access

#### 2. LoginPage (`/login`)
- User authentication form
- Username/password input
- Error handling and validation
- Redirects to dashboard on success

#### 3. Dashboard (`/dashboard`)
- Protected route (authentication required)
- Welcome message with user information
- Quick action buttons:
  - Generate Criteria
  - Admin Dashboard (admin only)
- User information display (username, email, role, status)

#### 4. GenerateCriteria (`/generate-criteria`)
- Protected route
- Main application feature
- Three configuration sections:
  1. **Configuration Card**: Model selection and API key input
  2. **Template Manager**: Prompt template selection with CRUD operations
  3. **File Uploader**: Drag-and-drop PDF upload interface
- Modal dialogs for template operations
- Toast notifications for user feedback

#### 5. AdminDashboard (`/admin`)
- Admin-only protected route
- Four management sections:
  1. **User List**: View all users with edit/delete actions
  2. **Edit User**: Inline form for updating user details
  3. **Create User**: Form for adding new users
  4. **Global Templates**: Manage default templates for all users

#### 6. InfoPage (`/info`)
- Public information page
- Currently placeholder (TODO)

### Component Organization

#### Shared Components (`/components/`)
- **Header.jsx**: Responsive navigation bar
  - Desktop: Horizontal button layout
  - Mobile: Hamburger menu with drawer
  - Navigation items: Dashboard, Generate Criteria, Admin (conditional)
  - Logout button
  - Hover effects and styling

- **Layout.jsx**: Page wrapper providing consistent structure
  - Props: `title`, `titleColor`, `centered`, `contentSx`
  - Renders Header and Content components

- **ProtectedRoute.jsx**: Authentication guard
  - Checks if user is authenticated
  - Proactively refreshes expired tokens
  - Shows loading spinner during validation
  - Redirects to login if unauthenticated

- **AdminRoute.jsx**: Admin access guard
  - Verifies admin privileges
  - Redirects non-admins to dashboard

#### Feature-Specific Components

**Admin Components** (`/components/admin/`):
- Focused on user and global template management
- Each component handles specific admin functionality
- Consistent card-based UI with tables and forms

**Generate Criteria Components** (`/components/generatecriteria/`):
- Modular configuration interfaces
- Dialog components for modal interactions
- File upload with drag-and-drop support

### Custom Hooks

#### useTemplates (`/hooks/generatecriteria/useTemplates.js`)
Manages all template-related state and operations:
- **State**:
  - Templates list, loading, error states
  - Selected template and modal state
  - Operation-specific loading states (save, create, delete)
  - Snackbar notifications
- **Operations**:
  - `fetchTemplates()`: Get user templates with auto-sync
  - `handleSaveEdit(text)`: Update template text
  - `handleConfirmCreate({name, text, createForAll})`: Create new template
  - `handleConfirmDelete(deleteForAll)`: Delete template
  - `refresh(silent)`: Reload templates

#### useUsers (`/hooks/admin/useUsers.js`)
Manages user CRUD operations:
- **State**:
  - Users list, loading, error states
  - Create form, edit form states
  - Operation-specific loading/error states
- **Operations**:
  - `fetchUsers()`: Get all users
  - `handleCreateUser(e)`: Create new user
  - `handleUpdateUser(e)`: Update user details
  - `handleDeleteUser(user)`: Delete user with confirmation
  - Form change handlers for create and edit

#### useGlobalTemplates (`/hooks/admin/useGlobalTemplates.js`)
Manages global template fetching:
- Simplified hook for admin-only template list
- Loading and error state management

### Services (API Clients)

#### templateService.js
Centralized template API operations:
```javascript
- fetchTemplates(authFetch)
- createTemplate(authFetch, name, text)
- createTemplateForAll(authFetch, name, text)
- updateTemplate(authFetch, templateId, text)
- deleteTemplate(authFetch, templateId)
- deleteTemplateForAll(authFetch, templateId)
```

#### adminService.js
Admin-specific API operations:
```javascript
- fetchUsers(authFetch)
- createUser(authFetch, userData)
- updateUser(authFetch, userId, userData)
- deleteUser(authFetch, userId)
- fetchGlobalTemplates(authFetch)
```

#### modelService.js
Model management:
```javascript
- fetchModels(authFetch)
```

### AuthContext

Global authentication state provider:

**State**:
- `user`: Current user object (username, email, is_admin, is_active)
- `loading`: Authentication check in progress
- `accessToken`: JWT access token
- `refreshToken`: JWT refresh token

**Methods**:
- `login(accessToken, refreshToken, user)`: Initialize authenticated session
- `logout()`: Clear session and redirect to login
- `authFetch(url, options)`: Authenticated fetch wrapper
  - Automatically adds Authorization header
  - Proactive token refresh (checks expiry before request)
  - Reactive token refresh (retries on 401 with new token)
  - Returns standard fetch Response object

**Token Management**:
- Access tokens expire after 15 minutes
- Refresh tokens used to obtain new access tokens
- Proactive refresh when token is within 5 minutes of expiry
- Reactive refresh on 401 responses
- Token expiry extracted from JWT payload

---

## Backend Architecture

### Directory Structure

```
backend/app/
├── models/
│   ├── __init__.py               # Model exports
│   ├── user.py                   # User model
│   ├── prompt_template.py        # Global template model
│   └── user_prompt_template.py  # User template model
├── routes/
│   ├── __init__.py               # Blueprint registration
│   ├── auth.py                   # Authentication endpoints
│   ├── users.py                  # User management endpoints
│   └── api.py                    # Main API endpoints
├── utils/
│   ├── __init__.py               # Utility exports
│   ├── auth_helpers.py           # JWT helper functions
│   ├── decorators.py             # Custom decorators
│   ├── validators.py             # Input validation
│   ├── exceptions.py             # Custom exceptions
│   └── error_handlers.py         # Global error handling
├── __init__.py                   # Flask app factory
└── config.py                     # Configuration classes
scripts/
└── init_db.py                    # Database initialization
```

### Application Factory Pattern

The backend uses Flask's application factory pattern (`create_app()`):

```python
def create_app(config_name='development'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])

    # Initialize extensions
    db.init_app(app)
    jwt.init_app(app)
    CORS(app)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(api_bp)

    # Register error handlers
    register_error_handlers(app)

    # Create database tables
    with app.app_context():
        db.create_all()

    return app
```

### Models

#### User Model (`/models/user.py`)

**Fields**:
- `id` (Integer, Primary Key): Auto-incrementing user ID
- `username` (String, Unique, Required): Unique username
- `email` (String, Unique, Required): User email address
- `password_hash` (String, Required): Bcrypt hashed password
- `is_active` (Boolean, Default: True): Account active status
- `is_admin` (Boolean, Default: False): Admin privileges flag
- `created_at` (DateTime): Account creation timestamp
- `updated_at` (DateTime): Last update timestamp

**Methods**:
- `set_password(password)`: Hash and store password using bcrypt (12 rounds)
- `check_password(password)`: Verify password against stored hash
- `to_dict(include_timestamps=False)`: Serialize to JSON (excludes password)

**Static Methods**:
- `find_by_username(username)`: Query user by username
- `find_by_email(email)`: Query user by email
- `find_by_id(user_id)`: Query user by ID

**Relationships**:
- One-to-many with `UserPromptTemplate` (user.prompt_templates)

#### PromptTemplate Model (`/models/prompt_template.py`)

**Purpose**: Default/global templates created by administrators

**Fields**:
- `id` (String, Primary Key): Unique template identifier (kebab-case)
- `name` (String, Required): Display name
- `text` (Text, Required): Template prompt text
- `created_at` (DateTime): Creation timestamp
- `updated_at` (DateTime): Last update timestamp

**Methods**:
- `to_dict()`: Serialize to JSON

**Static Methods**:
- `find_by_id(template_id)`: Query template by ID
- `get_all()`: Get all global templates

**Default Templates** (Initialized at startup):
1. `final-web-search`: Web search based criteria generation
2. `academic-research`: Academic research papers
3. `technical-analysis`: Technical analysis and documentation
4. `custom-template`: User customizable template

#### UserPromptTemplate Model (`/models/user_prompt_template.py`)

**Purpose**: User-specific copies of templates that can be edited independently

**Fields**:
- `id` (Integer, Primary Key): Auto-incrementing ID
- `user_id` (Integer, Foreign Key, Required, Indexed): Owner user ID
- `template_id` (String, Required): Reference to original template
- `name` (String, Required): Template display name
- `text` (Text, Required): User's version of template text
- `created_at` (DateTime): Creation timestamp
- `updated_at` (DateTime): Last update timestamp

**Constraints**:
- Unique constraint on `(user_id, template_id)`: Each user has one copy per template

**Methods**:
- `to_dict(include_is_default=False)`: Serialize with optional default flag

**Static Methods**:
- `find_by_user_and_template(user_id, template_id)`: Find user's copy
- `get_user_templates(user_id)`: Get all templates for user
- `create_from_default(user_id, default_template)`: Create user copy from global
- `initialize_user_templates(user_id)`: Initialize all default templates for new user

**Relationships**:
- Many-to-one with `User` (template.user)

### Authentication System

#### JWT Configuration

**Token Types**:
1. **Access Token**:
   - Lifetime: 15 minutes
   - Used for API authentication
   - Contains user claims (username, email, is_admin)
   - Header: `Authorization: Bearer <access_token>`

2. **Refresh Token**:
   - Lifetime: 30 days
   - Used to obtain new access tokens
   - Stored securely on client side
   - Header: `Authorization: Bearer <refresh_token>`

**Custom JWT Claims**:
```python
{
    'username': user.username,
    'email': user.email,
    'is_admin': user.is_admin
}
```

#### Authentication Helpers (`/utils/auth_helpers.py`)

**Functions**:
- `get_current_user_id()`: Extract user ID from JWT token
- `get_current_user()`: Fetch full user object from database
- `is_current_user_admin()`: Check if current user is admin
- `get_user_claims()`: Get custom claims from JWT

**Usage**:
```python
@api_bp.route('/protected')
@jwt_required()
def protected_route():
    user_id = get_current_user_id()
    user = get_current_user()
    claims = get_user_claims()
    # ... route logic
```

#### Admin Decorator (`/utils/decorators.py`)

**@admin_required**:
- Must be used with `@jwt_required()`
- Verifies user has admin privileges
- Returns 403 Forbidden if not admin

**Example**:
```python
@api_bp.route('/admin-only')
@jwt_required()
@admin_required
def admin_only_route():
    # Only admins can access
    return jsonify({'message': 'Admin access granted'})
```

### Validation System (`/utils/validators.py`)

**Validation Functions**:
- `validate_required_fields(data, required_fields)`: Check for missing fields
- `validate_email(email)`: Email format validation
- `validate_password_strength(password)`: Password requirements (min 6 chars)
- `validate_username(username)`: Username format (3-50 alphanumeric/underscore)
- `validate_boolean_field(value, field_name)`: Boolean type validation

**Usage**:
```python
validate_required_fields(data, ['username', 'email', 'password'])
validate_email(data['email'])
validate_password_strength(data['password'])
```

### Error Handling

**Custom Exceptions** (`/utils/exceptions.py`):
- `ValidationError`: Input validation failures (400)
- `ResourceNotFoundError`: Resource not found (404)
- `DuplicateResourceError`: Duplicate resource (409)
- `DatabaseError`: Database operation failures (500)

**Global Error Handlers** (`/utils/error_handlers.py`):
- Standardized JSON error responses
- HTTP status code mapping
- Error message formatting

**Response Format**:
```json
{
  "status": "error",
  "message": "Error description",
  "errors": ["Detailed error 1", "Detailed error 2"]
}
```

---

## Database Schema

### Entity Relationship Diagram

```
┌─────────────────┐
│      User       │
├─────────────────┤
│ id (PK)         │
│ username        │◄───────┐
│ email           │        │
│ password_hash   │        │
│ is_active       │        │
│ is_admin        │        │
│ created_at      │        │
│ updated_at      │        │
└─────────────────┘        │
                           │ 1:N
                           │
┌─────────────────────────┼──────────┐
│   UserPromptTemplate    │          │
├─────────────────────────┼──────────┤
│ id (PK)                 │          │
│ user_id (FK) ───────────┘          │
│ template_id                        │
│ name                               │
│ text                               │
│ created_at                         │
│ updated_at                         │
│                                    │
│ UNIQUE(user_id, template_id)      │
└────────────────────────────────────┘

┌─────────────────────┐
│  PromptTemplate     │
├─────────────────────┤
│ id (PK)             │
│ name                │
│ text                │
│ created_at          │
│ updated_at          │
└─────────────────────┘
```

### Template Architecture

The system uses a **two-tier template architecture**:

1. **Global Templates (PromptTemplate)**:
   - Created by administrators
   - Serve as defaults for all users
   - Cannot be edited by regular users
   - When created, automatically copied to all existing users

2. **User Templates (UserPromptTemplate)**:
   - Personal copies of global templates
   - Users can edit their own copies independently
   - Changes don't affect other users
   - New users automatically receive copies of all global templates
   - When global template is deleted, all user copies are also deleted

**Auto-Sync Mechanism**:
- When a user fetches their templates, the system checks for new global templates
- If new defaults exist that the user doesn't have, they're automatically created
- Ensures all users have access to newly created global templates

---

## API Endpoints

### Authentication Endpoints (`/api/auth`)

#### POST /api/auth/login
Login with credentials

**Request**:
```json
{
  "username": "john_doe",
  "password": "secure_password"
}
```

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "Login successful",
  "data": {
    "user": {
      "id": 1,
      "username": "john_doe",
      "email": "john@example.com",
      "is_admin": false,
      "is_active": true
    },
    "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
    "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGc..."
  }
}
```

**Errors**:
- 400: Missing username or password
- 401: Invalid credentials
- 403: Account is inactive

#### POST /api/auth/refresh
Refresh access token

**Headers**:
```
Authorization: Bearer <refresh_token>
```

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "Token refreshed successfully",
  "data": {
    "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc..."
  }
}
```

#### GET /api/auth/me
Get current user information

**Headers**:
```
Authorization: Bearer <access_token>
```

**Response** (200 OK):
```json
{
  "status": "success",
  "data": {
    "user": {
      "id": 1,
      "username": "john_doe",
      "email": "john@example.com",
      "is_admin": false,
      "is_active": true
    }
  }
}
```

---

### User Management Endpoints (`/api/users`)

All user management endpoints require admin privileges.

#### GET /api/users
List all users

**Query Parameters**:
- `active_only` (boolean): Filter active users only
- `admin_only` (boolean): Filter admin users only

**Response** (200 OK):
```json
{
  "status": "success",
  "data": {
    "users": [
      {
        "id": 1,
        "username": "john_doe",
        "email": "john@example.com",
        "is_admin": false,
        "is_active": true
      }
    ]
  }
}
```

#### GET /api/users/:id
Get specific user

**Response** (200 OK):
```json
{
  "status": "success",
  "data": {
    "user": {
      "id": 1,
      "username": "john_doe",
      "email": "john@example.com",
      "is_admin": false,
      "is_active": true
    }
  }
}
```

#### POST /api/users
Create new user

**Request**:
```json
{
  "username": "jane_smith",
  "email": "jane@example.com",
  "password": "secure_password",
  "is_admin": false,
  "is_active": true
}
```

**Response** (201 Created):
```json
{
  "status": "success",
  "message": "User created successfully",
  "data": {
    "user": {
      "id": 2,
      "username": "jane_smith",
      "email": "jane@example.com",
      "is_admin": false,
      "is_active": true
    }
  }
}
```

**Validations**:
- Username: 3-50 alphanumeric characters or underscores
- Email: Valid email format
- Password: Minimum 6 characters
- Username and email must be unique

#### PUT /api/users/:id
Update user

**Request**:
```json
{
  "username": "jane_doe",
  "email": "jane.doe@example.com",
  "password": "new_password",  // Optional
  "is_admin": true,
  "is_active": true
}
```

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "User updated successfully",
  "data": {
    "user": {
      "id": 2,
      "username": "jane_doe",
      "email": "jane.doe@example.com",
      "is_admin": true,
      "is_active": true
    }
  }
}
```

#### DELETE /api/users/:id
Delete user

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "User deleted successfully"
}
```

**Protections**:
- Cannot delete yourself (self-deletion prevented)

---

### Prompt Template Endpoints (`/api/prompt-templates`)

#### GET /api/prompt-templates
Get user's templates (with auto-sync)

**Response** (200 OK):
```json
{
  "status": "success",
  "data": {
    "templates": [
      {
        "id": "final-web-search",
        "name": "Prompt: Final Web Search",
        "text": "This is a prompt template...",
        "is_default": true
      },
      {
        "id": "custom-1234567890",
        "name": "My Custom Template",
        "text": "Custom prompt text...",
        "is_default": false
      }
    ]
  }
}
```

**Behavior**:
- Automatically syncs new global templates to user
- Returns all user's templates with `is_default` flag

#### POST /api/prompt-templates
Create user-specific template

**Request**:
```json
{
  "name": "My Custom Template",
  "text": "Custom prompt text..."
}
```

**Response** (201 Created):
```json
{
  "status": "success",
  "message": "Prompt template created successfully",
  "data": {
    "template": {
      "id": "my-custom-template-1234567890",
      "name": "My Custom Template",
      "text": "Custom prompt text..."
    }
  }
}
```

**ID Generation**:
- Template ID: kebab-case name + timestamp
- Example: "my-custom-template-1709568000"

#### PUT /api/prompt-templates/:template_id
Update template text

**Request**:
```json
{
  "text": "Updated prompt text..."
}
```

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "Prompt template updated successfully",
  "data": {
    "template": {
      "id": "my-custom-template-1234567890",
      "name": "My Custom Template",
      "text": "Updated prompt text..."
    }
  }
}
```

#### DELETE /api/prompt-templates/:template_id
Delete user's template

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "Prompt template deleted successfully"
}
```

**Protections**:
- Users can only delete their own templates
- Cannot delete if template doesn't exist

---

### Global Template Endpoints (Admin Only) (`/api/prompt-templates`)

#### GET /api/prompt-templates/global
Get all global templates

**Response** (200 OK):
```json
{
  "status": "success",
  "data": {
    "templates": [
      {
        "id": "final-web-search",
        "name": "Prompt: Final Web Search",
        "text": "This is a prompt template..."
      }
    ]
  }
}
```

#### POST /api/prompt-templates/admin
Create global template for all users

**Request**:
```json
{
  "name": "New Global Template",
  "text": "Template text for all users..."
}
```

**Response** (201 Created):
```json
{
  "status": "success",
  "message": "Global prompt template created successfully",
  "data": {
    "template": {
      "id": "new-global-template-1234567890",
      "name": "New Global Template",
      "text": "Template text for all users..."
    }
  }
}
```

**Behavior**:
- Creates global PromptTemplate
- All existing users will auto-sync this template on next fetch
- New users will receive copy during initialization

#### DELETE /api/prompt-templates/admin/:template_id
Delete global template (cascades to all users)

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "Global prompt template deleted for all users"
}
```

**Behavior**:
- Deletes global PromptTemplate
- Cascades deletion to all UserPromptTemplate copies
- All users lose access to this template

---

### Model Endpoints (`/api/models`)

#### GET /api/models
Get available AI models

**Response** (200 OK):
```json
{
  "status": "success",
  "data": {
    "models": [
      {
        "id": "o4-mini",
        "name": "GPT o4-mini-"
      },
      {
        "id": "gpt-5o",
        "name": "GPT-5o"
      },
      {
        "id": "claude-opus-4.5",
        "name": "Claude Opus 4.5"
      }
    ]
  }
}
```

**Note**: Currently returns hardcoded list. TODO: Integrate with actual model providers.

---

## Key Features

### 1. Authentication & Authorization

**JWT-Based Authentication**:
- Secure token-based authentication system
- Access tokens (15-minute lifetime) for API requests
- Refresh tokens (30-day lifetime) for session persistence
- Custom JWT claims for user metadata

**Token Refresh Mechanism**:
- **Proactive Refresh**: Frontend checks token expiry before requests
  - If token expires in < 5 minutes, automatically refresh
  - Prevents 401 errors on active sessions
- **Reactive Refresh**: Automatic retry on 401 responses
  - Fetch new access token using refresh token
  - Retry original request with new token
  - Seamless user experience without re-login

**Role-Based Access Control**:
- User roles: Regular user, Administrator
- Admin-only routes and features
- Protected route guards on frontend
- Backend decorators for endpoint protection

### 2. User Management (Admin Only)

**CRUD Operations**:
- Create new users with validation
- View all users in sortable table
- Edit user details (username, email, password, status, role)
- Delete users with confirmation

**Features**:
- Inline edit form in admin dashboard
- Real-time form validation
- Success/error feedback with alerts
- Self-deletion prevention for admins
- Password strength requirements
- Email and username uniqueness validation

**User Fields**:
- Username (3-50 characters, alphanumeric + underscore)
- Email (valid format required)
- Password (min 6 characters, bcrypt hashed)
- Active status (enable/disable accounts)
- Admin status (grant/revoke admin privileges)

### 3. Prompt Template System

**Two-Tier Architecture**:

1. **Global Templates** (Admin-managed):
   - Created by administrators
   - Serve as defaults for all users
   - Automatically distributed to existing users
   - Cannot be edited by regular users
   - Deletion cascades to all user copies

2. **User Templates** (User-managed):
   - Personal copies of global templates
   - Each user can edit independently
   - Changes don't affect other users
   - Users can create custom templates
   - Users can delete their own templates

**Auto-Sync Mechanism**:
```
When user fetches templates:
1. Get all global templates from PromptTemplate
2. Get user's existing templates from UserPromptTemplate
3. Identify missing templates (global - user)
4. Create UserPromptTemplate for each missing template
5. Return complete list with is_default flag
```

**Template Operations**:
- **View**: Display all templates in dropdown selector
- **Create**: Add new template (user-specific or global)
- **Edit**: Modify template text in modal dialog
- **Delete**: Remove template with confirmation

**Template Management UI**:
- Template selector with search
- Action buttons: New, Edit, Delete
- Color-coded buttons (warning for edit, error for delete)
- Loading states during operations
- Toast notifications for feedback

### 4. Responsive Navigation

**Desktop View** (≥900px width):
- Horizontal button layout in header
- Dashboard, Generate Criteria, Admin (conditional) buttons
- Logout button
- Hover effects on buttons

**Mobile View** (<900px width):
- Hamburger menu icon
- Slide-out drawer from right
- Vertical list of navigation items
- Icons and text labels
- Auto-close on navigation

**Navigation Items**:
- Dashboard: User homepage
- Generate Criteria: Main feature page
- Admin: Admin dashboard (admins only)
- Logout: End session and redirect

### 5. Form Validation

**Frontend Validation**:
- Required field checks
- Email format validation
- Password strength indicators
- Real-time error messages
- Form state management

**Backend Validation**:
- Schema validation for all inputs
- Custom validators for each field type
- Standardized error responses
- Database constraint checks

**Validation Rules**:
- Username: 3-50 chars, alphanumeric + underscore
- Email: Standard email format
- Password: Minimum 6 characters
- Unique constraints: username, email

### 6. Error Handling

**Frontend**:
- Try-catch blocks for API calls
- User-friendly error messages
- Alert components for errors
- Toast notifications for operations

**Backend**:
- Custom exception classes
- Global error handlers
- Standardized JSON error responses
- HTTP status code mapping

**Error Response Format**:
```json
{
  "status": "error",
  "message": "Human-readable error message",
  "errors": ["Detailed error 1", "Detailed error 2"]
}
```

### 7. Material-UI Theming

**Color Palette**:
- **Primary**: Blue (#1976d2) - Main actions and headers
- **Secondary**: Purple (#9c27b0) - Section titles and accents
- **Accent**: Orange (#ff5722) - Special actions
- **Success**: Green (#4caf50) - Success messages
- **Error**: Red (#f44336) - Error messages and delete actions
- **Warning**: Orange (#ff9800) - Edit and caution actions

**Component Styling**:
- Consistent card-based layouts
- Elevation for depth (Paper component)
- Responsive spacing system
- Typography hierarchy

**Theme Configuration** (`theme.js`):
```javascript
const theme = createTheme({
  palette: {
    primary: { main: '#1976d2', ... },
    secondary: { main: '#9c27b0', ... },
    accent: { main: '#ff5722', ... },
    // ... other colors
  },
  components: {
    MuiButton: {
      variants: [
        // Custom accent button variant
      ]
    }
  }
});
```

---

## Authentication & Authorization

### Authentication Flow

#### Login Flow
```
1. User submits username + password
   ↓
2. Frontend: POST /api/auth/login
   ↓
3. Backend: Validate credentials
   ↓
4. Backend: Generate access + refresh tokens
   ↓
5. Backend: Return tokens + user data
   ↓
6. Frontend: Store tokens in AuthContext
   ↓
7. Frontend: Redirect to dashboard
```

#### Token Refresh Flow (Proactive)
```
1. User makes API request
   ↓
2. Frontend: Check token expiry
   ↓
3. If expires in < 5 minutes:
   a. POST /api/auth/refresh with refresh token
   b. Receive new access token
   c. Update AuthContext
   ↓
4. Make original request with new token
```

#### Token Refresh Flow (Reactive)
```
1. User makes API request
   ↓
2. Backend: Returns 401 Unauthorized
   ↓
3. Frontend: Detect 401 response
   ↓
4. Frontend: POST /api/auth/refresh
   ↓
5. Frontend: Receive new access token
   ↓
6. Frontend: Retry original request
   ↓
7. Success: Return response to caller
```

### Authorization Levels

#### Public Routes
- `/` - Landing page
- `/login` - Login page
- `/info` - Information page

#### Protected Routes (Authentication Required)
- `/dashboard` - User dashboard
- `/generate-criteria` - Criteria generation

#### Admin Routes (Admin Privileges Required)
- `/admin` - Admin dashboard

### Route Protection

**Frontend Guards**:
```jsx
<Route path="/dashboard" element={
  <ProtectedRoute>
    <Dashboard />
  </ProtectedRoute>
} />

<Route path="/admin" element={
  <AdminRoute>
    <AdminDashboard />
  </AdminRoute>
} />
```

**Backend Decorators**:
```python
@api_bp.route('/protected')
@jwt_required()
def protected_route():
    # Requires valid access token
    pass

@api_bp.route('/admin-only')
@jwt_required()
@admin_required
def admin_route():
    # Requires valid token + admin privileges
    pass
```

### Password Security

**Hashing Algorithm**: bcrypt
**Hash Rounds**: 12 (2^12 = 4096 iterations)
**Salt**: Automatically generated per password

**Implementation**:
```python
from bcrypt import hashpw, gensalt, checkpw

def set_password(self, password):
    self.password_hash = hashpw(
        password.encode('utf-8'),
        gensalt(12)
    ).decode('utf-8')

def check_password(self, password):
    return checkpw(
        password.encode('utf-8'),
        self.password_hash.encode('utf-8')
    )
```

---

## Deployment

### Railway.app Configuration

**Deployment Platform**: Railway.app
**Deployment Method**: Docker containers

### Frontend Deployment

**Container**: Nginx serving static build

**Dockerfile** (`frontend/Dockerfile`):
```dockerfile
FROM node:18-alpine as build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
ARG VITE_API_URL
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE $PORT
CMD ["nginx", "-g", "daemon off;"]
```

**Environment Variables**:
- `VITE_API_URL`: Backend API endpoint
- `PORT`: Exposed port (Railway assigns dynamically)

**Build Process**:
1. Build React app with Vite
2. Copy static files to Nginx
3. Configure Nginx for SPA routing
4. Expose on Railway-assigned port

### Backend Deployment

**Container**: Gunicorn WSGI server

**Dockerfile** (`backend/Dockerfile`):
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE $PORT
CMD gunicorn --bind 0.0.0.0:$PORT app:app
```

**Environment Variables**:
- `FLASK_ENV`: Environment (production)
- `SECRET_KEY`: JWT secret key
- `JWT_SECRET_KEY`: JWT signing key
- `PORT`: Exposed port (Railway assigns)
- `DATABASE_URL`: SQLite file path

**WSGI Server**: Gunicorn
- Production-grade Python WSGI server
- Handles concurrent requests
- Automatic worker management

### Database

**Type**: SQLite
**Location**: `/backend/app/data/app.db`
**Initialization**: Automatic via `db.create_all()`

**Schema Updates**:
```bash
# Development
docker exec -it backend-dev python scripts/init_db.py

# Production
# Database auto-creates on first run
```

### Deployment URLs

**Frontend**: `https://swiss-spc-frontend.railway.app`
**Backend**: `https://swiss-spc-backend.railway.app`

(URLs are examples; actual URLs assigned by Railway)

---

## Current Status

### Completed Features ✓

**Authentication System**:
- [x] JWT-based authentication
- [x] Login/logout functionality
- [x] Token refresh mechanism (proactive & reactive)
- [x] Role-based access control
- [x] Protected and admin routes
- [x] Password hashing with bcrypt

**User Management**:
- [x] User CRUD operations (admin only)
- [x] User list with filters
- [x] Create user form with validation
- [x] Edit user inline form
- [x] Delete user with confirmation
- [x] Self-deletion prevention

**Prompt Template System**:
- [x] Two-tier template architecture
- [x] Global templates (admin-managed)
- [x] User templates (user-specific copies)
- [x] Auto-sync mechanism
- [x] Template CRUD operations
- [x] Modal dialogs for template operations
- [x] Toast notifications

**Frontend**:
- [x] Responsive navigation (desktop & mobile)
- [x] Material-UI theming
- [x] Component organization (feature-based subdirectories)
- [x] Custom hooks for business logic
- [x] Service layer for API calls
- [x] Form validation
- [x] Error handling

**Backend**:
- [x] RESTful API endpoints
- [x] Input validation
- [x] Error handling with custom exceptions
- [x] Database models with relationships
- [x] Application factory pattern
- [x] CORS configuration

**Deployment**:
- [x] Docker containerization
- [x] Railway.app deployment
- [x] Environment configuration
- [x] Production-ready setup

### In Progress / TODO 📝

**Content**:
- [ ] Info page content (currently placeholder)
- [ ] Model list integration (currently hardcoded)

**Features**:
- [ ] File upload functionality (UI exists, logic pending)
- [ ] AI model integration
- [ ] Criteria generation logic
- [ ] PDF processing
- [ ] Document storage

**Security Enhancements**:
- [ ] Token blacklisting for logout
- [ ] Rate limiting
- [ ] CSRF protection
- [ ] Input sanitization

**UI/UX**:
- [ ] Loading skeletons
- [ ] Empty states
- [ ] Pagination for large lists
- [ ] Search/filter functionality

**Testing**:
- [ ] Unit tests
- [ ] Integration tests
- [ ] End-to-end tests

### Known Issues / Limitations

1. **Token Blacklisting**: Logout is client-side only; tokens remain valid until expiry
2. **Database**: Using SQLite; may need migration to PostgreSQL for production
3. **File Upload**: UI implemented but no backend logic yet
4. **Model List**: Hardcoded; needs integration with actual AI providers
5. **Error Recovery**: Limited retry logic for failed API calls

### Next Steps

1. **Implement AI Integration**:
   - Connect to OpenAI/Anthropic APIs
   - Implement model selection logic
   - Add API key validation

2. **Complete File Upload**:
   - Backend endpoint for file storage
   - PDF parsing and processing
   - File size and type validation

3. **Build Criteria Generation**:
   - Prompt construction from templates
   - AI model invocation
   - Response parsing and formatting

4. **Enhance Security**:
   - Implement token blacklisting
   - Add rate limiting
   - Set up HTTPS

5. **Add Testing**:
   - Write unit tests for critical functions
   - Integration tests for API endpoints
   - E2E tests for user flows

---

## Architecture Diagrams

### System Architecture

```
┌─────────────┐
│   Browser   │
└──────┬──────┘
       │
       │ HTTPS
       │
┌──────▼──────────────────────────────────────────┐
│              Railway.app                        │
│                                                  │
│  ┌─────────────────┐      ┌─────────────────┐  │
│  │   Frontend      │      │    Backend      │  │
│  │   (Nginx)       │◄────►│   (Gunicorn)    │  │
│  │                 │ HTTP │                 │  │
│  │  React + MUI    │      │  Flask + SQLite │  │
│  └─────────────────┘      └────────┬────────┘  │
│                                    │            │
│                                    │            │
│                           ┌────────▼────────┐   │
│                           │   SQLite DB     │   │
│                           │  (app/data/)    │   │
│                           └─────────────────┘   │
│                                                  │
└──────────────────────────────────────────────────┘
```

### Authentication Flow

```
┌──────┐                 ┌──────────┐                 ┌──────────┐
│Client│                 │ Frontend │                 │ Backend  │
└──┬───┘                 └────┬─────┘                 └────┬─────┘
   │                          │                            │
   │ 1. Enter credentials     │                            │
   ├─────────────────────────►│                            │
   │                          │ 2. POST /api/auth/login    │
   │                          ├───────────────────────────►│
   │                          │                            │
   │                          │    3. Validate & Generate  │
   │                          │       JWT tokens           │
   │                          │                            │
   │                          │ 4. Return tokens + user    │
   │                          │◄───────────────────────────┤
   │                          │                            │
   │   5. Store in Context    │                            │
   │     & Redirect           │                            │
   │◄─────────────────────────┤                            │
   │                          │                            │
   │ 6. Access protected page │                            │
   ├─────────────────────────►│                            │
   │                          │ 7. authFetch with token    │
   │                          ├───────────────────────────►│
   │                          │                            │
   │                          │ 8. Validate JWT            │
   │                          │                            │
   │                          │ 9. Return data             │
   │                          │◄───────────────────────────┤
   │                          │                            │
   │  10. Render page         │                            │
   │◄─────────────────────────┤                            │
   │                          │                            │
```

### Template Auto-Sync Flow

```
User Request: GET /api/prompt-templates
          │
          ▼
┌─────────────────────────────────────────────┐
│  1. Fetch all global templates              │
│     (PromptTemplate.get_all())              │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│  2. Fetch user's existing templates         │
│     (UserPromptTemplate.get_user_templates) │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│  3. Compare template IDs                    │
│     missing = global_ids - user_ids         │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
         ┌────────┴────────┐
         │  Missing any?   │
         └────┬──────┬─────┘
              │ Yes  │ No
              │      │
              ▼      ▼
    ┌──────────────┐  ┌─────────────────┐
    │ 4. Create    │  │ 5. Return       │
    │    copies    │  │    user's list  │
    │    for user  │  └─────────────────┘
    └──────┬───────┘
           │
           ▼
    ┌──────────────┐
    │ 5. Commit    │
    │    to DB     │
    └──────┬───────┘
           │
           ▼
    ┌──────────────┐
    │ 6. Return    │
    │    updated   │
    │    list      │
    └──────────────┘
```

---

## File Structure Reference

### Complete Frontend Structure
```
frontend/
├── src/
│   ├── components/
│   │   ├── admin/
│   │   │   ├── CreateUserCard.jsx
│   │   │   ├── EditUserCard.jsx
│   │   │   ├── GlobalTemplatesCard.jsx
│   │   │   └── UserListCard.jsx
│   │   ├── generatecriteria/
│   │   │   ├── ConfigurationCard.jsx
│   │   │   ├── CreateTemplateDialog.jsx
│   │   │   ├── DeleteTemplateDialog.jsx
│   │   │   ├── EditTemplateDialog.jsx
│   │   │   ├── FileUploader.jsx
│   │   │   └── TemplateManager.jsx
│   │   ├── AdminRoute.jsx
│   │   ├── Card.jsx
│   │   ├── Content.jsx
│   │   ├── Header.jsx
│   │   ├── Layout.jsx
│   │   ├── LoginForm.jsx
│   │   └── ProtectedRoute.jsx
│   ├── context/
│   │   └── AuthContext.jsx
│   ├── hooks/
│   │   ├── admin/
│   │   │   ├── useGlobalTemplates.js
│   │   │   └── useUsers.js
│   │   └── generatecriteria/
│   │       └── useTemplates.js
│   ├── pages/
│   │   ├── AdminDashboard.jsx
│   │   ├── Dashboard.jsx
│   │   ├── GenerateCriteria.jsx
│   │   ├── InfoPage.jsx
│   │   ├── LandingPage.jsx
│   │   └── LoginPage.jsx
│   ├── services/
│   │   ├── adminService.js
│   │   ├── modelService.js
│   │   └── templateService.js
│   ├── App.jsx
│   ├── config.js
│   ├── main.jsx
│   └── theme.js
├── public/
├── index.html
├── package.json
├── vite.config.js
└── Dockerfile
```

### Complete Backend Structure
```
backend/
├── app/
│   ├── models/
│   │   ├── __init__.py
│   │   ├── prompt_template.py
│   │   ├── user.py
│   │   └── user_prompt_template.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── api.py
│   │   ├── auth.py
│   │   └── users.py
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── auth_helpers.py
│   │   ├── decorators.py
│   │   ├── error_handlers.py
│   │   ├── exceptions.py
│   │   └── validators.py
│   ├── __init__.py
│   └── config.py
├── scripts/
│   └── init_db.py
├── requirements.txt
├── run.py
└── Dockerfile
```

---

## Conclusion

The Swiss SPC system has successfully completed the basic setup milestone with a fully functional authentication system, user management, and prompt template management. The application follows modern best practices with:

- **Clean Architecture**: Separation of concerns with services, hooks, and components
- **Security**: JWT-based authentication with token refresh, password hashing, role-based access
- **Scalability**: Modular design ready for feature expansion
- **User Experience**: Responsive design, loading states, error handling, toast notifications
- **Code Quality**: Consistent patterns, reusable components, type safety

The foundation is solid and ready for the next phase: implementing AI integration and criteria generation functionality.

---

**Document Version**: 1.0
**Last Updated**: March 4, 2026
**Author**: Development Team
**Status**: Complete - Ready for Next Milestone
