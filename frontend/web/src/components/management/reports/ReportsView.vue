<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AcademicYear } from '../../../services/academicCalendar'
import type { ClassDivision } from '../../../services/classDivisions'
import type { School } from '../../../services/schools'
import type {
  AttendanceGroup,
  AttendanceReportItem,
  ClassMonitoringItem,
  DeliveryReportItem,
  DeliveryTrendItem,
  EngagementReportItem,
  ReportExportFormat,
  ReportExportType,
  ReportingFilters,
  ReportingGroup,
  TlmReportItem,
} from '../../../services/reporting'
import { exportReport } from '../../../services/reporting'
import ManagementMetricCard from '../ManagementMetricCard.vue'
import AssessmentProgressSummary from '../AssessmentProgressSummary.vue'
import AttendanceAnalysisChart from '../AttendanceAnalysisChart.vue'
import DeliveryTrajectoryChart from '../DeliveryTrajectoryChart.vue'
import EngagementDistributionChart from '../EngagementDistributionChart.vue'
import AttendanceGroupedReport from './AttendanceGroupedReport.vue'
import DeliveryGroupedReport from './DeliveryGroupedReport.vue'
import EngagementGroupedReport from './EngagementGroupedReport.vue'
import TlmGroupedReport from './TlmGroupedReport.vue'
import AssessmentReporting from './AssessmentReporting.vue'
import MonitoringReports from './MonitoringReports.vue'
import MonthlyManagementReport from './MonthlyManagementReport.vue'

interface ReportingErrors {
  delivery: string
  attendance: string
  engagement: string
  trend: string
  tlm: string
}

interface EvidenceCoverageStats {
  eligible: number
  withEvidence: number
  percentage: number | null
}

type MonitoringTab = 'schools' | 'classes' | 'students' | 'para-teachers'

const exportTypes: { value: ReportExportType; label: string }[] = [
  { value: 'sessions', label: 'Sessions' },
  { value: 'attendance', label: 'Attendance' },
  { value: 'assessment', label: 'Assessment' },
  { value: 'tlm', label: 'TLM' },
  { value: 'evidence', label: 'Evidence' },
  { value: 'schools', label: 'Schools' },
  { value: 'classes', label: 'Classes' },
  { value: 'students', label: 'Students' },
  { value: 'para_teachers', label: 'Para-Teachers' },
  { value: 'delivery', label: 'Delivery' },
  { value: 'engagement', label: 'Engagement' },
]

const exportFormats: { value: ReportExportFormat; label: string }[] = [
  { value: 'csv', label: 'CSV' },
  { value: 'xlsx', label: 'XLSX' },
  { value: 'pdf', label: 'PDF' },
]

const props = defineProps<{
  canExport: boolean
  academicYear: AcademicYear | null
  academicYears: AcademicYear[]
  filters: ReportingFilters
  schools: School[]
  classDivisions: ClassDivision[]
  paraTeachers: DeliveryReportItem[]
  isLoadingFilters: boolean
  isLoadingAcademicYears: boolean
  filterOptionsError: string
  dateRangeError: string
  paraTeacherOptionsError: string
  isLoading: boolean
  deliveryReport: DeliveryReportItem | null
  attendanceReport: AttendanceReportItem | null
  engagementReport: EngagementReportItem | null
  deliveryTrend: DeliveryTrendItem[]
  tlmReport: TlmReportItem | null
  reportingErrors: ReportingErrors
  classMonitoringItems: ClassMonitoringItem[]
  classMonitoringError: string
  evidenceCoverageStats: EvidenceCoverageStats | null
}>()

const emit = defineEmits<{
  'update:startDate': [value: string]
  'update:endDate': [value: string]
  'update:schoolId': [value: string]
  'update:classDivisionId': [value: string]
  'update:paraTeacherId': [value: string]
  'clear-filters': []
}>()

const numberFormat = new Intl.NumberFormat('en-IN')
const exportReportType = ref<ReportExportType>('schools')
const exportFormat = ref<ReportExportFormat>('csv')
const exportGroupings = ref<{
  attendance: AttendanceGroup
  delivery: ReportingGroup
  engagement: ReportingGroup
  tlm: ReportingGroup
}>({
  attendance: 'school',
  delivery: 'school',
  engagement: 'school',
  tlm: 'school',
})
const assessmentId = ref('')
const activeMonitoringTab = ref<MonitoringTab>('schools')
const isExporting = ref(false)
const exportError = ref('')
const activeExportScope = ref('')
const activeExportScopeNote = ref('')

