# BreatheWise — Iteration 1, Phase 1A: Experience, Privacy, and API Contracts

> **SUPERSEDED / REFERENCE ONLY**  
> **Status**: Superseded by Phase 1A.1. The details and prototype structures in this document are retained for historical reference only and do not constitute active implementation authority. Unreviewed numerical security settings or preview architectures herein are non-binding.
>
> **Revised Foundation Delivery Sequence**:
> - **1A.1**: Dedicated Login UI (Current)
> - **1A.2**: Registration and Recovery UI
> - **1A.3**: Household Onboarding
> - **1A.4**: Household Administrator Dashboard
> - **1A.5**: Adult Member Dashboard
>
> **Confirmed Core Principles Preserved**:
> - Adults have individual accounts.
> - Children are managed profiles without login credentials.
> - Account recovery initially uses recovery codes; email delivery added later.
> - Household administration does not automatically grant access to adult members' private information.
> - Guardianship and household administration are separate, explicit concepts.

---

## A. Scope and Boundaries

### 1. Purpose of Phase 1A
Phase 1A establishes the shared structural, cryptographic, privacy, and user experience contracts for BreatheWise prior to database persistence and business feature logic. It provides:
- Coherent visual foundations (design tokens, layout primitives, and accessible component building blocks).
- Authoritative user onboarding and lifecycle flows.
- An explicit actor-by-resource privacy and authorization matrix.
- Rigorous data contracts (schemas, constraints, and lifecycle definitions for users, sessions, recovery codes, households, memberships, child profiles, and privacy preferences).
- Stable `/api/v1` operation contracts with explicit request/response schemas, error structures, and concurrency semantics.
- Security architecture for session management, cookie policies, CSRF mitigation, and atomic single-use recovery codes.
- An isolated frontend preview prototype showcasing key flows using synthetic fixture data.

### 2. Scope Boundaries
- **Delivered in Phase 1A**:
  - Conceptual architecture and API specifications.
  - UI design tokens, responsive typography, and foundational React components.
  - Interactive, client-side visual preview environments for login, registration, recovery, household onboarding, and dashboard layouts.
  - Security, authorization, and data privacy models.
- **Explicitly Deferred to Later Phases**:
  - **Phase 1B**: Executable backend models, Alembic database migrations, real password hashing (Argon2id), session cookie management, and live authentication endpoints.
  - **Phase 1C**: Household persistence, member invitation delivery/acceptance, and child profile CRUD.
  - **Iteration 2+ (Domain Features)**:
    - **F01**: Family Day Planner, activity scheduling, routine coordination, and replanning proposals.
    - **F02**: Sustainable Journeys, eco-routing evaluations, ride-share invitations, and emissions impact tracking.
    - **F06**: Home Air Action Plan, dwelling profile analysis, and evidence-grounded indoor air recommendations.

---

## B. User Flows

### 1. Adult Registration & Initial Household Setup
1. **Initiation**: Unauthenticated adult visitor visits `/register`.
2. **Account Creation Form**: Enters private email address, password (minimum complexity: 10 characters), and chosen display name.
3. **Account Generation & Recovery Key Issuance**:
   - Backend creates `User` record (unverified email status).
   - Backend generates an initial cryptographic set of 10 single-use recovery codes (alphanumeric, high-entropy). Only Argon2id hashes are stored in the database.
4. **Mandatory Recovery Code Presentation**:
   - The user is displayed the 10 plain recovery codes exactly once with explicit guidance to save them in a secure password manager or offline location.
   - The user must acknowledge: *"I have saved these recovery codes in a safe place. I understand that without them and my password, my account cannot be recovered."*
5. **Session Establishment**: Server issues a secure, HttpOnly session cookie.
6. **Household Decision Gate**:
   - The user has an active authenticated account but no household membership.
   - User is presented with two explicit choices: **Create a New Household** or **Join an Existing Household via Code**.
   - If user chooses **Create Household**: Enters household name (e.g., "The Miller Home") and regional time zone; user becomes `administrator`.
   - If user chooses **Join Household**: Enters an active, valid invitation token/code; user becomes `member` upon acceptance.
   - If user opts to skip/defer: The user enters the dashboard in an unattached "Personal" mode with prompt banners to establish or join a household.
