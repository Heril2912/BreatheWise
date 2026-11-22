import { HouseholdShell } from './HouseholdShell'
import { getInitials } from '../../shared/formatters'
import { ManagedProfilesSection } from './ManagedProfilesSection'
import './AdminDashboardPage.css'

export interface HouseholdMemberViewModel {
  household: {
    id: string
    name: string
    timezone: string
    createdAt: string
  }
  currentUser: {
    id: string
    displayName: string
    role: 'member'
  }
  members: Array<{
    id: string
    displayName: string
    role: 'administrator' | 'member'
    isCurrentUser: boolean
    status: 'active'
  }>
}

interface MemberDashboardPageProps {
  onNavigate: (route: string) => void
  data?: HouseholdMemberViewModel
  availableHouseholds?: Array<{ id: string; name: string; timezone: string }>
  onSelectHousehold?: (householdId: string) => void
  onHouseholdLeaveSuccess?: () => void
  isFixture?: boolean
}

// Synthetic default fixture data for ordinary adult member
const DEFAULT_MEMBER_FIXTURE: HouseholdMemberViewModel = {
  household: {
    id: 'hh-sharma-123',
    name: 'Sharma Residence',
    timezone: 'Asia/Kolkata',
    createdAt: '2026-11-20',
  },
  currentUser: {
    id: 'usr-2',
    displayName: 'Rajesh Sharma',
    role: 'member',
  },
  members: [
    {
      id: 'usr-1',
      displayName: 'Priya Sharma',
      role: 'administrator',
      isCurrentUser: false,
      status: 'active',
    },
    {
      id: 'usr-2',
      displayName: 'Rajesh Sharma',
      role: 'member',
      isCurrentUser: true,
      status: 'active',
    },
  ],
}

export function MemberDashboardPage({
  onNavigate,
  data = DEFAULT_MEMBER_FIXTURE,
  availableHouseholds = [],
  onSelectHousehold,
  onHouseholdLeaveSuccess,
  isFixture = false,
}: MemberDashboardPageProps) {
  return (
    <HouseholdShell
      household={data.household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={data.currentUser}
      members={data.members.map((m) => ({
        user_id: m.id,
        display_name: m.displayName,
        role: m.role,
        is_current_user: m.isCurrentUser,
      }))}
      onNavigate={onNavigate}
      onHouseholdLeaveSuccess={onHouseholdLeaveSuccess}
      isFixture={isFixture}
      fixtureNoticeText="Viewing the adult member dashboard with synthetic fixture data. Excluded from production builds."
    >
      <div className="page-header">
        <h1 className="page-title">Your household</h1>
        <p className="page-subtitle">
          Welcome to {data.household.name}. Coordinate schedules, journeys, and air actions as an adult member.
        </p>
      </div>

      <div className="dashboard-grid">
        {/* 1. Welcome and Space Introduction */}
        <section className="dashboard-card" aria-labelledby="member-welcome-heading">
          <h2 id="member-welcome-heading" className="card-heading" style={{ marginBottom: '0.5rem' }}>
            Household workspace
          </h2>
          <p style={{ margin: '0 0 1rem 0', fontSize: '0.875rem', lineHeight: 1.5, color: 'var(--color-ink-secondary)' }}>
            This is your shared household space in <strong>{data.household.name}</strong>. Here you coordinate with other members while keeping full control over your private schedules and personal account credentials.
          </p>

          <div
            style={{
              padding: '0.75rem 0.875rem',
              backgroundColor: 'var(--color-warm-muted)',
              border: '1px solid var(--color-warm-border)',
              borderRadius: '6px',
              fontSize: '0.8125rem',
              lineHeight: 1.45,
              color: 'var(--color-ink-secondary)',
            }}
          >
            <strong>Privacy boundaries:</strong> Household administrators manage membership invitations and household settings. They cannot view your private calendar titles, personal destinations, or account passwords.
          </div>
        </section>

        {/* 2. Permitted Household Directory */}
        <section className="dashboard-card" aria-labelledby="member-directory-heading">
          <div className="card-header-row">
            <h2 id="member-directory-heading" className="card-heading">
              Household members ({data.members.length})
            </h2>
          </div>

          <div className="members-list" role="list">
            {data.members.map((member) => (
              <div key={member.id} className="member-row" role="listitem">
                <div className="member-info-cell">
                  <div className="member-avatar" aria-hidden="true">
                    {getInitials(member.displayName)}
                  </div>
                  <div>
                    <span className="member-name">{member.displayName}</span>
                    {member.isCurrentUser && (
                      <span className="you-badge">You</span>
                    )}
                  </div>
                </div>
                <div>
                  <span
                    className={`member-role-badge ${
                      member.role === 'administrator' ? 'member-role-admin' : ''
                    }`}
                  >
                    {member.role === 'administrator' ? 'Administrator' : 'Member'}
                  </span>
                </div>
              </div>
            ))}
          </div>

          <div style={{ marginTop: '0.875rem', fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
            Only display names and active household roles are shared in the member directory. Private email addresses remain strictly confidential.
          </div>
        </section>

        {/* 3. Managed Child Profiles (Phase 1C.3) */}
        <ManagedProfilesSection
          householdId={data.household.id}
          householdName={data.household.name}
          members={data.members.map((m) => ({
            user_id: m.id,
            display_name: m.displayName,
            role: m.role,
            is_current_user: m.isCurrentUser,
          }))}
          isFixture={isFixture}
        />

        {/* 4. Upcoming Domain Feature Areas (Secondary & Informational) */}
        <section className="dashboard-card" aria-labelledby="member-features-heading">
          <h2 id="member-features-heading" className="card-heading" style={{ marginBottom: '0.75rem' }}>
            Upcoming capabilities
          </h2>
          <p style={{ margin: '0 0 1rem 0', fontSize: '0.8125rem', color: 'var(--color-ink-secondary)' }}>
            Planning and environmental coordination tools connecting to your household:
          </p>

          <div className="features-grid">
            <div className="feature-intro-card">
              <h3 className="feature-title">Family Day Planner</h3>
              <p className="feature-desc">
                Coordinate fixed commitments and flexible routines with privacy-protected availability.
              </p>
            </div>
            <div className="feature-intro-card">
              <h3 className="feature-title">Sustainable Journeys</h3>
              <p className="feature-desc">
                Shared ride opportunities with eco-first routing and transparent household comparisons.
              </p>
            </div>
            <div className="feature-intro-card">
              <h3 className="feature-title">Home Air Action Plan</h3>
              <p className="feature-desc">
                Evidence-backed indoor air guidance personalized to your dwelling and equipment.
              </p>
            </div>
          </div>
        </section>
      </div>
    </HouseholdShell>
  )
}