watch(activeMonitoringTab, tab => {
  exportReportType.value = tab === 'para-teachers' ? 'para_teachers' : tab
})

const exportScope = computed(() => {
  const type = exportReportType.value
  if (type === 'assessment') {
    return assessmentId.value
      ? 'Selected assessment'
      : 'Select an assessment in Assessment Reports to export.'
  }

  const parts = [
    `Academic year: ${props.academicYear?.name ?? 'selected year'}`,
  ]
  if (props.filters.startDate || props.filters.endDate) {
    parts.push(
      `Dates: ${props.filters.startDate || 'start'} to ${props.filters.endDate || 'end'}`,
    )
  } else {
    parts.push('Dates: all dates in the selected year')
  }

  if (['sessions', 'attendance', 'delivery', 'engagement', 'tlm', 'evidence', 'schools', 'classes', 'students', 'para_teachers'].includes(type)) {
    const school = props.schools.find(item => item.id === props.filters.schoolId)
    parts.push(
      `School: ${school?.school_name ?? (props.filters.schoolId ? 'selected school' : 'all authorized schools')}`,
    )
  }

  if (['sessions', 'attendance', 'delivery', 'engagement', 'tlm', 'evidence', 'classes', 'students'].includes(type)) {
    const division = props.classDivisions.find(
      item => item.id === props.filters.classDivisionId,
    )
    parts.push(
      `Class/division: ${division
        ? `Class ${division.class_level} ${division.division}`
        : props.filters.classDivisionId
          ? 'selected class/division'
          : 'all classes'}`,
    )
  }

  if (['sessions', 'delivery', 'engagement', 'tlm'].includes(type)) {
    const paraTeacher = props.paraTeachers.find(
      item => item.para_teacher_id === props.filters.paraTeacherId,
    )
    parts.push(
      `Para-Teacher: ${paraTeacher?.para_teacher_name ?? (props.filters.paraTeacherId ? 'selected Para-Teacher' : 'all Para-Teachers')}`,
    )
  }

  const groupBy = selectedGroupBy(type)
  if (groupBy) parts.push(`Grouped by: ${groupBy.replaceAll('_', ' ')}`)
  return parts.join(' · ')
})

const exportScopeNote = computed(() => {
  const type = exportReportType.value
  if (type === 'assessment') {
    return 'PDF and Excel include assessment analysis, baseline/endline comparison and midline status; CSV contains the clean student-results table.'
  }
  if (type === 'attendance') {
    return 'Para-Teacher, student search/selection, and page controls are not applied to this export.'
  }
  if (type === 'evidence') {
    const notes = [
      'Photos are embedded in PDF and Excel downloads; CSV contains evidence rows without images.',
    ]
    if (props.filters.paraTeacherId) {
      notes.push('The Para-Teacher filter is not applied.')
    }
    return notes.join(' ')
  }
  if (['schools', 'classes', 'students', 'para_teachers'].includes(type)) {
    const notes = ['Monitoring search and pagination are not applied.']
    if (type === 'students') {
      notes.push('Student detail selection is not applied.')
    }
    if (props.filters.paraTeacherId) {
      notes.push('The Para-Teacher filter is not applied.')
    }
    if (
      ['schools', 'para_teachers'].includes(type) &&
      props.filters.classDivisionId
    ) {
      notes.push('The class/division filter is not applied.')
    }
    notes.push('The export includes the complete matching server-side scope.')
    return notes.join(' ')
  }
  return ''
})

function selectedGroupBy(type: ReportExportType): ReportingGroup | AttendanceGroup | undefined {
  if (type === 'attendance') return exportGroupings.value.attendance
  if (type === 'delivery') return exportGroupings.value.delivery
  if (type === 'engagement') return exportGroupings.value.engagement
  if (type === 'tlm') return exportGroupings.value.tlm
  return undefined
}

