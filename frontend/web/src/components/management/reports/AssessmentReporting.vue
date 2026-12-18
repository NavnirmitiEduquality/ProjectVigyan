<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  listAssessments,
  type Assessment,
  type AssessmentType,
} from '../../../services/assessments'
import {
  getAssessmentLongitudinalReport,
  getAssessmentReport,
  type AssessmentLongitudinalReport,
  type AssessmentReport,
  type MidlineAssessmentReport,
  type ReportingFilters,
} from '../../../services/reporting'

const props = defineProps<{
  filters: ReportingFilters
}>()
const emit = defineEmits<{
  'update:assessmentId': [value: string]
}>()

const assessments = ref<Assessment[]>([])
const selectedAssessmentId = ref('')
const assessmentReport = ref<AssessmentReport | null>(null)
const longitudinalReport = ref<AssessmentLongitudinalReport | null>(null)
const isLoadingAssessments = ref(false)
const isLoadingReports = ref(false)
const assessmentListError = ref('')
const assessmentReportError = ref('')
const longitudinalReportError = ref('')
let assessmentListRequestId = 0
let reportRequestId = 0

watch(selectedAssessmentId, assessmentId => {
  emit('update:assessmentId', assessmentId)
})

const assessmentOptions = computed(() =>
  assessments.value.filter(assessment =>
    assessment.academic_year_id === props.filters.academicYearId &&
    (!props.filters.schoolId || assessment.school_id === props.filters.schoolId),
  ),
)
const selectedAssessment = computed(() =>
  assessmentOptions.value.find(item => item.id === selectedAssessmentId.value) ?? null,
)

watch(
  () => props.filters.schoolId,
  schoolId => {
    selectedAssessmentId.value = ''
    clearReports()
    assessments.value = []
    void loadAssessments(schoolId)
  },
  { immediate: true },
)

watch(
  () => props.filters.academicYearId,
  () => {
    if (
      selectedAssessmentId.value &&
      !assessmentOptions.value.some(item => item.id === selectedAssessmentId.value)
    ) {
      selectedAssessmentId.value = ''
      clearReports()
    }
  },
)

function clearReports(): void {
  reportRequestId += 1
  assessmentReport.value = null
  longitudinalReport.value = null
  assessmentReportError.value = ''
  longitudinalReportError.value = ''
  isLoadingReports.value = false
}

async function loadAssessments(schoolId?: string): Promise<void> {
  const requestId = ++assessmentListRequestId
  isLoadingAssessments.value = true
  assessmentListError.value = ''

  try {
    const result = await listAssessments(schoolId)
    if (requestId !== assessmentListRequestId) return
    assessments.value = result
  } catch (error) {
    if (requestId !== assessmentListRequestId) return
    assessments.value = []
    assessmentListError.value = error instanceof Error
      ? error.message
      : 'Unable to load assessment options.'
  } finally {
    if (requestId === assessmentListRequestId) {
      isLoadingAssessments.value = false
    }
  }
}

async function loadReports(force = false): Promise<void> {
  if (!selectedAssessmentId.value) return
  if (isLoadingReports.value && !force) return

  const requestId = ++reportRequestId
  const assessmentId = selectedAssessmentId.value
  isLoadingReports.value = true
  assessmentReport.value = null
  longitudinalReport.value = null
  assessmentReportError.value = ''
  longitudinalReportError.value = ''

  const [detail, longitudinal] = await Promise.allSettled([
    getAssessmentReport(assessmentId),
    getAssessmentLongitudinalReport(assessmentId),
  ])
  if (requestId !== reportRequestId) return

  if (detail.status === 'fulfilled') {
    assessmentReport.value = detail.value
  } else {
    assessmentReportError.value = detail.reason instanceof Error
      ? detail.reason.message
      : 'Unable to load assessment details.'
  }

  if (longitudinal.status === 'fulfilled') {
    longitudinalReport.value = longitudinal.value
  } else {
    longitudinalReportError.value = longitudinal.reason instanceof Error
      ? longitudinal.reason.message
      : 'Unable to load longitudinal assessment results.'
  }
  isLoadingReports.value = false
}

function selectAssessment(event: Event): void {
  selectedAssessmentId.value = (event.target as HTMLSelectElement).value
  clearReports()
  void loadReports()
}

function assessmentLabel(id: string | null, fallback: string): string {
  if (!id) return fallback
  const assessment = assessments.value.find(item => item.id === id)
  return assessment
    ? `${typeLabel(assessment.assessment_type)} · ${assessment.name}`
    : fallback
}