7. **Destination**: Redirected to `/dashboard` with active household context resolved.

### 2. Existing Adult Login
1. **Initiation**: Adult user navigates to `/login`.
2. **Credential Submission**: Submits email and password.
3. **Validation & Rate Limiting**: Server checks IP and account rate limits, verifies password hash, and rotates session ID.
4. **Session & Membership Resolution**:
   - Backend fetches the user's active memberships.
   - If user belongs to exactly one household: Default active household context is selected.
   - If user belongs to multiple households: Resolves to the last active household or prompts the user to select their active household workspace.
   - If user belongs to zero households: Redirected to onboarding choice (`/onboarding/household`).
5. **Destination**: `/dashboard` displaying household context, pending invitations, and quick actions.

### 3. Account Recovery via Single-Use Recovery Code
1. **Initiation**: User cannot log in and navigates to `/recover`.
2. **Submission**: Submits registered email address, an unused recovery code, and a new password.
3. **Atomic Verification**:
   - Backend retrieves active recovery code hashes for the user.
   - Matches candidate recovery code against unconsumed code hashes using constant-time comparison.
   - If match found: The code is atomically marked consumed (`used_at = now()`).
   - The user's password hash is updated to the new password.
   - **Session Revocation**: All existing active sessions for that user across all devices are immediately revoked (`revoked_at = now()`).
4. **Notification**: The remaining count of unused recovery codes is reported in the response. If remaining unused codes are fewer than 3, the user is warned to regenerate a fresh set.
5. **Destination**: User is redirected to `/login` with a success notice: *"Account recovered and existing sessions revoked. Please log in with your new password."*

### 4. Household Creation
1. **Context**: Authenticated adult with or without prior households.
2. **Action**: User submits household creation payload: `name` (e.g., "Greenwood Residence") and `timezone` (e.g., "Asia/Kolkata").
3. **Persistence & Authorization**:
   - `Household` record created.
   - `Membership` created with `user_id`, `role = 'administrator'`, `status = 'active'`.
4. **Result**: Immediate switch of active context to the newly created household.

### 5. Household Invitation Creation & Acceptance
1. **Invitation Generation (Admin Only)**:
   - Household Administrator submits an invitation request specifying an optional target email or recipient label.
   - Backend generates an opaque, cryptographically random invitation token (32 bytes url-safe). Only the SHA-256 hash of the token is persisted, with an explicit expiration (default: 7 days).
   - An invitation link/code is returned to the administrator to share securely.
2. **Invitation Acceptance**:
   - Prospective adult member logs in or registers.
   - Enters the invitation code at `/household/join?code=...`.
   - Preview shows household name and inviting administrator's display name.
   - **Explicit Acceptance**: The authenticated user clicks *"Accept and Join Household"*. Possession of the token alone does not create membership.
   - Backend checks validity, status (`pending`), and expiration.
   - Upon acceptance: `Membership` is created (`status = 'active'`, `role = 'member'`), and the invitation status is transitioned to `accepted`. Duplicate acceptance is prevented atomically.

### 6. Child Profile Management by Designated Guardian
1. **Child Account Model**: Children do not have login credentials, passwords, or independent accounts. They exist as managed `ChildProfile` records under a `Household`.
2. **Creation**:
   - Only a designated adult guardian (or household admin creating the profile) can create a child profile.
   - Required information is strictly minimized: `display_name` (e.g., "Maya") and optional `birth_year` / developmental stage (e.g., "Toddler", "Primary Schooler").
   - **Explicitly Forbidden**: Exact date of birth, government IDs, school names, medical histories, or live tracking data are never collected for profile creation.
3. **Guardianship Relationship**:
   - A `GuardianRelationship` record links the adult `user_id` to the `child_profile_id` with an explicit authorization flag (`is_primary = true/false`).
   - Household administrators do **not** automatically become guardians of all children in the household. Guardianship is an explicit parental/caregiver declaration.
4. **Maintenance**:
   - Guardians update routines, sensitive transit permissions, or display preferences.
   - Non-guardian household members can only view the child's display name and assigned travel/task responsibilities, but cannot alter profile details.