async function downloadReport(): Promise<void> {
  if (!props.canExport || isExporting.value) return
  if (exportReportType.value === 'assessment' && !assessmentId.value) {
    exportError.value = 'Select an assessment in Assessment Reports before exporting.'
    return
  }

  activeExportScope.value = exportScope.value
  activeExportScopeNote.value = exportScopeNote.value
  isExporting.value = true
  exportError.value = ''
  try {
    const result = await exportReport({
      reportType: exportReportType.value,
      format: exportFormat.value,
      filters: props.filters,
      groupBy: selectedGroupBy(exportReportType.value),
      assessmentId: assessmentId.value || undefined,
    })
    const filename =
      result.filename ?? `${exportReportType.value}-report.${exportFormat.value}`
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
      : 'Unable to export the selected report.'
  } finally {
    isExporting.value = false
  }
}

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : numberFormat.format(value)
}

function setStartDate(event: Event): void {
  emit('update:startDate', (event.target as HTMLInputElement).value)
}

function setEndDate(event: Event): void {
  emit('update:endDate', (event.target as HTMLInputElement).value)
}

function setSchool(event: Event): void {
  emit('update:schoolId', (event.target as HTMLSelectElement).value)
}

function setClassDivision(event: Event): void {
  emit('update:classDivisionId', (event.target as HTMLSelectElement).value)
}

function setParaTeacher(event: Event): void {
  emit('update:paraTeacherId', (event.target as HTMLSelectElement).value)
}
</script>

