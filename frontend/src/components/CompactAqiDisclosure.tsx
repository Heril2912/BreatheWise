import './CompactAqiDisclosure.css'
import type { EnvironmentalEvaluationResult } from '../api/assistant'

interface CompactAqiDisclosureProps {
  evaluation: EnvironmentalEvaluationResult
  isFixture?: boolean
}

function formatCategoryLabel(category?: string | null): string | null {
  if (!category) return null
  const normalized = category.replace(/_/g, ' ').trim()
  if (!normalized) return null
  return normalized.charAt(0).toUpperCase() + normalized.slice(1)
}

function formatIndexLabel(convention?: string | null): string | null {
  if (!convention) return null
  if (convention === 'US_EPA') return 'U.S. EPA'
  return convention.replace(/_/g, ' ')
}

export function CompactAqiDisclosure({
  evaluation,
  isFixture = false,
}: CompactAqiDisclosureProps) {
  const isUnavailable =
    evaluation.status === 'invalid_or_missing_data' ||
    evaluation.status === 'insufficient_context' ||
    typeof evaluation.aqi_value !== 'number' ||
    !Number.isFinite(evaluation.aqi_value)

  const isStale = evaluation.status === 'stale'
  const categoryLabel = formatCategoryLabel(evaluation.official_category)
  const indexLabel = formatIndexLabel(evaluation.aqi_convention)

  const summaryMain = isUnavailable
    ? 'AQI unavailable'
    : `AQI ${Math.round(evaluation.aqi_value as number)}${categoryLabel ? ` · ${categoryLabel}` : ''}${isStale ? ' (Outdated)' : ''}`

  const hasStartTimeLimitation =
    evaluation.time_precision === 'exact_start_unknown_duration' ||
    Boolean(evaluation.sample_offset_minutes)

  return (
    <details className="bw-aqi-disclosure">
      <summary className="bw-aqi-summary-row">
        <span className="bw-aqi-summary-text">
          {isFixture ? 'Test forecast · ' : ''}
          {summaryMain}
        </span>
        <span className="bw-aqi-details-trigger">
          Details
          <svg
            className="bw-aqi-chevron"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <polyline points="6 9 12 15 18 9" />
          </svg>
        </span>
      </summary>

      <div className="bw-aqi-details-panel">
        {evaluation.recommendation && (
          <p className="bw-aqi-detail-rec">{evaluation.recommendation}</p>
        )}

        <dl className="bw-aqi-detail-list">
          <div className="bw-aqi-detail-row">
            <dt>Type</dt>
            <dd>
              {evaluation.data_kind === 'observation' ? 'Observation' : 'Forecast'}
              {evaluation.sample_valid_time
                ? ` · ${new Date(evaluation.sample_valid_time).toLocaleString()}`
                : ''}
            </dd>
          </div>

          {hasStartTimeLimitation && (
            <div className="bw-aqi-detail-row">
              <dt>Scope</dt>
              <dd>Based on the start time; the full activity was not assessed.</dd>
            </div>
          )}

          {evaluation.location_label && (
            <div className="bw-aqi-detail-row">
              <dt>Area</dt>
              <dd>
                {evaluation.location_label}
                {evaluation.location_source ? ` (${evaluation.location_source})` : ''}
              </dd>
            </div>
          )}

          {indexLabel && (
            <div className="bw-aqi-detail-row">
              <dt>Index</dt>
              <dd>{indexLabel}</dd>
            </div>
          )}

          <div className="bw-aqi-detail-row">
            <dt>Source</dt>
            <dd>
              <a
                href="https://open-meteo.com/en/docs/air-quality-api"
                target="_blank"
                rel="noopener noreferrer"
                className="bw-aqi-source-link"
              >
                {evaluation.provider_name || 'Open-Meteo Air Quality'}
              </a>
            </dd>
          </div>

          {evaluation.evaluated_at && (
            <div className="bw-aqi-detail-row">
              <dt>Updated</dt>
              <dd>{new Date(evaluation.evaluated_at).toLocaleString()}</dd>
            </div>
          )}
        </dl>
      </div>
    </details>
  )
}