### 7. Lifecycle Exceptions & Boundary Handling
- **Expired Session**: Any API call returning 401 redirects the browser to `/login` with a redirect parameter preserving intention where safe, while flushing in-memory client state.
- **Expired Invitation**: If a user submits an expired code, the API returns `INVITATION_EXPIRED` (410 Gone / 400 Bad Request) with a clear explanation to request a fresh invitation.
- **Removed Membership**: If an administrator removes an adult member, that user's active session immediately loses authorization to all household data (`403 FORBIDDEN`). The user retains their personal account.
- **Last Administrator Departure**: An administrator cannot leave or delete their membership if they are the sole remaining administrator while other active members exist. They must explicitly transfer administrator rights to another adult member first or execute a household dissolution flow.

---

## C. Page and State Map

| Page / Route | Primary Intent | Core States |
| --- | --- | --- |
| `/login` | Authenticate adult user | **Normal**: Empty credentials form with show/hide password.<br>**Submitting**: Disabled inputs, spinner button.<br>**Validation**: Field errors (e.g., "Valid email required").<br>**Auth Failure**: "Invalid email or password." (Constant time, no user enumeration). |
| `/register` | Register new adult account | **Normal**: Account registration form.<br>**Submitting**: Processing registration.<br>**Success**: Transitions to Recovery-Code Setup screen. |
| `/onboarding/recovery-codes` | Present initial recovery codes | **Display**: 10 high-entropy codes in an accessible grid.<br>**Interaction**: "Copy to Clipboard", "Download Codes", and mandatory acknowledgment checkbox.<br>**Confirmed**: Unlocks "Continue to Household Setup". |
| `/recover` | Account recovery with single-use code | **Normal**: Email, recovery code input, and new password form.<br>**Submitting**: Processing single-use verification.<br>**Invalid Code**: "Invalid or already used recovery code."<br>**Rate Limited**: "Too many recovery attempts. Please try again in 15 minutes."<br>**Success**: Sessions revoked; prompts to log in. |
| `/onboarding/household` | Household selection gate | **Choice**: Cards for "Create a New Household" vs "Join with Code".<br>**Create Mode**: Form with Name, Timezone.<br>**Join Mode**: Token input with live preview of household name.<br>**Validation**: Empty name error, invalid/expired code notice. |
| `/dashboard` | Central household & feature overview | **Loaded**: Header with user display name, active household switcher, member avatars, setup checklist, and feature entry cards (Planner F01, Journeys F02, Home Air F06).<br>**Loading Skeleton**: Pulsing placeholder layout.<br>**Empty Household**: Onboarding prompts to invite a co-parent or add a member.<br>**Service Outage**: Warning banner explaining provider unavailability with manual plan tools preserved. |
| `/household/members` | Manage members and invitations | **Member List**: Cards distinguishing Admins, Members, and Children.<br>**Pending Invitations**: List of active invite tokens with expiration countdown and "Revoke" button.<br>**Invite Modal**: Generate new invitation token.<br>**Guardian Panel**: Explicit assignment of guardians to child profiles. |
| `/settings/privacy` | Privacy & data consent preferences | **Preferences**: Toggles for "Allow routine availability matching for shared rides", "Expose private appointment titles" (default OFF), and "Household data retention". |

---

## D. Privacy and Permission Matrix

### 1. Actor Definitions
- **Household Administrator (`admin`)**: Adult member with governance privileges (invitations, member role management, household configuration).
- **Ordinary Adult Member (`member`)**: Authenticated adult participating in household activities, routines, and shared tasks.
- **Designated Guardian (`guardian`)**: Adult member explicitly mapped to a specific `ChildProfile` via a `GuardianRelationship`.
- **Unrelated Authenticated Adult (`external_user`)**: Authenticated user with no active membership in the subject household.
- **Removed Member (`former_member`)**: User whose membership status was transitioned to `revoked` or `left`.
- **Unauthenticated Visitor (`anonymous`)**: Public client without a valid session.

### 2. Authorization Rules & Invariants
1. **Credential Secrecy**: No member (including Administrators) can ever view another member’s email address (unless shared in privacy settings), password hashes, recovery codes, or session tokens.
2. **Explicit Guardianship**: Administrator status does not grant guardian privileges over a child. Only designated guardians can edit a child's profile or consent to child travel assignments.
3. **Child Information Minimization**: Members without guardianship see only the child’s display name and confirmed schedule assignments.
4. **Separation of Visibility & Matching Consent**:
   - Consenting to have an activity evaluated for shared ride matching does *not* grant permission to publish the activity's private location, title, or calendar notes to the household.
   - Example: A private medical consultation may block an adult's schedule window for ride planning as "Busy/Unavailable" without disclosing the destination or reason to other household members.
