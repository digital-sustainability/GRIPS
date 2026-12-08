# User Guide

Complete guide for using the Super Fancy RAG System.

## Table of Contents

1. [Getting Started](#getting-started)
2. [Logging In](#logging-in)
3. [User Dashboard](#user-dashboard)
4. [Admin Dashboard](#admin-dashboard)
5. [Managing Users](#managing-users)
6. [Troubleshooting](#troubleshooting)
7. [FAQs](#faqs)

---

## Getting Started

### Accessing the Application

**Development:**
- Open your web browser
- Navigate to: http://localhost:5173

**Production:**
- Navigate to your deployed domain (e.g., https://yourdomain.com)

### First Time Setup

If you're an administrator setting up the system:

1. Access the application URL
2. Login with the default admin credentials
3. **Important:** Change the default admin password immediately
4. Create user accounts for your team
5. Distribute credentials securely

---

## Logging In

### Login Page

1. Navigate to the application URL
2. You'll see the landing page with two options:
   - **Go to Login** - Access the login page
   - **Learn More** - Learn about the system

3. Click "Go to Login"

### Enter Credentials

1. Enter your **username**
2. Enter your **password**
3. Click the "Login" button

**Test User Credentials:**

⚠️ **Note:** Passwords are configured in `backend/.env` file (not shared publicly).

Default usernames:
- **admin** (Administrator) - Password set in ADMIN_PASSWORD
- **user1** (Regular user) - Password set in USER1_PASSWORD
- **user2** (Regular user) - Password set in USER2_PASSWORD

Contact your system administrator for the actual passwords.

### Login Errors

**"Invalid username or password"**
- Check that you're typing correctly
- Passwords are case-sensitive
- Contact your administrator if you forgot your password

**"Account is deactivated"**
- Your account has been deactivated
- Contact your administrator to reactivate

**"Unable to connect to the server"**
- Check your internet connection
- Contact your administrator if the issue persists

### After Login

- **Regular users**: Redirected to User Dashboard
- **Administrators**: Redirected to User Dashboard (with Admin button)

---

## User Dashboard

### Overview

The User Dashboard is your home page after logging in.

**Sections:**

1. **Welcome Message**
   - Displays your username

2. **User Information**
   - Username
   - Email address
   - Role (User or Administrator)
   - Account Status (Active or Inactive)

3. **Quick Actions**
   - Placeholder for future RAG features
   - Document upload, queries, etc. (coming soon)

4. **Navigation Buttons**
   - **Admin Dashboard** (administrators only)
   - **Logout**

### Logging Out

1. Click the "Logout" button
2. You'll be redirected to the landing page
3. Your session will be cleared

**Note:** Your session will automatically expire after:
- 15 minutes of inactivity (access token expiry)
- 7 days (refresh token expiry)

---

## Admin Dashboard

### Accessing Admin Dashboard

**Only available to administrators.**

From the User Dashboard:
1. Click the "Admin Dashboard" button
2. You'll be taken to the Admin Dashboard

**If you don't see the button:**
- You're not an administrator
- Contact your administrator for elevated access

### Admin Dashboard Overview

The Admin Dashboard allows you to manage all users in the system.

**Main Sections:**

1. **User List** - View all users
2. **Edit User** - Modify user details
3. **Create User** - Add new users

---

## Managing Users

### Viewing Users

**User List Table:**

| Column | Description |
|--------|-------------|
| ID | Unique user identifier |
| Username | User's login name |
| Email | User's email address |
| Admin | Badge showing if user is admin |
| Active | Badge showing if account is active |
| Actions | Edit and Delete buttons |

**Filtering:**

- Click "Refresh" to reload the user list
- All users are displayed by default

### Creating a User

1. Scroll to the "Create User" section
2. Fill in the required fields:
   - **Username** - Unique login name
   - **Email** - User's email address
   - **Password** - Initial password

3. Optional settings:
   - **Admin** - Toggle ON to make user an administrator
   - **Active** - Toggle OFF to create inactive account

4. Click "Create User"

**Username Requirements:**
- 3-50 characters
- Only letters, numbers, and underscores
- Must be unique

**Email Requirements:**
- Valid email format (user@domain.com)
- Must be unique

**Password Requirements:**
- At least 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one number
- At least one special character (!@#$%^&*(),.?":{}|<>)

**Example Strong Password:** `MySecure Pass123!`

### Editing a User

1. In the User List, find the user you want to edit
2. Click the "Edit" button in the Actions column
3. The Edit User form will appear above the Create User section

**Editable Fields:**
- Username
- Email
- New Password (leave blank to keep current password)
- Admin status
- Active status

4. Make your changes
5. Click "Save Changes"

**Notes:**
- The edited user row will be highlighted in the list
- If you edit the password, only enter a new password if you want to change it
- Leaving password blank keeps the existing password

**Cancel Editing:**
- Click "Cancel" in the Edit User section header

### Deleting a User

1. In the User List, find the user you want to delete
2. Click the "Delete" button in the Actions column
3. A confirmation dialog will appear: "Delete user \"username\"? This cannot be undone."
4. Click "OK" to confirm, or "Cancel" to abort

**Important:**
- ⚠️ Deletion is permanent and cannot be undone
- You cannot delete your own account (safety feature)
- Deleted users' data is permanently removed
- Consider deactivating users instead of deleting them

### Deactivating vs. Deleting

**Deactivate** (Recommended):
- User cannot log in
- User data is preserved
- Can be reactivated later
- No data loss

**Delete** (Permanent):
- User is permanently removed
- All user data is deleted
- Cannot be undone
- Should only be used for test accounts or by mistake

**How to Deactivate:**
1. Click "Edit" for the user
2. Toggle "Active" to OFF
3. Click "Save Changes"

---

## Session Management

### Automatic Token Refresh

The application automatically handles authentication in the background:

- Your access token expires after 15 minutes
- The system automatically refreshes it before expiry
- You won't notice any interruption
- This happens transparently while you're using the app

### Session Expiry

Your session will end if:
- You click "Logout"
- You're inactive for more than 7 days
- You clear your browser's local storage

**What happens when session expires:**
- You'll be automatically redirected to the login page
- Any unsaved work will be lost
- Simply log in again to continue

### Multiple Tabs

You can open multiple tabs/windows:
- Login state is shared across all tabs
- If you logout in one tab, you'll be logged out in all tabs
- Token refresh happens globally

---

## Troubleshooting

### Can't Log In

**Check:**
1. Username and password are correct (case-sensitive)
2. Account is active (ask administrator)
3. Internet connection is working
4. Browser is supported (Chrome, Firefox, Safari, Edge)

**Try:**
- Clear browser cache and cookies
- Try a different browser
- Contact your administrator

### "Admin privileges required" Error

**Cause:** You tried to access an admin-only feature

**Solution:**
- You need administrator privileges
- Contact your administrator to upgrade your account
- Navigate back to User Dashboard

### User Creation Fails

**Common Errors:**

**"Username already exists"**
- Choose a different username
- Usernames must be unique

**"Email already exists"**
- Use a different email address
- Each user must have a unique email

**"Password must contain..."**
- Your password doesn't meet security requirements
- See Password Requirements section above

**"Missing required fields"**
- Fill in all required fields (username, email, password)

### Page Won't Load

**Try:**
1. Refresh the page (F5 or Ctrl+R)
2. Check your internet connection
3. Check if the server is running (contact administrator)
4. Clear browser cache
5. Try a different browser

### "Unable to connect to the server"

**Causes:**
- Internet connection lost
- Server is down
- Firewall blocking connection

**Solutions:**
- Check internet connection
- Contact your administrator
- Try again in a few minutes

---

## FAQs

### General Questions

**Q: How do I change my password?**
A: Currently, only administrators can change passwords. Contact your administrator to update your password.

**Q: How do I reset a forgotten password?**
A: Password reset functionality is not yet implemented. Contact your administrator to reset your password.

**Q: Can I change my email address?**
A: Only administrators can update email addresses. Contact your administrator.

**Q: Can I delete my own account?**
A: No, only administrators can delete accounts. Contact your administrator if you want your account removed.

### Administrator Questions

**Q: How many users can I create?**
A: There's no hard limit, but performance may vary with very large numbers of users.

**Q: Can I bulk import users?**
A: Bulk import is not yet implemented. Users must be created individually.

**Q: Can I recover a deleted user?**
A: No, deletion is permanent. Consider deactivating users instead.

**Q: How do I make someone an administrator?**
A: Edit the user and toggle the "Admin" switch to ON, then save.

**Q: Can there be multiple administrators?**
A: Yes, you can have as many administrators as needed.

**Q: What happens if I deactivate the last admin?**
A: You won't be able to deactivate yourself. Always ensure at least one active admin exists.

### Security Questions

**Q: How long do passwords need to be?**
A: Minimum 8 characters with complexity requirements (see Creating a User section).

**Q: How often should I change passwords?**
A: Follow your organization's password policy. Generally, every 90 days is recommended.

**Q: Can I see user passwords?**
A: No, passwords are encrypted and cannot be viewed by anyone, including administrators.

**Q: What happens if someone forgets their password?**
A: An administrator must set a new password for them.

**Q: Is my session secure?**
A: Yes, the application uses JWT tokens with expiration. For maximum security, always use HTTPS in production.

**Q: What browsers are supported?**
A: Modern browsers: Chrome, Firefox, Safari, Edge (latest versions).

### Technical Questions

**Q: Where is my data stored?**
A: Data is stored in a SQLite database on the server. Contact your administrator for backup information.

**Q: Can I use the application offline?**
A: No, an internet connection is required to use the application.

**Q: Is there a mobile app?**
A: No, but the web application is responsive and works on mobile browsers.

**Q: Can I access the API directly?**
A: Yes, if you're a developer. See [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) for details.

---

## Keyboard Shortcuts

**Login Page:**
- `Enter` - Submit login form

**Dashboard:**
- No keyboard shortcuts currently implemented

**Admin Dashboard:**
- `Escape` - Cancel editing (when Edit User form is open)

---

## Best Practices

### For All Users

1. **Use strong passwords**
   - Mix of uppercase, lowercase, numbers, symbols
   - Avoid dictionary words
   - Don't reuse passwords from other sites

2. **Log out when done**
   - Especially on shared computers
   - Prevents unauthorized access

3. **Don't share credentials**
   - Each person should have their own account
   - Never share passwords via email or chat

4. **Report suspicious activity**
   - Contact administrator if you notice:
     - Unexpected password changes
     - Login from unknown locations
     - Unauthorized account changes

### For Administrators

1. **Regular audits**
   - Review user list monthly
   - Deactivate unused accounts
   - Remove test accounts

2. **Strong password policy**
   - Enforce password changes every 90 days
   - Require strong passwords
   - Don't use predictable passwords

3. **Principle of least privilege**
   - Only give admin access when necessary
   - Most users should be regular users
   - Review admin access regularly

4. **Backup regularly**
   - Ensure automated backups are running
   - Test backup restoration periodically
   - Store backups securely

5. **Monitor activity**
   - Review logs for suspicious activity
   - Check for failed login attempts
   - Monitor user creation/deletion

---

## Getting Help

### Self-Service

1. Check this User Guide
2. Review [README.md](./README.md)
3. Check [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) (technical users)

### Contact Support

If you can't resolve an issue:

**Regular Users:**
- Contact your administrator

**Administrators:**
- Check server logs
- Review [DEPLOYMENT.md](./DEPLOYMENT.md)
- Create an issue on GitHub
- Contact the development team

---

## Glossary

**Access Token**: Short-lived token (15 min) used to authenticate API requests

**Active**: User account status - active users can log in

**Admin/Administrator**: User with elevated privileges to manage other users

**Dashboard**: Main page after logging in

**Deactivate**: Temporarily disable a user account without deleting it

**JWT**: JSON Web Token - secure way to transmit authentication information

**Refresh Token**: Long-lived token (7 days) used to get new access tokens

**Role**: User's permission level (Admin or User)

**Session**: Period of authenticated activity between login and logout

**Token**: Digital credential used for authentication

---

## Appendix

### Supported Browsers

| Browser | Minimum Version |
|---------|----------------|
| Google Chrome | 90+ |
| Mozilla Firefox | 88+ |
| Safari | 14+ |
| Microsoft Edge | 90+ |

### Screen Resolution

- Minimum: 1024x768
- Recommended: 1920x1080 or higher
- Mobile: Responsive design supports all screen sizes

### System Requirements

**Client Side:**
- Modern web browser (see above)
- Internet connection
- JavaScript enabled

**No installation required** - it's a web application!

---

**Last Updated:** 2026-02-27
**Version:** 1.0.0

For technical documentation, see:
- [README.md](./README.md) - Project overview
- [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) - API reference
- [DEPLOYMENT.md](./DEPLOYMENT.md) - Deployment guide
