<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AcademicYear } from '../../../services/academicCalendar'
import type { School } from '../../../services/schools'
import {
  exportMonthlyManagementReport,
  getMonthlyManagementReport,
  type MonthlyManagementReport as MonthlyReport,
} from '../../../services/reporting'
import ManagementMetricCard from '../ManagementMetricCard.vue'

const props = defineProps<{
  canExport: boolean
  academicYears: AcademicYear[]
  initialAcademicYearId: string
  schools: School[]
  isLoadingAcademicYears: boolean
  isLoadingSchools: boolean
}>()

const today = new Date()
const selectedAcademicYearId = ref(props.initialAcademicYearId)
const selectedMonth = ref(today.getMonth() + 1)
const selectedYear = ref(String(today.getFullYear()))
const selectedSchoolId = ref('')
const report = ref<MonthlyReport | null>(null)
const isLoading = ref(false)
const error = ref('')
const exportFormat = ref<'pdf' | 'xlsx'>('pdf')
const isExporting = ref(false)
const exportError = ref('')
const loadedKey = ref('')
let requestId = 0
let cachedKey = ''
let cachedReport: MonthlyReport | null = null

const selectedAcademicYear = computed(() =>
  props.academicYears.find(year => year.id === selectedAcademicYearId.value) ?? null,
)

function monthsWithinAcademicYear(year: AcademicYear, calendarYear: number): number[] {
  return Array.from({ length: 12 }, (_, index) => index + 1).filter(month => {
    const monthStart = `${calendarYear}-${String(month).padStart(2, '0')}-01`
    const monthEnd = new Date(Date.UTC(calendarYear, month, 0))
      .toISOString()
      .slice(0, 10)
    return monthStart >= year.start_date && monthEnd <= year.end_date
  })
}

const availableYears = computed(() => {
  const year = selectedAcademicYear.value
  if (!year) return []
  const start = Math.max(2000, Number(year.start_date.slice(0, 4)))
  const end = Math.min(2100, Number(year.end_date.slice(0, 4)))
  return Array.from({ length: Math.max(0, end - start + 1) }, (_, index) => start + index)
    .filter(calendarYear => monthsWithinAcademicYear(year, calendarYear).length > 0)
})

const availableMonths = computed(() => {
  const year = selectedAcademicYear.value
  const calendarYear = Number(selectedYear.value)
  return year && Number.isInteger(calendarYear)
    ? monthsWithinAcademicYear(year, calendarYear)
    : []
})

const monthOptions = computed(() =>
  availableMonths.value.map(month => ({
    value: month,
    label: new Intl.DateTimeFormat('en', { month: 'long', timeZone: 'UTC' })
      .format(new Date(Date.UTC(Number(selectedYear.value), month - 1, 1))),
  })),
)

const selectionKey = computed(() =>
  JSON.stringify([
    selectedAcademicYearId.value,
    selectedYear.value,
    selectedMonth.value,
    selectedSchoolId.value,
  ]),
)

const selectionMessage = computed(() => {
  if (props.isLoadingAcademicYears) return 'Loading academic years…'
  if (!selectedAcademicYearId.value) {
    return props.academicYears.length
      ? 'Select an academic year to continue.'
      : 'No academic years are available.'
  }
  if (!selectedAcademicYear.value) return 'The selected academic year is unavailable.'
  if (!availableYears.value.length) {
    return 'No complete calendar month falls within this academic year.'
  }
  if (!availableMonths.value.includes(selectedMonth.value)) {
    return 'Select a month that falls entirely within the academic year.'
  }
  return ''
})

const canLoad = computed(() =>
  !selectionMessage.value &&
  !props.isLoadingAcademicYears &&
  !isLoading.value &&
  !isExporting.value,
)
const canDownload = computed(() =>
  props.canExport &&
  !!report.value &&
  loadedKey.value === selectionKey.value &&
  !selectionMessage.value &&
  !isLoading.value &&
  !isExporting.value,
)
const monthLabel = computed(() => {
  const option = monthOptions.value.find(item => item.value === selectedMonth.value)
  return option ? `${option.label} ${selectedYear.value}` : ''
})

watch(availableYears, years => {
  if (!years.includes(Number(selectedYear.value))) {
    const currentYear = today.getFullYear()
    selectedYear.value = String(years.includes(currentYear) ? currentYear : years[0] ?? '')
  }
}, { immediate: true })