5. **No Blind Enumeration**: API responses never reveal whether a private household or user exists when authorization is denied.

### 3. Permissions Matrix

| Resource / Action | Administrator | Ordinary Member | Designated Guardian | External Adult | Removed Member |
| --- | :---: | :---: | :---: | :---: | :---: |
| **Household Settings: Read** | ✅ Full | ✅ Basic | ✅ Basic | ❌ Denied (404) | ❌ Denied (403) |
| **Household Settings: Update** | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied (404) | ❌ Denied (403) |
| **Create Member Invitation** | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied (404) | ❌ Denied (403) |
| **Revoke Member Invitation** | ✅ Yes | ❌ Denied | ❌ Denied | ❌ Denied (404) | ❌ Denied (403) |
| **Remove Adult Member** | ✅ Yes (Not self if last admin) | ❌ Denied | ❌ Denied | ❌ Denied (404) | ❌ Denied (403) |
| **Leave Household** | ✅ Yes (If >1 admin or sole member) | ✅ Yes | ✅ Yes | ❌ N/A | ❌ N/A |
| **Member Directory: Read** | ✅ Display Names, Roles | ✅ Display Names, Roles | ✅ Display Names, Roles | ❌ Denied (404) | ❌ Denied (403) |
| **Child Profile: Create** | ✅ Yes | ❌ Denied | ✅ Yes | ❌ Denied (404) | ❌ Denied (403) |
| **Child Profile: Read Basic** | ✅ Name, Stage | ✅ Name, Stage | ✅ Full Profile | ❌ Denied (404) | ❌ Denied (403) |
| **Child Profile: Update** | ❌ (Unless Guardian) | ❌ Denied | ✅ Yes | ❌ Denied (404) | ❌ Denied (403) |
| **Assign/Remove Guardian** | ✅ Yes | ❌ Denied | ❌ (Admin only) | ❌ Denied (404) | ❌ Denied (403) |
| **Adult Member Private Email** | ❌ Forbidden | ❌ Forbidden | ❌ Forbidden | ❌ Forbidden | ❌ Forbidden |
| **Adult Member Recovery Codes**| ❌ Forbidden | ❌ Forbidden | ❌ Forbidden | ❌ Forbidden | ❌ Forbidden |

---

## E. Proposed Data Contracts

*(Note: Conceptual contracts; database migrations will be created in Phase 1B/1C.)*

### 1. `User`
- **Purpose**: Authenticated adult identity, credentials, and global display preferences.
- **Fields**:
  - `id`: `UUID` (Primary Key, opaque).
  - `email`: `VARCHAR(255)` (Unique, case-insensitive, private).
  - `email_verified_at`: `TIMESTAMPTZ` (Nullable; initial release is null).
  - `password_hash`: `VARCHAR(255)` (Argon2id verifier).
  - `display_name`: `VARCHAR(100)` (Required, user-chosen representation).
  - `timezone`: `VARCHAR(64)` (Default: "UTC", IANA format e.g. "Asia/Kolkata").
  - `created_at`: `TIMESTAMPTZ` (UTC).
  - `updated_at`: `TIMESTAMPTZ` (UTC).
- **Sensitive Fields**: `password_hash` (Never exposed). `email` (Exposed only to owner in account profile).

### 2. `Session`
- **Purpose**: Server-managed stateful session record tracking active device tokens.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `user_id`: `UUID` (Foreign Key -> `User.id`, indexed).
  - `session_token_hash`: `VARCHAR(64)` (SHA-256 hash of the 32-byte session secret).
  - `ip_address`: `INET` (Nullable, for security auditing).
  - `user_agent`: `TEXT` (Client metadata).
  - `last_seen_at`: `TIMESTAMPTZ` (Updated on activity).
  - `expires_at`: `TIMESTAMPTZ` (Absolute expiry: 14 days; Idle expiry: 48 hours).
  - `revoked_at`: `TIMESTAMPTZ` (Nullable; non-null indicates terminated session).

