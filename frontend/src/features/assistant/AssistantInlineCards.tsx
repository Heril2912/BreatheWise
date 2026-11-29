import type {
  AssistantClarifyResponse,
  AssistantInterpretationResponse,
  AssistantQueryResponse,
  EnvironmentalEvaluationResult,
  ValidatedPreviewOperation,
} from '../../api/assistant'
import { CompactAqiDisclosure } from '../../components/CompactAqiDisclosure'
import {
  formatTimeInTimeZone,
  formatYmdDisplay,
  formatYmdInTimeZone,
} from '../../shared/dateTime'
import {
  buildCompactUpdateSummary,
  getConfirmActionLabel,
  getOperationBadgeLabel,
  getPlannerTargetRouteForOp,
  getPreviewTitle,
} from './assistantViewHelpers'

export interface ProposalOutcomeRecord {
  status: 'applied' | 'rejected'
  activityId?: string | null
  message: string
}

export interface HistoricalProposalRecord {
  status: 'applied' | 'rejected' | 'superseded'
  message?: string
}

export interface AssistantInlineCardsProps {
  itemId: string
  interpretation: AssistantInterpretationResponse
  timeZone: string
  isFixtureMode: boolean
  isEnvFixture: boolean
  fixtureSaved: boolean
  proposalActionBusy: boolean
  proposalOutcomes: Record<string, ProposalOutcomeRecord>
  historicalProposalState: Record<string, HistoricalProposalRecord>
  onConfirmProposal: (
    proposalId: string,
    workflowRevision: number,
    op: ValidatedPreviewOperation
  ) => Promise<void>
  onDiscardProposal: (
    proposalId: string,
    workflowRevision: number,
    cardKey: string
  ) => Promise<void>
  onPrefillFollowUp: (prompt: string) => void
  onEditInPlanner: (
    op: Extract<ValidatedPreviewOperation, { operation: 'create_activity' }>
  ) => void
  onSubmitClarificationChoice: (title: string) => Promise<boolean>
  onNavigate: (route: string) => void
}