watch(availableMonths, months => {
  if (!months.includes(selectedMonth.value)) {
    const currentMonth = today.getMonth() + 1
    selectedMonth.value = months.includes(currentMonth) ? currentMonth : months[0] ?? 0
  }
}, { immediate: true })

watch(selectionKey, () => {
  requestId += 1
  report.value = null
  loadedKey.value = ''
  error.value = ''
  exportError.value = ''
  isLoading.value = false
})

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : new Intl.NumberFormat('en-IN').format(value)
}

function formatPercent(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(2)}%`
}

function formatScore(value: number | null | undefined): string {
  return value == null ? '—' : value.toFixed(2)
}

function schoolName(schoolId: string): string {
  const school = props.schools.find(item => item.id === schoolId)
  return school ? `${school.school_name} (${school.school_code})` : 'School name unavailable'
}

async function loadReport(retry = false): Promise<void> {
  if (!canLoad.value) return
  const key = selectionKey.value
  if (!retry && report.value && loadedKey.value === key) return
  if (!retry && cachedReport && cachedKey === key) {
    report.value = cachedReport
    loadedKey.value = key
    error.value = ''
    return
  }

  const id = ++requestId
  isLoading.value = true
  error.value = ''
  report.value = null
  try {
    const result = await getMonthlyManagementReport({
      year: Number(selectedYear.value),
      month: selectedMonth.value,
      academicYearId: selectedAcademicYearId.value,
      schoolId: selectedSchoolId.value || undefined,
    })
    if (id !== requestId || key !== selectionKey.value) return
    report.value = result
    loadedKey.value = key
    cachedKey = key
    cachedReport = result
  } catch (cause) {
    if (id !== requestId || key !== selectionKey.value) return
    error.value = cause instanceof Error
      ? cause.message
      : 'Unable to load the monthly management report.'
  } finally {
    if (id === requestId) isLoading.value = false
  }
}

async function downloadReport(): Promise<void> {
  if (!canDownload.value) return
  isExporting.value = true
  exportError.value = ''
  try {
    const result = await exportMonthlyManagementReport({
      year: Number(selectedYear.value),
      month: selectedMonth.value,
      academicYearId: selectedAcademicYearId.value,
      schoolId: selectedSchoolId.value || undefined,
      format: exportFormat.value,
    })
    const filename = result.filename
      ?? `monthly-management-${selectedYear.value}-${String(selectedMonth.value).padStart(2, '0')}.${exportFormat.value}`
    const objectUrl = URL.createObjectURL(result.blob)
    const anchor = document.createElement('a')
    try {
      anchor.href = objectUrl
      anchor.download = filename
      document.body.appendChild(anchor)
      anchor.click()
    } finally {
      anchor.remove()
      URL.revokeObjectURL(objectUrl)
    }
  } catch (cause) {
    exportError.value = cause instanceof Error
      ? cause.message
      : 'Unable to export the monthly management report.'
  } finally {
    isExporting.value = false
  }
}
</script>

<template>
  <div class="monthly-report">
    <div class="monthly-filters">
      <label>
        <span>Academic year</span>
        <select v-model="selectedAcademicYearId" :disabled="isLoadingAcademicYears || isExporting">
          <option value="">
            {{ isLoadingAcademicYears ? 'Loading academic years…' : 'Select academic year' }}
          </option>
          <option v-for="year in academicYears" :key="year.id" :value="year.id">
            {{ year.name }}
          </option>
        </select>
      </label>
      <label>
        <span>Calendar year</span>
        <select v-model="selectedYear" :disabled="!availableYears.length || isExporting">
          <option v-for="year in availableYears" :key="year" :value="String(year)">
            {{ year }}
          </option>
        </select>
      </label>
      <label>
        <span>Month</span>
        <select v-model.number="selectedMonth" :disabled="!monthOptions.length || isExporting">
          <option v-for="month in monthOptions" :key="month.value" :value="month.value">
            {{ month.label }}
          </option>
        </select>
      </label>
      <label>
        <span>School (optional)</span>
        <select v-model="selectedSchoolId" :disabled="isLoadingSchools || isExporting">
          <option value="">All authorized schools</option>
          <option v-for="school in schools" :key="school.id" :value="school.id">
            {{ school.school_name }} ({{ school.school_code }})
          </option>
        </select>
      </label>
      <button
        type="button"
        :disabled="!canLoad || (!!report && loadedKey === selectionKey)"
        @click="loadReport()"
      >
        {{ isLoading ? 'Loading…' : report && loadedKey === selectionKey ? 'Report loaded' : 'Load report' }}
      </button>
    </div>

    <p v-if="selectionMessage" class="monthly-state">{{ selectionMessage }}</p>
    <p v-else-if="!report && !error && !isLoading" class="monthly-state">
      Select a period and load the monthly management report.
    </p>
    <p v-if="isLoading" class="monthly-state" role="status">Loading the monthly management report…</p>
    <div v-if="error" class="monthly-error" role="alert">
      <span>{{ error }}</span>
      <button type="button" :disabled="isLoading" @click="loadReport(true)">
        {{ isLoading ? 'Retrying…' : 'Retry' }}
      </button>
    </div>

    <template v-if="report">
      <h4 class="monthly-period">
        {{ monthLabel }} · {{ report.period.academic_year_name }}
        <small>{{ report.period.start_date }} to {{ report.period.end_date }}</small>
      </h4>
      <div v-if="canExport" class="monthly-export">
        <label>
          <span>Download format</span>
          <select v-model="exportFormat" :disabled="isExporting">
            <option value="pdf">PDF</option>
            <option value="xlsx">Excel (XLSX)</option>
          </select>
        </label>
        <button
          type="button"
          :disabled="!canDownload"
          @click="downloadReport"
        >
          {{ isExporting ? 'Preparing download…' : `Download ${exportFormat.toUpperCase()}` }}
        </button>
      </div>
      <p v-if="isExporting" class="monthly-state" role="status">
        Preparing the {{ exportFormat.toUpperCase() }} report…
      </p>
      <p v-if="exportError" class="monthly-error" role="alert">
        {{ exportError }}
      </p>

      <section aria-labelledby="monthly-attendance-title">
        <h4 id="monthly-attendance-title">Attendance</h4>
        <div class="monthly-card-grid">
          <ManagementMetricCard
            label="Record-weighted attendance"
            icon="how_to_reg"
            icon-tone="accent"
            :value="formatPercent(report.attendance.attendance_percentage)"
            :value-muted="report.attendance.attendance_percentage == null"
            badge-text="Present / eligible records"
            badge-tone="neutral"
            description="Backend attendance percentage weighted by attendance records."
            :footer-items="[
              { label: 'Eligible records', value: formatCount(report.attendance.eligible_record_count) },
              { label: 'Present', value: formatCount(report.attendance.present_record_count) },
              { label: 'Absent', value: formatCount(report.attendance.absent_record_count) },
            ]"
          />
        </div>
      </section>

      <section aria-labelledby="monthly-delivery-title">
        <h4 id="monthly-delivery-title">Delivery</h4>
        <div class="monthly-card-grid">
          <ManagementMetricCard
            v-for="(item, index) in report.delivery.items"
            :key="`delivery-${index}`"
            label="Production sessions"
            icon="school"
            icon-tone="accent"
            :value="`${formatCount(item.completed_sessions)} / ${formatCount(item.total_sessions)}`"
            badge-text="Completed / total"
            badge-tone="neutral"
            description="Backend session counts and recorded duration for the selected period."
            :footer-items="[
              { label: 'Planned', value: formatCount(item.planned_sessions) },
              { label: 'In progress', value: formatCount(item.in_progress_sessions) },
              { label: 'Cancelled', value: formatCount(item.cancelled_sessions) },
              { label: 'Teaching hours', value: formatCount(item.teaching_hours) },
              { label: 'Avg. completed duration', value: item.average_completed_duration_minutes == null ? '—' : `${formatCount(item.average_completed_duration_minutes)} min` },
              { label: 'Completion percentage', value: formatPercent(item.completion_percentage) },
            ]"
          />
          <p v-if="!report.delivery.items.length" class="monthly-state">
            No delivery summary is available for this period.
          </p>
        </div>
      </section>

      <section aria-labelledby="monthly-engagement-title">
        <h4 id="monthly-engagement-title">Engagement</h4>
        <div class="monthly-card-grid">
          <ManagementMetricCard
            v-for="(item, index) in report.engagement.items"
            :key="`engagement-${index}`"
            label="Average engagement score"
            icon="psychology"
            icon-tone="accent"
            :value="formatScore(item.average_engagement)"
            :value-muted="item.average_engagement == null"
            badge-text="Scored sessions only"
            badge-tone="neutral"
            description="Missing session scores are reported separately and are not treated as zero."
            :footer-items="[
              { label: 'Scored sessions', value: formatCount(item.scored_session_count) },
              { label: 'Missing scores', value: formatCount(item.missing_engagement_count) },
              { label: 'Sessions', value: formatCount(item.session_count) },
            ]"
          />
          <p v-if="!report.engagement.items.length" class="monthly-state">
            No engagement summary is available for this period.
          </p>
        </div>
        <div v-for="(item, index) in report.engagement.items" :key="`distribution-${index}`" class="monthly-distribution">
          <h5>Score distribution</h5>
          <dl>
            <div v-for="score in 10" :key="score">
              <dt>{{ score }}</dt>
              <dd>{{ formatCount(item.distribution[String(score)]) }}</dd>
            </div>
          </dl>
        </div>
      </section>

      <section aria-labelledby="monthly-tlm-title">
        <h4 id="monthly-tlm-title">Teaching-Learning Materials</h4>
        <div class="monthly-card-grid">
          <ManagementMetricCard
            v-for="(item, index) in report.tlm.items"
            :key="`tlm-${index}`"
            label="Recording completeness"
            icon="inventory_2"
            icon-tone="terra"
            :value="formatPercent(item.recording_completeness_percentage)"
            badge-text="Recorded or explicit N/A"
            badge-tone="neutral"
            description="Backend coverage values; explicit N/A and missing TLM records remain distinct."
            :footer-items="[
              { label: 'Eligible sessions', value: formatCount(item.eligible_sessions) },
              { label: 'Sessions with TLM', value: formatCount(item.sessions_with_tlm) },
              { label: 'Explicit N/A', value: formatCount(item.explicit_na_sessions) },
              { label: 'Missing records', value: formatCount(item.missing_tlm_sessions) },
              { label: 'Distinct TLMs', value: formatCount(item.distinct_tlms_used) },
              { label: 'Sessions with evidence', value: formatCount(item.sessions_with_tlm_evidence) },
              { label: 'Usage coverage', value: formatPercent(item.usage_coverage_percentage) },
            ]"
          />
          <p v-if="!report.tlm.items.length" class="monthly-state">
            No TLM summary is available for this period.
          </p>
        </div>
      </section>

      <section aria-labelledby="monthly-schools-title">
        <h4 id="monthly-schools-title">School monitoring &amp; evidence</h4>
        <p v-if="!report.schools.items.length" class="monthly-state">
          No school monitoring data is available for this scope.
        </p>
        <div v-else class="monthly-table-wrap">
          <table class="monthly-table">
            <thead>
              <tr>
                <th scope="col">School</th>
                <th scope="col">Active students</th>
                <th scope="col">Classes</th>
                <th scope="col">Completed / total sessions</th>
                <th scope="col">Present / eligible records</th>
                <th scope="col">Attendance</th>
                <th scope="col">Evidence / eligible completed</th>
                <th scope="col">Evidence completeness</th>
                <th scope="col">Observations (total / pending / complete)</th>
                <th scope="col">Inspections (total / pending / complete)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="school in report.schools.items" :key="school.school_id">
                <th scope="row">{{ school.school_name }} <small>{{ school.school_code }}</small></th>
                <td>{{ formatCount(school.active_students) }}</td>
                <td>{{ formatCount(school.class_divisions) }}</td>
                <td>{{ formatCount(school.delivery.completed_sessions) }} / {{ formatCount(school.delivery.total_sessions) }}</td>
                <td>{{ formatCount(school.attendance.present_record_count) }} / {{ formatCount(school.attendance.eligible_record_count) }}</td>
                <td>{{ formatPercent(school.attendance.attendance_percentage) }}</td>
                <td>{{ formatCount(school.evidence.sessions_with_evidence) }} / {{ formatCount(school.evidence.eligible_completed_sessions) }}</td>
                <td>{{ formatPercent(school.evidence.completeness_percentage) }}</td>
                <td>{{ formatCount(school.observations.classroom_observations) }} / {{ formatCount(school.observations.classroom_reports_pending) }} / {{ formatCount(school.observations.classroom_reports_complete) }}</td>
                <td>{{ formatCount(school.observations.stem_inspections) }} / {{ formatCount(school.observations.stem_reports_pending) }} / {{ formatCount(school.observations.stem_reports_complete) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="monthly-note">
          Aggregate evidence: {{ formatCount(report.evidence.sessions_with_evidence) }} of
          {{ formatCount(report.evidence.eligible_completed_sessions) }} eligible completed sessions.
        </p>
      </section>

      <section aria-labelledby="monthly-assessment-title">
        <h4 id="monthly-assessment-title">Assessment events</h4>
        <p v-if="report.assessments.message" class="monthly-state">
          {{ report.assessments.message }}
        </p>
        <div v-else-if="report.assessments.events.length" class="monthly-table-wrap">
          <table class="monthly-table">
            <thead>
              <tr>
                <th scope="col">Assessment</th>
                <th scope="col">School</th>
                <th scope="col">Class</th>
                <th scope="col">Date</th>
                <th scope="col">Type / status</th>
                <th scope="col">Valid results</th>
                <th scope="col">Average marks</th>
                <th scope="col">Average percentage</th>
                <th scope="col">Participation</th>
                <th scope="col">Import rows / mapped</th>
                <th scope="col">Warnings / errors / unresolved</th>
                <th scope="col">Missing import / unmatched rows</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="event in report.assessments.events" :key="event.assessment_id">
                <th scope="row">{{ event.name }}</th>
                <td>{{ schoolName(event.school_id) }}</td>
                <td>{{ event.class_level ? `Class ${event.class_level}` : '—' }}</td>
                <td>{{ event.assessment_date ?? '—' }}</td>
                <td>{{ event.assessment_type }} · {{ event.status }}</td>
                <td>{{ formatCount(event.valid_submitted_results) }}</td>
                <td>{{ formatScore(event.average_marks) }} / {{ formatCount(event.maximum_marks) }}</td>
                <td>{{ formatPercent(event.average_percentage) }}</td>
                <td>{{ formatPercent(event.participation_percentage) }}</td>
                <td>{{ formatCount(event.imported_rows) }} / {{ formatCount(event.mapped_rows) }}</td>
                <td>{{ formatCount(event.warning_rows) }} / {{ formatCount(event.error_rows) }} / {{ formatCount(event.unresolved_warning_rows) }}</td>
                <td>{{ formatCount(event.missing_import_students) }} / {{ formatCount(event.unmatched_student_rows) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.monthly-report {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}

.monthly-filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
  align-items: end;
  gap: 12px;
}

.monthly-export {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 10px;
}

.monthly-export label {
  display: grid;
  gap: 6px;
  color: var(--ov-text-muted);
  font-size: 12px;
  font-weight: 600;
}

.monthly-filters label {
  display: grid;
  gap: 6px;
  color: var(--ov-text-muted);
  font-size: 12px;
  font-weight: 600;
}

.monthly-filters select,
.monthly-filters button,
.monthly-export select,
.monthly-export button,
.monthly-error button {
  min-height: 40px;
  padding: 8px 10px;
  border: 1px solid var(--ov-border);
  border-radius: 7px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
}

.monthly-filters button,
.monthly-export button,
.monthly-error button {
  cursor: pointer;
  font-weight: 600;
}

.monthly-filters button:disabled,
.monthly-export button:disabled,
.monthly-error button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.monthly-report h4 {
  margin: 0 0 10px;
  font-size: 15px;
}

.monthly-period {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  color: var(--ov-brand);
}

.monthly-period small,
.monthly-table small {
  display: block;
  color: var(--ov-text-muted);
  font-size: 11px;
  font-weight: 400;
}

.monthly-card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: 12px;
}

.monthly-state,
.monthly-note {
  margin: 0;
  color: var(--ov-text-muted);
  font-size: 13px;
}

.monthly-error {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  color: var(--ov-danger, #a3312d);
  font-size: 13px;
}

.monthly-distribution {
  margin-top: 12px;
}

.monthly-distribution h5 {
  margin: 0 0 8px;
  font-size: 13px;
}

.monthly-distribution dl {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 6px;
  margin: 0;
}

.monthly-distribution dl div {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  font-size: 12px;
}

.monthly-distribution dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}

.monthly-table-wrap {
  overflow-x: auto;
  border: 1px solid var(--ov-border);
  border-radius: 8px;
}

.monthly-table {
  width: 100%;
  min-width: 860px;
  border-collapse: collapse;
  font-size: 12px;
  text-align: left;
}

.monthly-table th,
.monthly-table td {
  padding: 10px;
  border-bottom: 1px solid var(--ov-border);
  vertical-align: top;
}

.monthly-table thead th {
  background: var(--ov-bg-subtle, var(--ov-bg-surface));
  color: var(--ov-text-muted);
  font-size: 10px;
  text-transform: uppercase;
}

.monthly-table tbody tr:last-child th,
.monthly-table tbody tr:last-child td {
  border-bottom: 0;
}

.monthly-table tbody th {
  min-width: 150px;
  font-weight: 600;
}

.monthly-note {
  margin-top: 10px;
}

@media (max-width: 600px) {
  .monthly-distribution dl {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