### 3. `RecoveryCode`
- **Purpose**: High-entropy single-use fallback authentication keys.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `user_id`: `UUID` (Foreign Key -> `User.id`, indexed).
  - `code_hash`: `VARCHAR(255)` (Argon2id hash of the formatted code).
  - `used_at`: `TIMESTAMPTZ` (Nullable; marked upon single-use consumption).
  - `created_at`: `TIMESTAMPTZ` (UTC).
- **Constraints**: Maximum 10 active codes per user. Regeneration invalidates all previous unconsumed codes.

### 4. `Household`
- **Purpose**: Multi-member collaborative tenant for routines, home air, and journeys.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `name`: `VARCHAR(120)` (e.g., "The Sharma Household").
  - `timezone`: `VARCHAR(64)` (IANA format).
  - `created_at`: `TIMESTAMPTZ` (UTC).
  - `updated_at`: `TIMESTAMPTZ` (UTC).

### 5. `Membership`
- **Purpose**: Associates an adult user with a household under a specific access role.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `household_id`: `UUID` (Foreign Key -> `Household.id`).
  - `user_id`: `UUID` (Foreign Key -> `User.id`).
  - `role`: `VARCHAR(20)` (`administrator`, `member`).
  - `status`: `VARCHAR(20)` (`active`, `suspended`, `revoked`, `left`).
  - `joined_at`: `TIMESTAMPTZ` (UTC).
- **Constraints**: Unique pair `(household_id, user_id)` for active memberships.

### 6. `HouseholdInvitation`
- **Purpose**: Pre-authenticated invitation token issued by an administrator.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `household_id`: `UUID` (Foreign Key -> `Household.id`).
  - `invited_by_user_id`: `UUID` (Foreign Key -> `User.id`).
  - `token_hash`: `VARCHAR(64)` (SHA-256 of random 32-byte secret).
  - `recipient_email_hint`: `VARCHAR(255)` (Nullable, optional label/hint).
  - `status`: `VARCHAR(20)` (`pending`, `accepted`, `revoked`, `expired`).
  - `expires_at`: `TIMESTAMPTZ` (UTC, default: `created_at + 7 days`).
  - `accepted_by_user_id`: `UUID` (Nullable, Foreign Key -> `User.id`).
  - `created_at`: `TIMESTAMPTZ` (UTC).

### 7. `ChildProfile`
- **Purpose**: Managed dependent profile without independent login credentials.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `household_id`: `UUID` (Foreign Key -> `Household.id`, indexed).
  - `display_name`: `VARCHAR(80)` (e.g., "Aarav").
  - `stage`: `VARCHAR(30)` (Optional stage: `infant`, `toddler`, `primary`, `teen`).
  - `notes`: `TEXT` (Nullable, care notes restricted to designated guardians).
  - `created_at`: `TIMESTAMPTZ` (UTC).
  - `updated_at`: `TIMESTAMPTZ` (UTC).

### 8. `GuardianRelationship`
- **Purpose**: Maps adult guardians to child profiles with explicit guardianship rights.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `child_profile_id`: `UUID` (Foreign Key -> `ChildProfile.id`).
  - `user_id`: `UUID` (Foreign Key -> `User.id`).
  - `is_primary`: `BOOLEAN` (Default: `false`).
  - `created_at`: `TIMESTAMPTZ` (UTC).
- **Constraints**: Unique pair `(child_profile_id, user_id)`.

### 9. `PrivacyPreference`
- **Purpose**: Fine-grained per-member data sharing and ride-matching consent toggles.
- **Fields**:
  - `id`: `UUID` (Primary Key).
  - `household_id`: `UUID` (Foreign Key -> `Household.id`).
  - `user_id`: `UUID` (Foreign Key -> `User.id`).
  - `allow_ride_matching`: `BOOLEAN` (Default: `false`, explicit opt-in for journey pooling).
  - `share_busy_times_only`: `BOOLEAN` (Default: `true`, conceals appointment titles/locations).
  - `updated_at`: `TIMESTAMPTZ` (UTC).

---

## F. API Operation Contracts (`/api/v1`)