<template>
  <div class="reports-page">
    <header class="reports-heading">
      <div>
        <p class="reports-eyebrow">Project Vigyan</p>
        <h2>Reporting &amp; Monitoring</h2>
        <p class="reports-intro">
          Programme reporting from production records
          <template v-if="academicYear"> for {{ academicYear.name }}</template>.
        </p>
      </div>
      <span class="reports-period">
        {{ academicYear?.name ?? 'Academic year unavailable' }}
      </span>
    </header>

    <nav v-if="filters.academicYearId" class="reports-nav" aria-label="Report categories">
      <a href="#report-delivery">Delivery</a>
      <a href="#report-attendance">Attendance</a>
      <a href="#report-engagement">Engagement</a>
      <a href="#report-tlm">TLM</a>
      <a href="#report-evidence-assessment">Evidence &amp; Assessment</a>
      <a href="#report-assessment-detail">Assessment Reports</a>
      <a href="#report-monitoring">Monitoring</a>
      <a href="#report-monthly-management">Monthly Management</a>
    </nav>

    <section class="reports-filters" aria-labelledby="reports-filters-title">
      <div class="reports-filters__heading">
        <div>
          <h3 id="reports-filters-title">Report filters</h3>
          <p>Academic year is selected in the page header.</p>
        </div>
        <button type="button" class="reports-clear" @click="emit('clear-filters')">
          Clear filters
        </button>
      </div>

      <div class="reports-filter-grid">
        <label>
          <span>Start date</span>
          <input
            type="date"
            :value="filters.startDate ?? ''"
            :min="academicYear?.start_date"
            :max="filters.endDate || academicYear?.end_date"
            :disabled="!filters.academicYearId"
            @change="setStartDate"
          />
        </label>
        <label>
          <span>End date</span>
          <input
            type="date"
            :value="filters.endDate ?? ''"
            :min="filters.startDate || academicYear?.start_date"
            :max="academicYear?.end_date"
            :disabled="!filters.academicYearId"
            @change="setEndDate"
          />
        </label>
        <label>
          <span>School</span>
          <select
            :value="filters.schoolId ?? ''"
            :disabled="isLoadingFilters"
            @change="setSchool"
          >
            <option value="">All authorized schools</option>
            <option v-for="school in schools" :key="school.id" :value="school.id">
              {{ school.school_name }}
            </option>
          </select>
        </label>
        <label>
          <span>Class / Division</span>
          <select
            :value="filters.classDivisionId ?? ''"
            :disabled="!filters.schoolId || isLoadingFilters"
            @change="setClassDivision"
          >
            <option value="">All classes</option>
            <option
              v-for="division in classDivisions"
              :key="division.id"
              :value="division.id"
            >
              Class {{ division.class_level }} – {{ division.division }}
            </option>
          </select>
        </label>
        <label>
          <span>Para-teacher</span>
          <select
            :value="filters.paraTeacherId ?? ''"
            :disabled="isLoading || !paraTeachers.length"
            @change="setParaTeacher"
          >
            <option value="">All para-teachers</option>
            <option
              v-for="teacher in paraTeachers"
              :key="teacher.para_teacher_id"
              :value="teacher.para_teacher_id"
            >
              {{ teacher.para_teacher_name || teacher.para_teacher_code || 'Unnamed para-teacher' }}
            </option>
          </select>
        </label>
      </div>

      <p v-if="filters.paraTeacherId" class="reports-filter-note">
        Para-teacher selection filters delivery, engagement, TLM and delivery trend.
        Attendance, evidence and assessment summaries are not filtered by para-teacher.
      </p>
      <p
        v-if="filterOptionsError || dateRangeError || paraTeacherOptionsError"
        class="reports-error"
        role="alert"
      >
        {{
          [filterOptionsError, dateRangeError, paraTeacherOptionsError]
            .filter(Boolean)
            .join(' ')
        }}
      </p>
    </section>

    <p v-if="!filters.academicYearId" class="reports-state" role="status">
      Select an academic year in the page header to load reporting data.
    </p>

    <template v-else>
    <section v-if="canExport" class="reports-section reports-export" aria-labelledby="report-export-title">
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">download</span>
        <div>
          <h3 id="report-export-title">Export report</h3>
          <p>Download the complete server-side report scope using supported filters.</p>
        </div>
      </div>

      <div class="reports-export__controls">
        <label>
          <span>Report type</span>
          <select v-model="exportReportType" :disabled="isExporting">
            <option v-for="type in exportTypes" :key="type.value" :value="type.value">
              {{ type.label }}
            </option>
          </select>
        </label>
        <label>
          <span>Format</span>
          <select v-model="exportFormat" :disabled="isExporting">
            <option v-for="format in exportFormats" :key="format.value" :value="format.value">
              {{ format.label }}
            </option>
          </select>
        </label>
        <button
          type="button"
          class="reports-export__button"
          :disabled="isExporting || (exportReportType === 'assessment' && !assessmentId)"
          @click="downloadReport"
        >
          {{ isExporting ? 'Preparing export…' : 'Download report' }}
        </button>
      </div>

      <p class="reports-export__scope">
        <strong>Export scope:</strong>
        {{ isExporting ? activeExportScope : exportScope }}
      </p>
      <p
        v-if="isExporting ? activeExportScopeNote : exportScopeNote"
        class="reports-filter-note"
      >
        {{ isExporting ? activeExportScopeNote : exportScopeNote }}
      </p>
      <p v-if="exportReportType === 'assessment' && !assessmentId" class="reports-state">
        Select an assessment in Assessment Reports to enable this export.
      </p>
      <p v-if="isExporting" class="reports-state" role="status">
        Preparing the {{ exportFormat.toUpperCase() }} download…
      </p>
      <p v-if="exportError" class="reports-error" role="alert">
        {{ exportError }}
      </p>
    </section>

    <section id="report-delivery" class="reports-section" aria-labelledby="report-delivery-title">
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">school</span>
        <div>
          <h3 id="report-delivery-title">Delivery</h3>
          <p>Session status, recorded teaching time and monthly trajectory.</p>
        </div>
      </div>

      <p v-if="isLoading && !deliveryReport" class="reports-state" role="status">
        Loading delivery summary…
      </p>
      <p v-else-if="reportingErrors.delivery" class="reports-state reports-error" role="alert">
        {{ reportingErrors.delivery }}
      </p>
      <p
        v-else-if="deliveryReport && deliveryReport.total_sessions === 0"
        class="reports-state"
      >
        No production sessions in this reporting period.
      </p>
      <p v-else-if="!deliveryReport" class="reports-state">
        No delivery summary is available for this reporting period.
      </p>

      <div
        v-if="deliveryReport && deliveryReport.total_sessions > 0 && !reportingErrors.delivery"
        class="reports-summary-grid"
      >
        <ManagementMetricCard
          label="Session Delivery"
          icon="school"
          icon-tone="accent"
          :value="`${formatCount(deliveryReport.completed_sessions)} / ${formatCount(deliveryReport.total_sessions)}`"
          badge-text="Completed / Total"
          badge-tone="accent"
          description="Completed production sessions out of total production sessions"
          :footer-items="[
            { label: 'Planned', value: formatCount(deliveryReport.planned_sessions) },
            { label: 'In progress', value: formatCount(deliveryReport.in_progress_sessions) },
            { label: 'Cancelled', value: formatCount(deliveryReport.cancelled_sessions) },
          ]"
        />
        <ManagementMetricCard
          label="Teaching Hours"
          icon="schedule"
          icon-tone="accent"
          :value="formatCount(deliveryReport.teaching_hours)"
          denominator="hrs"
          badge-text="Recorded"
          badge-tone="neutral"
          description="Total recorded duration of completed sessions"
          :footer-items="[
            {
              label: 'Sessions with duration',
              value: formatCount(deliveryReport.completed_sessions_with_duration),
            },
            {
              label: 'Average duration',
              value: deliveryReport.average_completed_duration_minutes == null
                ? '—'
                : `${formatCount(deliveryReport.average_completed_duration_minutes)} min`,
            },
          ]"
        />
      </div>

      <DeliveryTrajectoryChart
        :items="deliveryTrend"
        :start-date="academicYear?.start_date ?? ''"
        :end-date="academicYear?.end_date ?? ''"
        :filter-start-date="filters.startDate ?? ''"
        :filter-end-date="filters.endDate ?? ''"
        :loading="isLoading"
        :error="reportingErrors.trend"
      />
      <h4 class="reports-detail-heading">Grouped delivery results</h4>
      <DeliveryGroupedReport
        :filters="filters"
        :summary="deliveryReport"
        :summary-loading="isLoading"
        :summary-error="reportingErrors.delivery"
        @update:group-by="exportGroupings.delivery = $event"
      />
    </section>

    <section id="report-attendance" class="reports-section" aria-labelledby="report-attendance-title">
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">how_to_reg</span>
        <div>
          <h3 id="report-attendance-title">Attendance</h3>
          <p>Record-weighted attendance summary for the selected scope.</p>
        </div>
      </div>
      <AttendanceAnalysisChart
        :report="attendanceReport"
        :loading="isLoading"
        :error="reportingErrors.attendance"
      />
      <h4 class="reports-detail-heading">Grouped attendance results</h4>
      <AttendanceGroupedReport
        :filters="filters"
        :summary="attendanceReport"
        :summary-loading="isLoading"
        :summary-error="reportingErrors.attendance"
        @update:group-by="exportGroupings.attendance = $event"
      />
    </section>

    <section id="report-engagement" class="reports-section" aria-labelledby="report-engagement-title">
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">psychology</span>
        <div>
          <h3 id="report-engagement-title">Engagement</h3>
          <p>Recorded session scores and score distribution.</p>
        </div>
      </div>
      <EngagementDistributionChart
        :report="engagementReport"
        :loading="isLoading"
        :error="reportingErrors.engagement"
      />
      <h4 class="reports-detail-heading">Grouped engagement results</h4>
      <EngagementGroupedReport
        :filters="filters"
        :summary="engagementReport"
        :summary-loading="isLoading"
        :summary-error="reportingErrors.engagement"
        @update:group-by="exportGroupings.engagement = $event"
      />
    </section>

    <section id="report-tlm" class="reports-section" aria-labelledby="report-tlm-title">
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">inventory_2</span>
        <div>
          <h3 id="report-tlm-title">Teaching-Learning Materials</h3>
          <p>Recorded use, explicit N/A and missing TLM entries.</p>
        </div>
      </div>

      <p v-if="isLoading && !tlmReport" class="reports-state" role="status">
        Loading TLM summary…
      </p>
      <p v-else-if="reportingErrors.tlm" class="reports-state reports-error" role="alert">
        {{ reportingErrors.tlm }}
      </p>
      <p v-else-if="tlmReport && tlmReport.eligible_sessions === 0" class="reports-state">
        No eligible production sessions in this reporting period.
      </p>
      <p v-else-if="!tlmReport" class="reports-state">
        No TLM summary is available for this reporting period.
      </p>
      <div
        v-else-if="tlmReport"
        class="reports-summary-grid reports-summary-grid--single"
      >
        <ManagementMetricCard
          label="TLM Recording Completeness"
          icon="inventory_2"
          icon-tone="terra"
          :value="`${tlmReport.recording_completeness_percentage.toFixed(1)}%`"
          badge-text="Recorded / N/A"
          badge-tone="neutral"
          description="Eligible sessions with TLM recorded or explicitly marked not applicable"
          :footer-items="[
            { label: 'Sessions with TLM', value: formatCount(tlmReport.sessions_with_tlm) },
            { label: 'Explicit N/A', value: formatCount(tlmReport.explicit_na_sessions) },
            { label: 'Missing recording', value: formatCount(tlmReport.missing_tlm_sessions) },
            { label: 'Eligible sessions', value: formatCount(tlmReport.eligible_sessions) },
          ]"
        />
      </div>
      <h4 class="reports-detail-heading">Grouped TLM results</h4>
      <TlmGroupedReport
        :filters="filters"
        :summary="tlmReport"
        :summary-loading="isLoading"
        :summary-error="reportingErrors.tlm"
        @update:group-by="exportGroupings.tlm = $event"
      />
    </section>

    <section
      id="report-evidence-assessment"
      class="reports-section"
      aria-labelledby="report-evidence-assessment-title"
    >
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">fact_check</span>
        <div>
          <h3 id="report-evidence-assessment-title">Evidence &amp; Assessment Overview</h3>
          <p>Evidence coverage and academic-year assessment progress.</p>
        </div>
      </div>

      <p v-if="isLoading && evidenceCoverageStats == null" class="reports-state" role="status">
        Loading evidence coverage…
      </p>
      <p v-else-if="classMonitoringError" class="reports-state reports-error" role="alert">
        {{ classMonitoringError }}
      </p>
      <p
        v-else-if="evidenceCoverageStats && evidenceCoverageStats.eligible === 0"
        class="reports-state"
      >
        No completed sessions are eligible for evidence in this reporting period.
      </p>
      <ManagementMetricCard
        v-else-if="evidenceCoverageStats?.percentage != null"
        label="Evidence Coverage"
        icon="fact_check"
        icon-tone="terra"
        :value="`${evidenceCoverageStats.percentage.toFixed(1)}%`"
        badge-text="Evidence recorded"
        badge-tone="neutral"
        description="Completed sessions with evidence as a percentage of eligible completed sessions"
        :footer-items="[
          { label: 'Sessions with evidence', value: formatCount(evidenceCoverageStats.withEvidence) },
          { label: 'Eligible completed', value: formatCount(evidenceCoverageStats.eligible) },
        ]"
      />

      <p v-if="filters.paraTeacherId" class="reports-filter-note">
        Assessment summaries are not filtered by para-teacher.
      </p>
      <AssessmentProgressSummary
        :items="classMonitoringItems"
        :loading="isLoading"
        :error="classMonitoringError"
        :para-teacher-selected="!!filters.paraTeacherId"
      />
    </section>

    <section
      id="report-assessment-detail"
      class="reports-section"
      aria-labelledby="report-assessment-detail-title"
    >
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">assignment</span>
        <div>
          <h3 id="report-assessment-detail-title">Assessment Reports</h3>
          <p>Assessment results, import quality, baseline/endline comparison and midline progress.</p>
        </div>
      </div>
      <AssessmentReporting
        :filters="filters"
        @update:assessment-id="assessmentId = $event"
      />
    </section>

    <section
      id="report-monitoring"
      class="reports-section"
      aria-labelledby="report-monitoring-title"
    >
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">monitoring</span>
        <div>
          <h3 id="report-monitoring-title">Monitoring Reports</h3>
          <p>School, class/division, student and Para-Teacher monitoring data.</p>
        </div>
      </div>
      <MonitoringReports
        :filters="filters"
        :class-items="classMonitoringItems"
        :class-loading="isLoading"
        :class-error="classMonitoringError"
        @update:active-tab="activeMonitoringTab = $event"
      />
    </section>

    <section
      id="report-monthly-management"
      class="reports-section"
      aria-labelledby="report-monthly-management-title"
    >
      <div class="reports-section__heading">
        <span class="material-symbols-outlined" aria-hidden="true">calendar_month</span>
        <div>
          <h3 id="report-monthly-management-title">Monthly Management</h3>
          <p>Consolidated snapshot for a calendar month within an academic year.</p>
        </div>
      </div>
      <MonthlyManagementReport
        :can-export="canExport"
        :academic-years="academicYears"
        :initial-academic-year-id="filters.academicYearId"
        :schools="schools"
        :is-loading-academic-years="isLoadingAcademicYears"
        :is-loading-schools="isLoadingFilters"
      />
    </section>
    </template>
  </div>