function typeLabel(type: AssessmentType): string {
  const labels: Record<AssessmentType, string> = {
    BASELINE: 'Baseline',
    MIDLINE: 'Midline',
    ENDLINE: 'Endline',
  }
  return labels[type]
}

function statusLabel(status: string): string {
  if (status === 'SUBMITTED') return 'Submitted'
  if (status === 'DRAFT') return 'Draft'
  if (status === 'READY_FOR_SUBMISSION') return 'In progress · ready for submission'
  return status
}

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(`${value.slice(0, 10)}T00:00:00`)
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    }).format(date)
}

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : new Intl.NumberFormat('en-IN').format(value)
}

function formatMarks(value: number | null | undefined): string {
  return value == null
    ? '—'
    : new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(value)
}

function formatPercentage(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(2)}%`
}

function formatPercentagePointChange(value: number | null | undefined): string {
  if (value == null) return '—'
  const sign = value > 0 ? '+' : ''
  return `${sign}${value.toFixed(2)} pp`
}

function formatMidline(item: MidlineAssessmentReport): string {
  return item.sequence_no > 0 ? `Midline ${item.sequence_no}` : 'Midline'
}

function optionLabel(assessment: Assessment): string {
  const date = assessment.assessment_date
    ? formatDate(assessment.assessment_date)
    : 'Date unavailable'
  return `${typeLabel(assessment.assessment_type)} · ${assessment.name} · ${date} · ${statusLabel(assessment.status)}`
}
</script>

<template>
  <div class="assessment-reporting">
    <div class="assessment-picker">
      <label for="assessment-report-selector">Assessment</label>
      <select
        id="assessment-report-selector"
        :value="selectedAssessmentId"
        :disabled="isLoadingAssessments || !assessmentOptions.length"
        @change="selectAssessment"
      >
        <option value="">
          {{ isLoadingAssessments ? 'Loading assessments…' : 'Select an assessment' }}
        </option>
        <option
          v-for="assessment in assessmentOptions"
          :key="assessment.id"
          :value="assessment.id"
        >
          {{ optionLabel(assessment) }}
        </option>
      </select>
      <button
        v-if="assessmentListError"
        type="button"
        class="assessment-retry"
        @click="loadAssessments(filters.schoolId)"
      >
        Retry list
      </button>
    </div>

    <p v-if="assessmentListError" class="assessment-state assessment-error" role="alert">
      {{ assessmentListError }}
    </p>
    <p v-else-if="!filters.academicYearId" class="assessment-state">
      Select an academic year to find assessments.
    </p>
    <p
      v-else-if="!isLoadingAssessments && assessmentOptions.length === 0"
      class="assessment-state"
    >
      No assessments are available for this academic year and school scope.
    </p>
    <p v-if="selectedAssessment" class="assessment-note">
      Assessment reporting uses the selected assessment's recorded scope. Date range,
      class and Para-Teacher filters do not apply to these endpoints.
    </p>
    <p v-if="!selectedAssessment && assessmentOptions.length && !assessmentListError" class="assessment-state">
      Select an assessment to view its import, result and longitudinal summaries.
    </p>

    <template v-if="selectedAssessment">
      <section class="assessment-panel" aria-labelledby="assessment-detail-title">
        <div class="assessment-panel__heading">
          <div>
            <h4 id="assessment-detail-title">Assessment detail</h4>
            <p>
              {{ typeLabel(selectedAssessment.assessment_type) }} ·
              {{ selectedAssessment.name }} · {{ statusLabel(selectedAssessment.status) }}
            </p>
          </div>
          <button
            v-if="assessmentReportError || longitudinalReportError"
            type="button"
            class="assessment-retry"
            :disabled="isLoadingReports"
            @click="loadReports(true)"
          >
            {{ isLoadingReports ? 'Retrying…' : 'Retry reports' }}
          </button>
        </div>

        <p v-if="isLoadingReports && !assessmentReport && !assessmentReportError" class="assessment-state" role="status">
          Loading assessment report…
        </p>
        <p v-else-if="assessmentReportError" class="assessment-state assessment-error" role="alert">
          {{ assessmentReportError }}
        </p>
        <template v-else-if="assessmentReport">
          <dl class="assessment-metrics">
            <div>
              <dt>Class</dt>
              <dd>{{ assessmentReport.class_level ? `Class ${assessmentReport.class_level}` : '—' }}</dd>
            </div>
            <div>
              <dt>Assessment date</dt>
              <dd>{{ formatDate(assessmentReport.assessment_date) }}</dd>
            </div>
            <div>
              <dt>Maximum marks</dt>
              <dd>{{ formatMarks(assessmentReport.maximum_marks) }}</dd>
            </div>
            <div>
              <dt>Valid submitted results</dt>
              <dd>{{ formatCount(assessmentReport.valid_submitted_results) }}</dd>
            </div>
            <div>
              <dt>Absent students</dt>
              <dd>{{ formatCount(assessmentReport.absent_students) }}</dd>
            </div>
            <div>
              <dt>Average marks</dt>
              <dd>{{ formatMarks(assessmentReport.average_marks) }}</dd>
            </div>
            <div>
              <dt>Average percentage</dt>
              <dd>{{ formatPercentage(assessmentReport.average_percentage) }}</dd>
            </div>
          </dl>

          <div class="assessment-subsection">
            <h5>Import and data quality</h5>
            <p class="assessment-note">
              Import counts refer to the latest import; valid results are saved assessment results.
            </p>
            <dl class="assessment-metrics assessment-metrics--compact">
              <div><dt>Imported rows</dt><dd>{{ formatCount(assessmentReport.imported_rows) }}</dd></div>
              <div><dt>Mapped rows</dt><dd>{{ formatCount(assessmentReport.mapped_rows) }}</dd></div>
              <div><dt>Warning rows</dt><dd>{{ formatCount(assessmentReport.warning_rows) }}</dd></div>
              <div><dt>Error rows</dt><dd>{{ formatCount(assessmentReport.error_rows) }}</dd></div>
              <div><dt>Unresolved warnings</dt><dd>{{ formatCount(assessmentReport.unresolved_warning_rows) }}</dd></div>
              <div><dt>Rows with missing students</dt><dd>{{ formatCount(assessmentReport.missing_import_students) }}</dd></div>
              <div><dt>Unmatched student rows</dt><dd>{{ formatCount(assessmentReport.unmatched_student_rows) }}</dd></div>
            </dl>
          </div>

          <div class="assessment-subsection">
            <h5>Participation</h5>
            <p class="assessment-note">
              Participation counts scored students; students marked absent are excluded.
              The denominator uses active production students in the assessment's recorded class-division scope.
            </p>
            <p v-if="assessmentReport.eligible_students == null" class="assessment-state">
              Unavailable because no assessment class-division scope was recorded.
            </p>
            <template v-else>
              <dl class="assessment-metrics assessment-metrics--compact">
                <div><dt>Eligible students in recorded scope</dt><dd>{{ formatCount(assessmentReport.eligible_students) }}</dd></div>
                <div><dt>Missing results in recorded scope</dt><dd>{{ formatCount(assessmentReport.missing_students) }}</dd></div>
                <div><dt>Participation</dt><dd>{{ formatPercentage(assessmentReport.participation_percentage) }}</dd></div>
              </dl>
              <p v-if="assessmentReport.eligible_students === 0" class="assessment-note">
                Participation percentage is unavailable because the recorded scope has no eligible students.
              </p>
            </template>
          </div>
        </template>
      </section>

      <section class="assessment-panel" aria-labelledby="assessment-longitudinal-title">
        <div class="assessment-panel__heading">
          <div>
            <h4 id="assessment-longitudinal-title">Baseline, midline &amp; endline</h4>
            <p>Longitudinal results for this assessment's school and academic year.</p>
          </div>
        </div>

        <p v-if="isLoadingReports && !longitudinalReport && !longitudinalReportError" class="assessment-state" role="status">
          Loading longitudinal assessment results…
        </p>
        <p v-else-if="longitudinalReportError" class="assessment-state assessment-error" role="alert">
          {{ longitudinalReportError }}
        </p>
        <template v-else-if="longitudinalReport">
          <p
            v-if="!longitudinalReport.baseline_assessment_id || !longitudinalReport.endline_assessment_id"
            class="assessment-state"
          >
            A baseline and endline pair is not available for comparison.
          </p>
          <template v-else>
            <p class="assessment-pair">
              {{ assessmentLabel(longitudinalReport.baseline_assessment_id, 'Baseline') }}
              <span aria-hidden="true">→</span>
              {{ assessmentLabel(longitudinalReport.endline_assessment_id, 'Endline') }}
            </p>
            <dl class="assessment-metrics">
              <div><dt>Matched students</dt><dd>{{ formatCount(longitudinalReport.matched_students) }}</dd></div>
              <div><dt>Baseline-only results</dt><dd>{{ formatCount(longitudinalReport.baseline_only_students) }}</dd></div>
              <div><dt>Endline-only results</dt><dd>{{ formatCount(longitudinalReport.endline_only_students) }}</dd></div>
              <div><dt>Matched baseline average</dt><dd>{{ formatPercentage(longitudinalReport.average_baseline_percentage) }}</dd></div>
              <div><dt>Matched endline average</dt><dd>{{ formatPercentage(longitudinalReport.average_endline_percentage) }}</dd></div>
              <div><dt>Average percentage-point change</dt><dd>{{ formatPercentagePointChange(longitudinalReport.average_percentage_point_change) }}</dd></div>
            </dl>
            <p v-if="longitudinalReport.matched_students === 0" class="assessment-note">
              No students have results in both baseline and endline; matched averages are unavailable.
            </p>
          </template>

          <div class="assessment-subsection">
            <h5>Midline assessments</h5>
            <p v-if="longitudinalReport.midline_assessments.length === 0" class="assessment-state">
              No midline assessments are available for this school and academic year.
            </p>
            <div v-else class="assessment-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Assessment</th>
                    <th scope="col">Class</th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col">Valid results</th>
                    <th scope="col">Absent students</th>
                    <th scope="col">Average marks</th>
                    <th scope="col">Average percentage</th>
                    <th scope="col">Maximum marks</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="midline in longitudinalReport.midline_assessments" :key="midline.assessment_id">
                    <th scope="row">
                      {{ formatMidline(midline) }} · {{ midline.name }}
                    </th>
                    <td>{{ midline.class_level ? `Class ${midline.class_level}` : '—' }}</td>
                    <td>{{ formatDate(midline.assessment_date) }}</td>
                    <td>{{ statusLabel(midline.status) }}</td>
                    <td>{{ formatCount(midline.valid_submitted_results) }}</td>
                    <td>{{ formatCount(midline.absent_students) }}</td>
                    <td>{{ formatMarks(midline.average_marks) }}</td>
                    <td>{{ formatPercentage(midline.average_percentage) }}</td>
                    <td>{{ formatMarks(midline.maximum_marks) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
      </section>
    </template>
  </div>
</template>

<style scoped>
.assessment-reporting {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.assessment-picker {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}

.assessment-picker label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--ov-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.assessment-picker select {
  width: min(100%, 560px);
  min-height: 38px;
  padding: 7px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
  font-size: 12px;
}

.assessment-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
  padding: 16px;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 8px;
  background: var(--ov-bg-surface);
}

.assessment-panel__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.assessment-panel__heading h4,
.assessment-subsection h5 {
  margin: 0;
  color: var(--ov-text-primary);
  font-size: 14px;
}

.assessment-panel__heading p {
  margin: 4px 0 0;
  color: var(--ov-text-muted);
  font-size: 11px;
}

.assessment-subsection {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  padding-top: 12px;
  border-top: 1px solid var(--ov-border-subtle);
}

.assessment-subsection h5 {
  font-size: 12px;
}

.assessment-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
  margin: 0;
}

.assessment-metrics div {
  min-width: 0;
  padding: 10px;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 6px;
  background: var(--ov-bg-surface-subtle);
}

.assessment-metrics dt {
  color: var(--ov-text-muted);
  font-size: 10px;
  line-height: 1.4;
}

.assessment-metrics dd {
  margin: 5px 0 0;
  color: var(--ov-text-primary);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}

.assessment-metrics--compact {
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
}

.assessment-note,
.assessment-state,
.assessment-pair {
  margin: 0;
  color: var(--ov-text-muted);
  font-size: 11px;
  line-height: 1.5;
}

.assessment-pair {
  color: var(--ov-text-secondary);
  font-weight: 600;
}

.assessment-pair span {
  padding: 0 6px;
  color: var(--ov-brand);
}

.assessment-error {
  color: #b42318;
}

.assessment-retry {
  min-height: 34px;
  padding: 6px 10px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-brand);
  font: inherit;
  font-size: 11px;
  cursor: pointer;
}

.assessment-retry:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.assessment-table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 6px;
}

table {
  width: 100%;
  min-width: 760px;
  border-collapse: collapse;
  color: var(--ov-text-primary);
  font-size: 11px;
}

th,
td {
  padding: 9px 10px;
  border-bottom: 1px solid var(--ov-border-subtle);
  text-align: right;
  white-space: nowrap;
}

thead th {
  background: var(--ov-bg-surface-subtle);
  color: var(--ov-text-secondary);
  font-size: 10px;
  font-weight: 700;
}

th:first-child,
td:first-child {
  text-align: left;
}

tbody tr:last-child th,
tbody tr:last-child td {
  border-bottom: 0;
}
</style>