### 1. Standard Error Envelope
All error responses adhere to this structure with appropriate HTTP status codes:
```json
{
  "code": "INVALID_CREDENTIALS",
  "message": "The email or password provided is incorrect.",
  "field_errors": [
    {
      "field": "password",
      "message": "Password must be at least 10 characters long"
    }
  ],
  "request_id": "req_01HPX789ABCDEF123456"
}
```

### 2. Core Endpoints Specification

#### `POST /api/v1/auth/register`
- **Description**: Registers a new adult account and returns 10 single-use recovery codes.
- **Caller**: Anonymous visitor.
- **Request**:
  ```json
  {
    "email": "user@example.com",
    "password": "SecurePassword123!",
    "display_name": "Priya Sharma"
  }
  ```
- **Response** (`201 Created`):
  ```json
  {
    "user": {
      "id": "usr_9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "display_name": "Priya Sharma",
      "email": "user@example.com",
      "timezone": "Asia/Kolkata"
    },
    "recovery_codes": [
      "ABCD-1234-EFGH-5678",
      "IJKL-9012-MNOP-3456",
      "..."
    ]
  }
  ```
- **Set-Cookie**: `bw_session=<token>; HttpOnly; Secure; SameSite=Lax; Path=/`

#### `POST /api/v1/auth/login`
- **Description**: Authenticates with email and password, returning active household memberships.
- **Caller**: Anonymous visitor.
- **Request**:
  ```json
  {
    "email": "user@example.com",
    "password": "SecurePassword123!"
  }
  ```
- **Response** (`200 OK`):
  ```json
  {
    "user": {
      "id": "usr_9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "display_name": "Priya Sharma"
    },
    "memberships": [
      {
        "household_id": "hh_4a2c0f65-219e-4e4c-b17b-6c4a896d8b91",
        "household_name": "Sharma Residence",
        "role": "administrator",
        "status": "active"
      }
    ]
  }
  ```

#### `POST /api/v1/auth/recover`
- **Description**: Recovers account using a single-use code and updates password.
- **Caller**: Anonymous visitor.
- **Request**:
  ```json
  {
    "email": "user@example.com",
    "recovery_code": "ABCD-1234-EFGH-5678",
    "new_password": "NewSecurePassword456!"
  }
  ```
- **Response** (`200 OK`):
  ```json
  {
    "status": "ok",
    "message": "Account recovered. All active sessions have been revoked.",
    "remaining_recovery_codes": 9
  }
  ```

#### `POST /api/v1/auth/recovery-codes/regenerate`
- **Description**: Invalidates existing unused codes and generates a fresh set of 10.
- **Caller**: Authenticated user (Requires recent reauthentication).
- **Response** (`200 OK`):
  ```json
  {
    "recovery_codes": ["...", "..."],
    "message": "Previous recovery codes are now invalid."
  }
  ```

#### `POST /api/v1/households`
- **Description**: Creates a new household; caller becomes Administrator.
- **Caller**: Authenticated adult.
- **Request**:
  ```json
  {
    "name": "The Patel Residence",
    "timezone": "Asia/Kolkata"
  }
  ```
- **Response** (`201 Created`):
  ```json
  {
    "id": "hh_7c3e5a2b-891d-4876-904b-7e6d12345678",
    "name": "The Patel Residence",
    "timezone": "Asia/Kolkata",
    "role": "administrator"
  }
  ```

#### `GET /api/v1/households/{household_id}/members`
- **Description**: Lists permitted member directory for an active household.
- **Caller**: Active member of `household_id`.
- **Response** (`200 OK`):
  ```json
  {
    "adults": [
      {
        "user_id": "usr_9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
        "display_name": "Priya Sharma",
        "role": "administrator"
      },
      {
        "user_id": "usr_8c2cfb3e-1a2b-4c3d-8e4f-5a6b7c8d9e0f",
        "display_name": "Rajesh Sharma",
        "role": "member"
      }
    ],
    "children": [
      {
        "id": "chd_1f2e3d4c-5b6a-7890-abcd-ef1234567890",
        "display_name": "Maya",
        "stage": "primary",
        "guardian_user_ids": ["usr_9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"]
      }
    ]
  }
  ```