export function AssistantInlineCards({
  itemId,
  interpretation,
  timeZone,
  isFixtureMode,
  isEnvFixture,
  fixtureSaved,
  proposalActionBusy,
  proposalOutcomes,
  historicalProposalState,
  onConfirmProposal,
  onDiscardProposal,
  onPrefillFollowUp,
  onEditInPlanner,
  onSubmitClarificationChoice,
  onNavigate,
}: AssistantInlineCardsProps) {
  if (interpretation.result_kind === 'proposal_preview') {
    const op = interpretation.operation
    const outcome = proposalOutcomes[interpretation.proposal_id]
    const hist = historicalProposalState[interpretation.proposal_id]
    const alreadyApplied = isFixtureMode
      ? fixtureSaved
      : outcome?.status === 'applied' || hist?.status === 'applied'
    const alreadyRejected =
      outcome?.status === 'rejected' || hist?.status === 'rejected'
    const alreadySuperseded = hist?.status === 'superseded'
    const title = getPreviewTitle(op)

    return (
      <div className="bw-voice-proposal-card bw-voice-proposal-card--inline">
        <div className="bw-voice-proposal-meta">
          <span className="bw-voice-proposal-badge">
            {alreadyApplied
              ? 'Saved'
              : alreadyRejected
                ? 'Discarded'
                : alreadySuperseded
                  ? 'Superseded'
                  : getOperationBadgeLabel(op)}
          </span>
        </div>

        <h2 className="bw-voice-proposal-title">{title}</h2>

        {op.operation === 'create_activity' && (
          <div className="bw-voice-proposal-grid">
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Date</span>
              <span className="bw-voice-val">
                {op.scheduled_date
                  ? formatYmdDisplay(op.scheduled_date)
                  : op.scheduled_start
                    ? formatYmdDisplay(formatYmdInTimeZone(op.scheduled_start, timeZone))
                    : 'No date yet'}
              </span>
            </div>
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Time</span>
              <span className="bw-voice-val">
                {op.scheduled_start
                  ? formatTimeInTimeZone(op.scheduled_start, timeZone)
                  : op.scheduled_date
                    ? 'Time not set'
                    : 'No date yet'}
              </span>
            </div>
            {op.duration_minutes ? (
              <div className="bw-voice-proposal-col">
                <span className="bw-voice-label">Duration</span>
                <span className="bw-voice-val">{op.duration_minutes} min</span>
              </div>
            ) : null}
            {op.location ? (
              <div className="bw-voice-proposal-col">
                <span className="bw-voice-label">Location</span>
                <span className="bw-voice-val">{op.location}</span>
              </div>
            ) : null}
          </div>
        )}

        {op.operation === 'update_activity' && (() => {
          const summaryRows = buildCompactUpdateSummary(op, timeZone)
          if (summaryRows.length === 0) return null
          return (
            <div className="bw-voice-diff-list">
              {summaryRows.map((row) => (
                <div key={row.label} className="bw-voice-diff-row">
                  <span className="bw-voice-label">{row.label}</span>
                  <span className="bw-voice-val">{row.value}</span>
                </div>
              ))}
            </div>
          )
        })()}

        {op.operation === 'cancel_activity' && (
          <div className="bw-voice-proposal-grid">
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Action</span>
              <span className="bw-voice-val">{op.previous_status} → cancelled</span>
            </div>
            {op.reason ? (
              <div className="bw-voice-proposal-col">
                <span className="bw-voice-label">Reason</span>
                <span className="bw-voice-val">{op.reason}</span>
              </div>
            ) : null}
          </div>
        )}

        {op.operation === 'complete_activity' && (
          <div className="bw-voice-proposal-grid">
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Action</span>
              <span className="bw-voice-val">{op.previous_status} → completed</span>
            </div>
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Completed at</span>
              <span className="bw-voice-val">
                {formatTimeInTimeZone(op.completion_time, timeZone)}
              </span>
            </div>
          </div>
        )}

        {op.operation === 'reopen_activity' && (
          <div className="bw-voice-proposal-grid">
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Action</span>
              <span className="bw-voice-val">
                {op.previous_status} → {op.target_status}
              </span>
            </div>
          </div>
        )}

        {op.operation === 'report_progress' && (
          <div className="bw-voice-proposal-grid">
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Progress</span>
              <span className="bw-voice-val">
                +{op.amount} {op.unit} ({op.progress_kind})
              </span>
            </div>
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">New totals</span>
              <span className="bw-voice-val">
                {op.new_total_duration} min · {op.new_total_count}x
              </span>
            </div>
          </div>
        )}

        {op.operation === 'correct_progress' && (
          <div className="bw-voice-proposal-grid">
            <div className="bw-voice-proposal-col">
              <span className="bw-voice-label">Correction</span>
              <span className="bw-voice-val">
                {op.original_amount} → {op.corrected_amount} {op.unit}
              </span>
            </div>
            {op.correction_reason ? (
              <div className="bw-voice-proposal-col">
                <span className="bw-voice-label">Reason</span>
                <span className="bw-voice-val">{op.correction_reason}</span>
              </div>
            ) : null}
          </div>
        )}

        {interpretation.environmental_review &&
          interpretation.environmental_review.status !== 'not_needed' &&
          (interpretation.environmental_review.requires_explicit_review || isEnvFixture) && (
            <CompactAqiDisclosure
              evaluation={interpretation.environmental_review}
              isFixture={isEnvFixture}
            />
          )}

        {alreadyApplied ? (
          <div className="bw-voice-proposal-actions">
            <button
              type="button"
              className="bw-voice-planner-link"
              aria-label={`View schedule for ${title}`}
              onClick={() => onNavigate(getPlannerTargetRouteForOp(op, timeZone))}
            >
              View schedule
            </button>
          </div>
        ) : alreadyRejected || alreadySuperseded ? (
          <div className="bw-voice-proposal-actions">
            <span className="bw-voice-label">
              {outcome?.message || hist?.message}
            </span>
          </div>
        ) : (
          <div className="bw-voice-proposal-actions">
            <button
              type="button"
              className="bw-voice-apply-btn"
              aria-label={`${
                interpretation.environmental_review?.requires_explicit_review
                  ? 'Keep original plan'
                  : getConfirmActionLabel(op)
              } for ${title}`}
              disabled={proposalActionBusy}
              onClick={() =>
                void onConfirmProposal(
                  interpretation.proposal_id,
                  interpretation.workflow_revision,
                  op
                )
              }
            >
              {proposalActionBusy
                ? 'Saving...'
                : interpretation.environmental_review?.requires_explicit_review
                  ? 'Keep original plan'
                  : getConfirmActionLabel(op)}
            </button>

            {interpretation.environmental_review?.requires_explicit_review && (
              <>
                <button
                  type="button"
                  className="bw-voice-secondary-btn"
                  aria-label={`Review indoor option for ${title}`}
                  disabled={proposalActionBusy}
                  onClick={() => onPrefillFollowUp('Review an indoor option for this activity')}
                >
                  Review indoor option
                </button>
                <button
                  type="button"
                  className="bw-voice-secondary-btn"
                  aria-label={`Review another time for ${title}`}
                  disabled={proposalActionBusy}
                  onClick={() => onPrefillFollowUp('Review another time for this activity')}
                >
                  Review another time
                </button>
              </>
            )}

            {op.operation === 'create_activity' && (
              <button
                type="button"
                className="bw-voice-secondary-btn"
                aria-label={`Edit in planner for ${title}`}
                disabled={proposalActionBusy}
                onClick={() => onEditInPlanner(op)}
              >
                Edit in planner
              </button>
            )}

            <button
              type="button"
              className="bw-voice-discard-btn"
              aria-label={`Discard ${title}`}
              disabled={proposalActionBusy}
              onClick={() =>
                void onDiscardProposal(
                  interpretation.proposal_id,
                  interpretation.workflow_revision,
                  itemId
                )
              }
            >
              Discard
            </button>
          </div>
        )}
      </div>
    )
  }

  if (interpretation.result_kind === 'environmental_read') {
    return (
      <div
        className="bw-voice-proposal-card bw-voice-proposal-card--inline"
        role="region"
        aria-label="Environmental guidance"
      >
        <div className="bw-voice-proposal-meta">
          <span className="bw-voice-proposal-badge">
            {interpretation.question_kind === 'home_guidance' ? 'Home guidance' : 'Air quality'}
          </span>
        </div>
        {interpretation.weather_summary && (
          <p className="bw-aqi-detail-rec">{interpretation.weather_summary}</p>
        )}
        {interpretation.aqi_summary && (
          <CompactAqiDisclosure
            evaluation={{
              status: interpretation.aqi_available ? 'evaluated' : 'invalid_or_missing_data',
              policy_version: '2026-11-28.us-epa.v1',
              aqi_convention: interpretation.aqi_convention || 'US_EPA',
              official_category:
                (interpretation.official_category as EnvironmentalEvaluationResult['official_category']) ??
                null,
              advice_severity:
                (interpretation.advice_severity as EnvironmentalEvaluationResult['advice_severity']) ??
                'none',
              requires_explicit_review: false,
              aqi_value: null,
              evidence_ids: interpretation.evidence_ids,
              recommendation: interpretation.aqi_summary,
              evaluated_at: '',
              location_label: interpretation.location_label,
            }}
          />
        )}
        {interpretation.home_guidance.length > 0 && (
          <ul
            className="bw-aqi-detail-list"
            style={{ paddingLeft: '1.1rem', marginTop: '0.5rem' }}
          >
            {interpretation.home_guidance.map((tip: string) => (
              <li key={tip}>{tip}</li>
            ))}
          </ul>
        )}
        {interpretation.limitations.length > 0 && (
          <p className="bw-voice-label" style={{ marginTop: '0.45rem' }}>
            {interpretation.limitations.join(' ')}
          </p>
        )}
      </div>
    )
  }

  if (interpretation.result_kind === 'query_result') {
    const qr = interpretation as AssistantQueryResponse
    if (qr.matching_activities.length === 0) return null
    return (
      <div className="bw-voice-proposal-card bw-voice-proposal-card--inline">
        <div className="bw-voice-proposal-meta">
          <span className="bw-voice-proposal-badge">Schedule ({qr.total_matches})</span>
        </div>
        <div className="bw-voice-diff-list">
          {qr.matching_activities.slice(0, 6).map((m) => (
            <div key={m.id} className="bw-voice-diff-row">
              <span className="bw-voice-val">{m.title}</span>
              <span className="bw-voice-label">
                {m.scheduled_start
                  ? `${formatYmdDisplay(formatYmdInTimeZone(m.scheduled_start, timeZone))} · ${formatTimeInTimeZone(m.scheduled_start, timeZone)}`
                  : m.scheduled_date
                    ? `${formatYmdDisplay(m.scheduled_date)} · Time not set`
                    : 'No date yet'}
                {m.status !== 'planned' ? ` · ${m.status}` : ''}
              </span>
            </div>
          ))}
        </div>
        <div className="bw-voice-proposal-actions">
          <button
            type="button"
            className="bw-voice-secondary-btn"
            onClick={() => onNavigate('/planner')}
          >
            Open Schedule
          </button>
        </div>
      </div>
    )
  }

  if (interpretation.result_kind === 'clarify') {
    const clar = interpretation as AssistantClarifyResponse
    if (clar.candidate_activities.length === 0) return null
    return (
      <div className="bw-voice-proposal-card bw-voice-proposal-card--inline">
        <div className="bw-voice-proposal-actions">
          {clar.candidate_activities.slice(0, 4).map((cand) => (
            <button
              key={cand.id}
              type="button"
              className="bw-voice-secondary-btn"
              onClick={() => void onSubmitClarificationChoice(cand.title)}
            >
              {cand.title}
            </button>
          ))}
        </div>
      </div>
    )
  }

  return null
}