</template>

<style scoped>
.reports-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-width: 0;
  color: var(--ov-text-primary);
}

.reports-heading,
.reports-filters,
.reports-section {
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--ov-border);
  border-radius: 10px;
  background: var(--ov-bg-surface);
  box-shadow: 0 1px 2px rgba(20, 30, 24, 0.04);
}

.reports-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.reports-eyebrow {
  margin: 0 0 5px;
  color: var(--ov-brand);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.reports-heading h2 {
  margin: 0;
  font-size: clamp(20px, 3vw, 28px);
  letter-spacing: -0.03em;
}

.reports-intro,
.reports-period,
.reports-section__heading p,
.reports-filters__heading p,
.reports-filter-note {
  color: var(--ov-text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.reports-intro {
  margin: 6px 0 0;
}

.reports-period {
  flex-shrink: 0;
  padding: 6px 10px;
  border-radius: 6px;
  background: var(--ov-bg-surface-subtle);
}

.reports-nav {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding: 2px 0;
}

.reports-nav a {
  flex-shrink: 0;
  padding: 8px 12px;
  border: 1px solid var(--ov-border);
  border-radius: 999px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-secondary);
  font-size: 12px;
  text-decoration: none;
}

.reports-nav a:hover,
.reports-nav a:focus-visible {
  border-color: var(--ov-brand);
  color: var(--ov-brand);
}

.reports-filters__heading,
.reports-section__heading {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.reports-filters__heading {
  justify-content: space-between;
  margin-bottom: 14px;
}

.reports-filters__heading h3,
.reports-section__heading h3 {
  margin: 0;
  font-size: 15px;
}

.reports-filters__heading p,
.reports-section__heading p {
  margin: 4px 0 0;
}

.reports-detail-heading {
  margin: 4px 0 -4px;
  color: var(--ov-text-primary);
  font-size: 13px;
}

.reports-clear {
  border: 0;
  padding: 6px 8px;
  background: transparent;
  color: var(--ov-brand);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.reports-filter-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.reports-filter-grid label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  color: var(--ov-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.reports-filter-grid input,
.reports-filter-grid select {
  width: 100%;
  min-height: 38px;
  padding: 7px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
  font-size: 12px;
}

.reports-filter-grid input:focus-visible,
.reports-filter-grid select:focus-visible,
.reports-clear:focus-visible {
  outline: 2px solid var(--ov-brand);
  outline-offset: 2px;
}

.reports-filter-note,
.reports-error {
  margin: 12px 0 0;
}

.reports-error {
  color: #b42318;
  font-size: 12px;
}

.reports-section {
  display: flex;
  flex-direction: column;
  gap: 14px;
  scroll-margin-top: 96px;
}

.reports-section__heading {
  align-items: center;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--ov-border-subtle);
}

.reports-section__heading > .material-symbols-outlined {
  color: var(--ov-brand);
  font-size: 21px;
}

.reports-summary-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.reports-summary-grid--single {
  grid-template-columns: minmax(0, 1fr);
}

.reports-export__controls {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  align-items: end;
  gap: 12px;
}

.reports-export__controls label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  color: var(--ov-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.reports-export__controls select {
  width: 100%;
  min-height: 38px;
  padding: 7px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
  font-size: 12px;
}

.reports-export__button {
  min-height: 38px;
  padding: 8px 14px;
  border: 1px solid var(--ov-brand);
  border-radius: 6px;
  background: var(--ov-brand);
  color: #fff;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.reports-export__button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.reports-export__scope {
  margin: 0;
  color: var(--ov-text-secondary);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.reports-state {
  margin: 0;
  color: var(--ov-text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.reports-error {
  color: #b42318;
}

@media (max-width: 900px) {
  .reports-filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 600px) {
  .reports-page {
    gap: 14px;
  }

  .reports-heading,
  .reports-filters,
  .reports-section {
    padding: 14px;
  }

  .reports-heading {
    flex-direction: column;
  }

  .reports-filter-grid,
  .reports-summary-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .reports-filters__heading {
    align-items: flex-start;
  }
}
</style>