#### `POST /api/v1/households/{household_id}/invitations`
- **Description**: Generates an invitation token.
- **Caller**: Household Administrator.
- **Request**:
  ```json
  {
    "recipient_email_hint": "co-parent@example.com"
  }
  ```
- **Response** (`201 Created`):
  ```json
  {
    "invitation_code": "INV-7890-XYZA-1234",
    "expires_at": "2026-11-28T18:00:00Z"
  }
  ```

#### `POST /api/v1/households/invitations/accept`
- **Description**: Explicitly accepts an active invitation token.
- **Caller**: Authenticated adult.
- **Request**:
  ```json
  {
    "invitation_code": "INV-7890-XYZA-1234"
  }
  ```
- **Response** (`200 OK`):
  ```json
  {
    "household_id": "hh_4a2c0f65-219e-4e4c-b17b-6c4a896d8b91",
    "household_name": "Sharma Residence",
    "role": "member",
    "joined_at": "2026-11-21T14:15:00Z"
  }
  ```

---

## G. Authentication Architecture

1. **Stateful Server-Managed Sessions**:
   - Authentication establishes an opaque 256-bit random session identifier.
   - Stored in database as a SHA-256 hash (`session_token_hash`).
   - Transported in an `HttpOnly`, `SameSite=Lax` cookie (`bw_session`).
   - Production enforcement: `Secure` flag enabled (HTTPS only).
   - In cross-origin local development (`localhost:5173` frontend calling `localhost:8000` backend), cookies require `allow_credentials=True` and specific origin matching.
2. **Session Lifespan & Rotation**:
   - **Idle Expiry**: 48 hours of inactivity updates `expires_at`.
   - **Absolute Expiry**: 14 days maximum from authentication.
   - **Session Rotation**: The session token is rotated on privilege changes, login, and recovery.
3. **CSRF Mitigation**:
   - State-changing operations (`POST`, `PUT`, `DELETE`) require custom request headers (e.g. `X-Requested-With: XMLHttpRequest` or custom `X-BreatheWise-CSRF` header) verified by server middleware.
4. **Password Hashing**:
   - Cryptographic Argon2id via `pwdlib` / `argon2-cffi` (recommended parameters: `t=3`, `m=65536`, `p=4`).
5. **Rate Limiting**:
   - Account recovery and login endpoints are strictly rate-limited (e.g. 5 failed attempts per 15-minute window per IP/email) to prevent brute force attacks.

---

## H. Recovery-Code Behavior

1. **Single-Use Cryptographic Codes**:
   - 10 codes are generated at account creation using `secrets.token_hex(4)` format (e.g., `A1B2-C3D4-E5F6`).
   - The plain codes are displayed to the user **once**. They are never accessible again in plaintext from the database or API.
   - Only Argon2id hashes of the codes are stored.
2. **Atomic Single-Use Consumption**:
   - Verification executes inside a database transaction. Once verified, `used_at` is marked immediately, rendering the code permanently unusable.
3. **Session Invalidation**:
   - Utilizing a recovery code automatically terminates all existing sessions for the account to ensure an attacker cannot maintain persistence.
4. **No Administrator Override**:
   - Household Administrators have no capability to reset or view another adult’s password or recovery codes.
5. **Exhaustion Warning**:
   - If a user loses both their password and all 10 recovery codes, self-service recovery is completely impossible until verified email delivery is introduced in a future release.

---

## I. Frontend Data Handling & State Architecture

1. **Source of Truth**:
   - Backend Pydantic models define the OpenAPI schema, serving as the executable authority for types.
2. **Query & Cache Keys**:
   - Cache keys are strictly namespaced by authenticated user ID and active household ID (e.g., `["households", activeHouseholdId, "members"]`).
   - Cache is flushed completely upon logout or user switching.
3. **No Sensitive Persistence**:
   - Session tokens are never placed in `localStorage` or `sessionStorage`.
   - Form inputs containing passwords or recovery codes are marked `autocomplete="off"` where appropriate and cleared from component state upon submission.
4. **Error Resilience & Bounded Retries**:
   - Network failure retries are bounded (max 2 retries).
   - 401 Unauthorized and 403 Forbidden responses are never automatically retried.
5. **Freshness & Invalidation**:
   - Mutation operations (e.g., accepting an invitation, adding a child profile) trigger immediate targeted invalidation of corresponding query keys.
