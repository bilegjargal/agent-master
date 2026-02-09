# Technical Specification: User Authentication System

## Feature Overview
A secure backend authentication system that allows users to register accounts and log in, returning a time-limited JWT token for authenticated sessions. The system enforces password complexity, validates email format, and implements rate limiting against brute-force attacks.

## User-Facing Behavior

### API Endpoints & Responses

**POST /api/auth/register**
- **Request Body:**
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!"
}
```
- **Success Response (201 Created):**
```json
{
  "message": "Registration successful",
  "userId": "507f1f77bcf86cd799439011"
}
```
- **Error Responses:**
  - `400 Bad Request`: Invalid email format, weak password, or email already exists
  - `500 Internal Server Error`: Server/database error

**POST /api/auth/login**
- **Request Body:**
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!"
}
```
- **Success Response (200 OK):**
```json
{
  "message": "Login successful",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "expiresIn": 86400
}
```
- **Error Responses:**
  - `401 Unauthorized`: Invalid email or password
  - `429 Too Many Requests`: Rate limit exceeded (5 attempts/minute)
  - `400 Bad Request`: Missing required fields

## Technical Requirements

### Data Structures

**User Schema (MongoDB example):**
```javascript
{
  _id: ObjectId,
  email: {
    type: String,
    required: true,
    unique: true,
    lowercase: true,
    trim: true
  },
  passwordHash: {
    type: String,
    required: true
  },
  createdAt: {
    type: Date,
    default: Date.now
  },
  lastLoginAt: Date,
  failedLoginAttempts: {
    count: { type: Number, default: 0 },
    lastAttempt: Date
  }
}
```

**Rate Limit Store (Redis example):**
```javascript
Key: "rate_limit:login:<IP_ADDRESS>"
Value: {
  attempts: Number,
  firstAttempt: Timestamp,
  blockedUntil: Timestamp (optional)
}
```

### Functions/Endpoints

1. **Registration Handler (`/api/auth/register`)**
   - Validates email format (RFC 5322 compliant regex)
   - Validates password: ≥8 chars, ≥1 number, ≥1 special character (!@#$%^&*)
   - Checks for existing email (case-insensitive)
   - Hashes password using bcrypt (cost factor: 12)
   - Creates user record in database

2. **Login Handler (`/api/auth/login`)**
   - Validates required fields
   - Checks rate limit by IP address
   - Finds user by email (case-insensitive)
   - Compares password using bcrypt.compare()
   - Updates `lastLoginAt` and resets `failedLoginAttempts` on success
   - Increments `failedLoginAttempts` on failure
   - Generates JWT with 24-hour expiration

3. **Token Generation**
   - Algorithm: HS256
   - Payload: `{ userId: string, email: string, iat: number, exp: number }`
   - Secret: Environment variable `JWT_SECRET` (min 32 chars)

### External Dependencies
- **Runtime:** Node.js 18+
- **Security:** bcryptjs (^2.4.3), jsonwebtoken (^9.0.0)
- **Validation:** validator (^13.9.0) for email validation
- **Rate Limiting:** express-rate-limit (^7.1.5) or custom Redis implementation
- **Database:** MongoDB with Mongoose ORM (or equivalent for other DBs)

## Success Criteria (testable)

- [ ] **Registration:** POST to `/api/auth/register` with valid email/password returns 201 status and user ID
- [ ] **Password Hashing:** Stored password hash differs from plaintext and verifies with bcrypt
- [ ] **Login Success:** Valid credentials return 200 status with JWT token containing userId and email
- [ ] **Token Expiry:** JWT token becomes invalid exactly 24 hours after issuance
- [ ] **Rate Limiting:** 6th login attempt within 60 seconds from same IP returns 429 status
- [ ] **Email Uniqueness:** Registration with duplicate email returns 400 error
- [ ] **Password Complexity:** Password "password123" returns 400 error with specific message

## Edge Cases & Error Handling

- **Invalid Email Format:** "not-an-email" → `400` with message: "Invalid email format"
- **Weak Password:** "short" → `400` with message: "Password must be at least 8 characters with 1 number and 1 special character"
- **Missing Fields:** `{}` → `400` with message: "Email and password are required"
- **Case-Insensitive Email:** "USER@EXAMPLE.COM" matches "user@example.com"
- **Leading/Trailing Spaces:** " user@example.com " → trimmed to "user@example.com"
- **Database Unavailable:** → `500` with generic message: "Registration temporarily unavailable"
- **Concurrent Registration:** Database unique constraint prevents duplicate emails
- **JWT Secret Missing:** Application fails to start with clear error message
- **Very Long Password:** >1024 characters → `400` with message: "Password too long"
- **Unicode/Emoji in Password:** Allowed if meets complexity requirements

## Out of Scope

- **Password Reset:** "Forgot password" functionality
- **Email Verification:** Sending confirmation emails or requiring verified emails
- **Social Login:** OAuth with Google, Facebook, etc.
- **Multi-Factor Authentication:** 2FA, SMS codes, authenticator apps
- **Session Management:** Token refresh, logout endpoints, token blacklisting
- **User Profile:** Name, avatar, or other user data beyond email
- **Frontend Implementation:** UI components, form validation, routing
- **Password Change:** Allowing users to change their password after login
- **Account Deletion:** User account removal functionality
- **Admin Features:** Viewing or managing user accounts
- **CAPTCHA:** Bot prevention beyond rate limiting