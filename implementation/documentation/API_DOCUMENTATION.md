# API Documentation

Complete API reference for the Super Fancy RAG System Backend.

**Base URL**
- Development: `http://localhost:5002/api`
- Production: `http://yourdomain.com/api`

**Authentication**
- Most endpoints require JWT authentication
- Include access token in Authorization header: `Authorization: Bearer <token>`

**Response Format**
All API responses follow a consistent format:

```json
{
  "status": "success|error",
  "message": "Description of the result",
  "data": { ... }
}
```

---

## Authentication Endpoints

### POST /api/auth/login

Authenticate a user and receive JWT tokens.

**Request Body:**
```json
{
  "username": "admin",
  "password": "your_admin_password"
}
```

*Note: Actual passwords are configured in `backend/.env` (not committed to git).*

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "Login successful",
  "data": {
    "user": {
      "id": 1,
      "username": "admin",
      "email": "admin@ragapp.com",
      "is_admin": true,
      "is_active": true
    },
    "access_token": "eyJhbGc...",
    "refresh_token": "eyJhbGc..."
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 400 | Username and password are required | Missing credentials |
| 401 | Invalid username or password | Wrong credentials |
| 401 | Account is deactivated | User account inactive |

**Token Expiration:**
- Access Token: 15 minutes (900 seconds)
- Refresh Token: 7 days (604800 seconds)

---

### POST /api/auth/refresh

Get a new access token using a refresh token.

**Headers:**
```
Authorization: Bearer <refresh_token>
```

**Response (200 OK):**
```json
{
  "status": "success",
  "data": {
    "access_token": "eyJhbGc..."
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 401 | Missing Authorization Header | No token provided |
| 401 | Token has expired | Refresh token expired |
| 404 | User not found | User was deleted |
| 401 | Account is deactivated | User account inactive |

---

### GET /api/auth/me

Get current authenticated user's information.

**Headers:**
```
Authorization: Bearer <access_token>
```

**Response (200 OK):**
```json
{
  "status": "success",
  "data": {
    "user": {
      "id": 1,
      "username": "admin",
      "email": "admin@ragapp.com",
      "is_admin": true,
      "is_active": true,
      "created_at": "2026-02-27T14:43:12.807979",
      "updated_at": "2026-02-27T14:43:12.807982"
    }
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 401 | Missing Authorization Header | No token provided |
| 401 | Token has expired | Access token expired |
| 404 | User not found | User was deleted |

---

### POST /api/auth/logout

Logout endpoint (primarily for consistency, as JWT logout is client-side).

**Headers:**
```
Authorization: Bearer <access_token>
```

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "Logout successful. Please remove tokens from client storage."
}
```

**Client-Side Action Required:**
After calling this endpoint, remove tokens from localStorage:
```javascript
localStorage.removeItem('access_token');
localStorage.removeItem('refresh_token');
localStorage.removeItem('user');
```

---

## User Management Endpoints (Admin Only)

All user management endpoints require admin privileges.

### GET /api/users

List all users in the system.

**Headers:**
```
Authorization: Bearer <access_token>
```

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| active_only | boolean | false | Filter to active users only |
| admin_only | boolean | false | Filter to admin users only |

**Example:**
```
GET /api/users?active_only=true
```

**Response (200 OK):**
```json
{
  "status": "success",
  "data": {
    "users": [
      {
        "id": 1,
        "username": "admin",
        "email": "admin@ragapp.com",
        "is_admin": true,
        "is_active": true,
        "created_at": "2026-02-27T14:43:12.807979",
        "updated_at": "2026-02-27T14:43:12.807982"
      },
      ...
    ],
    "count": 3
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 401 | Missing Authorization Header | No token provided |
| 403 | Admin privileges required | Non-admin user |

---

### GET /api/users/:id

Get a specific user by ID.

**Headers:**
```
Authorization: Bearer <access_token>
```

**Path Parameters:**
- `id` (integer) - User ID

**Example:**
```
GET /api/users/2
```

**Response (200 OK):**
```json
{
  "status": "success",
  "data": {
    "user": {
      "id": 2,
      "username": "user1",
      "email": "user1@ragapp.com",
      "is_admin": false,
      "is_active": true,
      "created_at": "2026-02-27T14:43:12.807982",
      "updated_at": "2026-02-27T14:43:12.807982"
    }
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 401 | Missing Authorization Header | No token provided |
| 403 | Admin privileges required | Non-admin user |
| 404 | User with ID X not found | User doesn't exist |

---

### POST /api/users

Create a new user.

**Headers:**
```
Authorization: Bearer <access_token>
Content-Type: application/json
```

**Request Body:**
```json
{
  "username": "newuser",
  "email": "newuser@example.com",
  "password": "SecurePassword123!",
  "is_admin": false,
  "is_active": true
}
```

**Field Validation:**

| Field | Required | Validation |
|-------|----------|------------|
| username | Yes | 3-50 characters, alphanumeric + underscore |
| email | Yes | Valid email format |
| password | Yes | 8+ chars, uppercase, lowercase, digit, special char |
| is_admin | No | Boolean (default: false) |
| is_active | No | Boolean (default: true) |

**Response (201 Created):**
```json
{
  "status": "success",
  "message": "User created successfully",
  "data": {
    "user": {
      "id": 4,
      "username": "newuser",
      "email": "newuser@example.com",
      "is_admin": false,
      "is_active": true,
      "created_at": "2026-02-27T15:27:32.563436",
      "updated_at": "2026-02-27T15:27:32.563438"
    }
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 400 | Missing required fields: email, password | Missing fields |
| 400 | Username must be at least 3 characters long | Invalid username |
| 400 | Invalid email format | Invalid email |
| 400 | Password must contain at least one uppercase letter | Weak password |
| 401 | Missing Authorization Header | No token provided |
| 403 | Admin privileges required | Non-admin user |
| 409 | Username "X" already exists | Duplicate username |
| 409 | Email "X" already exists | Duplicate email |

---

### PUT /api/users/:id

Update an existing user.

**Headers:**
```
Authorization: Bearer <access_token>
Content-Type: application/json
```

**Path Parameters:**
- `id` (integer) - User ID

**Request Body** (all fields optional):
```json
{
  "username": "updatedusername",
  "email": "updated@example.com",
  "password": "NewPassword123!",
  "is_admin": true,
  "is_active": false
}
```

**Example:**
```
PUT /api/users/2
```

**Note:** If password is omitted, the existing password remains unchanged.

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "User updated successfully",
  "data": {
    "user": {
      "id": 2,
      "username": "updatedusername",
      "email": "updated@example.com",
      "is_admin": true,
      "is_active": false,
      "created_at": "2026-02-27T14:43:12.807982",
      "updated_at": "2026-02-27T15:30:45.123456"
    }
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 400 | No data provided | Empty request body |
| 400 | Username must be at least 3 characters long | Invalid username |
| 400 | Invalid email format | Invalid email |
| 401 | Missing Authorization Header | No token provided |
| 403 | Admin privileges required | Non-admin user |
| 404 | User with ID X not found | User doesn't exist |
| 409 | Username "X" already exists | Duplicate username |
| 409 | Email "X" already exists | Duplicate email |

---

### DELETE /api/users/:id

Delete a user.

**Headers:**
```
Authorization: Bearer <access_token>
```

**Path Parameters:**
- `id` (integer) - User ID

**Example:**
```
DELETE /api/users/4
```

**Safety Features:**
- Admins cannot delete their own account
- This is a hard delete (user is permanently removed)

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "User \"username\" deleted successfully"
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 400 | Cannot delete your own account | Self-deletion attempt |
| 401 | Missing Authorization Header | No token provided |
| 403 | Admin privileges required | Non-admin user |
| 404 | User with ID X not found | User doesn't exist |

---

## Utility Endpoints

### GET /api/

Get API information.

**Response (200 OK):**
```json
{
  "message": "Super Fancy RAG System API",
  "version": "1.0.0",
  "endpoints": {
    "/api/ping": "Ping endpoint",
    "/api/health": "Health check endpoint",
    "/api/auth/login": "Login with username/password",
    "/api/auth/refresh": "Refresh access token",
    "/api/auth/me": "Get current user info",
    "/api/protected": "Protected endpoint (requires authentication)",
    "/api/admin": "Admin-only endpoint",
    "/api/users": "User management endpoints (admin only)",
    "/api/users/:id": "Get/Update/Delete specific user (admin only)"
  }
}
```

---

### GET /api/ping

Basic ping endpoint for health checks.

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "pong",
  "timestamp": "2026-02-27T20:13:14.620252"
}
```

---

### GET /api/health

Detailed health check endpoint.

**Response (200 OK):**
```json
{
  "status": "healthy",
  "service": "Super Fancy RAG System Backend",
  "timestamp": "2026-02-27T20:13:14.620252"
}
```

---

### GET /api/protected

Example protected endpoint (requires authentication).

**Headers:**
```
Authorization: Bearer <access_token>
```

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "Access granted to protected resource",
  "data": {
    "user_id": 1,
    "username": "admin",
    "is_admin": true,
    "email": "admin@ragapp.com"
  }
}
```

---

### GET /api/admin

Example admin-only endpoint.

**Headers:**
```
Authorization: Bearer <access_token>
```

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "Access granted to admin resource",
  "data": {
    "admin_username": "admin",
    "admin_email": "admin@ragapp.com"
  }
}
```

**Error Responses:**

| Status Code | Message | Description |
|-------------|---------|-------------|
| 401 | Missing Authorization Header | No token provided |
| 403 | Admin privileges required | Non-admin user |

---

## Error Handling

### Standard Error Response Format

```json
{
  "status": "error",
  "message": "Description of what went wrong"
}
```

### Common HTTP Status Codes

| Code | Meaning | When It's Used |
|------|---------|----------------|
| 200 | OK | Successful GET, PUT, DELETE |
| 201 | Created | Successful POST (resource created) |
| 400 | Bad Request | Validation error, missing required fields |
| 401 | Unauthorized | Missing or invalid authentication |
| 403 | Forbidden | Insufficient privileges |
| 404 | Not Found | Resource doesn't exist |
| 409 | Conflict | Duplicate resource (username, email) |
| 500 | Internal Server Error | Unexpected server error |

---

## Authentication Flow

### Initial Login

1. **Client sends credentials**
   ```
   POST /api/auth/login
   Body: { username, password }
   ```

2. **Server validates and responds**
   ```json
   {
     "access_token": "...",
     "refresh_token": "...",
     "user": {...}
   }
   ```

3. **Client stores tokens**
   ```javascript
   localStorage.setItem('access_token', access_token);
   localStorage.setItem('refresh_token', refresh_token);
   localStorage.setItem('user', JSON.stringify(user));
   ```

### Making Authenticated Requests

1. **Include access token in header**
   ```
   Authorization: Bearer <access_token>
   ```

2. **If 401 response, refresh token**
   ```
   POST /api/auth/refresh
   Authorization: Bearer <refresh_token>
   ```

3. **Retry original request with new token**

### Logout

1. **Call logout endpoint** (optional)
   ```
   POST /api/auth/logout
   ```

2. **Remove tokens from storage**
   ```javascript
   localStorage.clear();
   ```

---

## Rate Limiting

Currently not implemented. Recommended for production:
- 5 login attempts per minute per IP
- 100 API requests per minute per user
- 1000 requests per hour per IP

---

## CORS Configuration

**Development:**
- Allowed origins: `http://localhost:5173`, `http://localhost:3000`

**Production:**
- Configure CORS_ORIGINS environment variable with your domain(s)

---

## Examples

### cURL Examples

**Login:**
```bash
curl -X POST http://localhost:5002/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"your_admin_password"}'
```

**Get Current User:**
```bash
curl http://localhost:5002/api/auth/me \
  -H "Authorization: Bearer <access_token>"
```

**Create User:**
```bash
curl -X POST http://localhost:5002/api/users \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "username":"newuser",
    "email":"new@example.com",
    "password":"SecurePass123!",
    "is_admin":false
  }'
```

### JavaScript Fetch Examples

**Login:**
```javascript
const response = await fetch('http://localhost:5002/api/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    username: 'admin',
    password: 'your_admin_password'  // From backend/.env
  })
});

const data = await response.json();
console.log(data.data.access_token);
```

**Authenticated Request:**
```javascript
const token = localStorage.getItem('access_token');

const response = await fetch('http://localhost:5002/api/users', {
  headers: {
    'Authorization': `Bearer ${token}`
  }
});

const data = await response.json();
console.log(data.data.users);
```

---

## Validation Rules

### Username
- Minimum length: 3 characters
- Maximum length: 50 characters
- Allowed characters: alphanumeric and underscore (a-z, A-Z, 0-9, _)
- Must be unique

### Email
- Must be valid email format: `user@domain.tld`
- Must be unique

### Password
- Minimum length: 8 characters
- Must contain at least one uppercase letter (A-Z)
- Must contain at least one lowercase letter (a-z)
- Must contain at least one digit (0-9)
- Must contain at least one special character (!@#$%^&*(),.?":{}|<>)

---

## Security Best Practices

### For API Consumers

1. **Store tokens securely**
   - Use localStorage or sessionStorage
   - Consider httpOnly cookies for production

2. **Always use HTTPS in production**

3. **Implement token refresh logic**
   - Check token expiry before requests
   - Refresh proactively to avoid failed requests

4. **Handle errors gracefully**
   - Show user-friendly error messages
   - Log out user on persistent 401 errors

5. **Never log tokens**
   - Avoid console.log() with tokens in production

### For API Developers

1. **Use environment variables for secrets**
2. **Implement rate limiting**
3. **Add request logging**
4. **Monitor for suspicious activity**
5. **Keep dependencies updated**
6. **Use prepared statements (ORM handles this)**
7. **Validate all input**
8. **Sanitize output**

---

## Changelog

### Version 1.0.0 (Current)

**Features:**
- JWT authentication with refresh tokens
- User CRUD operations (admin only)
- Role-based access control
- Input validation
- Error handling
- Health check endpoints

**Security:**
- Bcrypt password hashing
- JWT token expiration
- Admin privilege checks
- Input validation

---

## Support

For issues or questions:
- Check the main [README.md](./README.md)
- Review phase documentation in `documentation/`
- Create an issue on GitHub
- Contact the development team
