<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  getClassesReport,
  getParaTeacherMonitoring,
  getSchoolMonitoring,
  getStudentMonitoring,
  getStudentMonitoringDetail,
  type ClassMonitoringItem,
  type MonitoringAttentionFlag,
  type ParaTeacherMonitoringItem,
  type ReportingFilters,
  type SchoolMonitoringItem,
  type StudentMonitoringAssessment,
  type StudentMonitoringItem,
} from '../../../services/reporting'

type MonitoringTab = 'schools' | 'classes' | 'students' | 'para-teachers'

const props = defineProps<{
  filters: ReportingFilters
  classItems: ClassMonitoringItem[]
  classLoading: boolean
  classError: string
}>()
const emit = defineEmits<{
  'update:activeTab': [value: MonitoringTab]
}>()

const tabs: { value: MonitoringTab; label: string }[] = [
  { value: 'schools', label: 'Schools' },
  { value: 'classes', label: 'Classes / Divisions' },
  { value: 'students', label: 'Students' },
  { value: 'para-teachers', label: 'Para-Teachers' },
]

const activeTab = ref<MonitoringTab>('schools')
const query = ref('')
const studentSearch = ref('')
const studentPage = ref(0)
const studentLimit = ref(100)
const schools = ref<SchoolMonitoringItem[]>([])
const paraTeachers = ref<ParaTeacherMonitoringItem[]>([])
const students = ref<StudentMonitoringItem[]>([])
const totalStudents = ref(0)
const selectedStudentId = ref('')
const studentDetail = ref<StudentMonitoringItem | null>(null)
const isLoading = ref(false)
const error = ref('')
const studentDetailLoading = ref(false)
const studentDetailError = ref('')
const classRetryItems = ref<ClassMonitoringItem[] | null>(null)
const classRetryLoading = ref(false)
const classRetryError = ref('')
let requestId = 0
let detailRequestId = 0
let lastRequestKey = ''
let lastResultTab: MonitoringTab | null = null

const supportedFilters = computed<ReportingFilters>(() => ({
  academicYearId: props.filters.academicYearId,
  startDate: props.filters.startDate,
  endDate: props.filters.endDate,
  schoolId: props.filters.schoolId,
  classDivisionId: props.filters.classDivisionId,
}))

const schoolKey = computed(() => JSON.stringify([
  props.filters.academicYearId,
  props.filters.startDate,
  props.filters.endDate,
  props.filters.schoolId,
]))
const classKey = computed(() => JSON.stringify([
  props.filters.academicYearId,
  props.filters.startDate,
  props.filters.endDate,
  props.filters.schoolId,
  props.filters.classDivisionId,
]))
const studentFilterKey = computed(() => classKey.value)
const paraTeacherKey = computed(() => schoolKey.value)

watch(activeTab, tab => {
  emit('update:activeTab', tab)
})

const classRows = computed(() => classRetryItems.value ?? props.classItems)
const classLoading = computed(() => props.classLoading || classRetryLoading.value)
const classError = computed(() =>
  classRetryItems.value !== null ? classRetryError.value : props.classError,
)

const visibleSchools = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  return schools.value.filter(item =>
    !term ||
    item.school_name.toLocaleLowerCase().includes(term) ||
    item.school_code.toLocaleLowerCase().includes(term),
  )
})

const visibleClasses = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  return classRows.value.filter(item =>
    !term ||
    item.school_name.toLocaleLowerCase().includes(term) ||
    item.school_code.toLocaleLowerCase().includes(term) ||
    `class ${item.class_level} ${item.division}`.toLocaleLowerCase().includes(term),
  )
})

const visibleParaTeachers = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  return paraTeachers.value.filter(item =>
    !term ||
    (item.para_teacher_name ?? '').toLocaleLowerCase().includes(term) ||
    (item.para_teacher_code ?? '').toLocaleLowerCase().includes(term) ||
    item.school_name.toLocaleLowerCase().includes(term) ||
    item.school_code.toLocaleLowerCase().includes(term),
  )
})

const selectedStudent = computed(() =>
  students.value.find(item => item.student_id === selectedStudentId.value) ?? null,
)

function requestKey(tab: MonitoringTab): string {
  if (tab === 'schools') return schoolKey.value
  if (tab === 'classes') return classKey.value
  if (tab === 'students') {
    return JSON.stringify([studentFilterKey.value, studentSearch.value.trim(), studentPage.value, studentLimit.value])
  }
  return paraTeacherKey.value
}

function activeFilterKey(tab: MonitoringTab): string {
  if (tab === 'schools') return schoolKey.value
  if (tab === 'classes') return classKey.value
  if (tab === 'students') return studentFilterKey.value
  return paraTeacherKey.value
}

function clearStudentDetail(): void {
  detailRequestId += 1
  selectedStudentId.value = ''
  studentDetail.value = null
  studentDetailError.value = ''
  studentDetailLoading.value = false
}

watch(classKey, () => {
  classRetryItems.value = null
  classRetryError.value = ''
  if (activeTab.value === 'classes') requestId += 1
})

watch(
  () => [activeTab.value, activeFilterKey(activeTab.value)] as const,
  ([tab, key], previous) => {
    const filtersChanged =
      previous !== undefined && tab === previous[0] && key !== previous[1]
    requestId += 1
    lastRequestKey = ''
    lastResultTab = null
    error.value = ''
    query.value = ''
    classRetryLoading.value = false
    if (filtersChanged && tab === 'students') studentPage.value = 0
    clearStudentDetail()
    if (tab !== 'classes') void loadActive()
  },
  { immediate: true },
)

async function loadActive(force = false): Promise<void> {
  const tab = activeTab.value
  if (!props.filters.academicYearId) {
    isLoading.value = false
    error.value = ''
    return
  }

  if (tab === 'classes') {
    isLoading.value = false
    error.value = ''
    return
  }

  const key = requestKey(tab)
  if (!force && key === lastRequestKey && tab === lastResultTab) return

  const id = ++requestId
  lastRequestKey = key
  lastResultTab = tab
  isLoading.value = true
  error.value = ''

  try {
    if (tab === 'schools') {
      const result = await getSchoolMonitoring(supportedFilters.value)
      if (id !== requestId || activeTab.value !== tab) return
      schools.value = result.items
    } else if (tab === 'para-teachers') {
      const result = await getParaTeacherMonitoring(supportedFilters.value)
      if (id !== requestId || activeTab.value !== tab) return
      paraTeachers.value = result.items
    } else {
      const result = await getStudentMonitoring(supportedFilters.value, {
        search: studentSearch.value,
        offset: studentPage.value * studentLimit.value,
        limit: studentLimit.value,
      })
      if (id !== requestId || activeTab.value !== tab) return
      students.value = result.items
      totalStudents.value = result.total_students
      clearStudentDetail()
    }
  } catch (cause) {
    if (id !== requestId || activeTab.value !== tab) return
    error.value = cause instanceof Error
      ? cause.message
      : 'Unable to load monitoring data.'
    if (tab === 'schools') schools.value = []
    else if (tab === 'para-teachers') paraTeachers.value = []
    else {
      students.value = []
      totalStudents.value = 0
    }
    lastResultTab = null
  } finally {
    if (id === requestId && activeTab.value === tab) isLoading.value = false
  }
}

function submitStudentSearch(): void {
  studentPage.value = 0
  clearStudentDetail()
  lastResultTab = null
  void loadActive(true)
}

function changeStudentLimit(event: Event): void {
  studentLimit.value = Number((event.target as HTMLSelectElement).value)
  studentPage.value = 0
  clearStudentDetail()
  lastResultTab = null
  void loadActive(true)
}

function changeStudentPage(page: number): void {
  const lastPage = Math.max(0, Math.ceil(totalStudents.value / studentLimit.value) - 1)
  studentPage.value = Math.min(Math.max(0, page), lastPage)
  clearStudentDetail()
  lastResultTab = null
  void loadActive(true)
}

async function openStudentDetail(student: StudentMonitoringItem): Promise<void> {
  const id = ++detailRequestId
  selectedStudentId.value = student.student_id
  studentDetail.value = null
  studentDetailError.value = ''
  studentDetailLoading.value = true

  try {
    const response = await getStudentMonitoringDetail(
      student.student_id,
      supportedFilters.value,
    )
    if (
      id !== detailRequestId ||
      selectedStudentId.value !== student.student_id ||
      activeTab.value !== 'students'
    ) return
    studentDetail.value = response.items[0] ?? null
    if (!studentDetail.value) {
      studentDetailError.value = 'No monitoring detail is available for this student.'
    }
  } catch (cause) {
    if (id !== detailRequestId) return
    studentDetailError.value = cause instanceof Error
      ? cause.message
      : 'Unable to load student detail.'
  } finally {
    if (id === detailRequestId) studentDetailLoading.value = false
  }
}

async function retryClassReport(): Promise<void> {
  const id = ++requestId
  classRetryLoading.value = true
  classRetryError.value = ''
  try {
    const result = await getClassesReport(supportedFilters.value)
    if (id !== requestId || activeTab.value !== 'classes') return
    classRetryItems.value = result.items
  } catch (cause) {
    if (id !== requestId || activeTab.value !== 'classes') return
    classRetryItems.value = []
    classRetryError.value = cause instanceof Error
      ? cause.message
      : 'Unable to reload class monitoring data.'
  } finally {
    if (id === requestId) classRetryLoading.value = false
  }
}

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : new Intl.NumberFormat('en-IN').format(value)
}

function formatPercentage(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(2)}%`
}

function attendancePercentage(
  attendance: { eligible_record_count: number; attendance_percentage: number } | null | undefined,
): string {
  return !attendance || !attendance.eligible_record_count
    ? '—'
    : formatPercentage(attendance.attendance_percentage)
}

function attendanceCount(
  attendance: { eligible_record_count: number; present_record_count: number; absent_record_count: number } | null | undefined,
  key: 'eligible_record_count' | 'present_record_count' | 'absent_record_count',
): string {
  return !attendance || !attendance.eligible_record_count
    ? '—'
    : formatCount(attendance[key])
}

function formatChange(value: number | null | undefined): string {
  if (value == null) return '—'
  return `${value > 0 ? '+' : ''}${value.toFixed(2)} pp`
}

function classLabel(item: { class_level: number; division: string }): string {
  return `Class ${item.class_level} · ${item.division}`
}

function attentionLabel(flag: MonitoringAttentionFlag): string {
  const labels: Record<string, string> = {
    COMPLETED_SESSION_MISSING_EVIDENCE: 'Completed session missing evidence',
    SESSION_MISSING_TLM_RECORD: 'Session missing TLM record',
  }
  return labels[flag.code] ?? flag.code
}

function clearStudentSelection(): void {
  clearStudentDetail()
}

function latestAssessment(item: StudentMonitoringItem): string {
  const assessment = item.assessment.latest
  return assessment
    ? `${assessment.assessment_type} · ${assessmentScore(assessment)}`
    : '—'
}

function assessmentScore(
  assessment: StudentMonitoringAssessment | null | undefined,
): string {
  if (!assessment) return '—'
  return assessment.is_absent
    ? 'Absent'
    : formatPercentage(assessment.percentage)
}

</script>

<template>
  <div class="monitoring">
    <nav class="monitoring-tabs" aria-label="Monitoring report views">
      <button
        v-for="tab in tabs"
        :key="tab.value"
        type="button"
        :aria-current="activeTab === tab.value ? 'page' : undefined"
        :class="{ 'is-active': activeTab === tab.value }"
        @click="activeTab = tab.value"
      >
        {{ tab.label }}
      </button>
    </nav>

    <p v-if="activeTab === 'schools' && (filters.classDivisionId || filters.paraTeacherId)" class="monitoring-note">
      School summaries support academic year, date range and school filters only; class and Para-Teacher filters are not applied.
    </p>
    <p v-else-if="activeTab === 'para-teachers' && (filters.classDivisionId || filters.paraTeacherId)" class="monitoring-note">
      Para-Teacher summaries support academic year, date range and school filters only. Class and Para-Teacher filters are not applied.
    </p>
    <p v-else-if="activeTab === 'classes' && filters.paraTeacherId" class="monitoring-note">
      Class summaries do not support the Para-Teacher filter.
    </p>
    <p v-else-if="activeTab === 'students' && filters.paraTeacherId" class="monitoring-note">
      Student monitoring does not support the Para-Teacher filter.
    </p>

    <p v-if="!filters.academicYearId" class="monitoring-state">
      Select an academic year to load monitoring reports.
    </p>
    <template v-else>
      <div v-if="activeTab !== 'students'" class="monitoring-toolbar">
        <label>
          <span>{{ activeTab === 'schools' ? 'Find a school' : activeTab === 'classes' ? 'Find a class or school' : 'Find a Para-Teacher or school' }}</span>
          <input
            v-model="query"
            type="search"
            :placeholder="activeTab === 'schools' ? 'School name or code' : activeTab === 'classes' ? 'School or class/division' : 'Name, code or school'"
          />
        </label>
        <button
          v-if="activeTab !== 'classes'"
          type="button"
          :disabled="isLoading"
          @click="loadActive(true)"
        >
          {{ isLoading ? 'Loading…' : 'Refresh' }}
        </button>
      </div>

      <form v-else class="monitoring-toolbar" @submit.prevent="submitStudentSearch">
        <label>
          <span>Search students</span>
          <input v-model="studentSearch" type="search" placeholder="Student name or code" />
        </label>
        <button type="submit" :disabled="isLoading">
          {{ isLoading ? 'Searching…' : 'Search' }}
        </button>
        <label class="page-size">
          <span>Rows per page</span>
          <select :value="studentLimit" @change="changeStudentLimit">
            <option :value="100">100</option>
            <option :value="250">250</option>
            <option :value="500">500</option>
          </select>
        </label>
      </form>

      <div v-if="activeTab !== 'classes' && isLoading" class="monitoring-state" role="status">
        Loading {{ activeTab === 'schools' ? 'school' : activeTab === 'students' ? 'student' : 'Para-Teacher' }} monitoring…
      </div>
      <div v-else-if="activeTab !== 'classes' && error" class="monitoring-error" role="alert">
        <span>{{ error }}</span>
        <button type="button" @click="loadActive(true)">Retry</button>
      </div>

      <template v-else-if="activeTab === 'schools' && !error">
        <p v-if="!visibleSchools.length" class="monitoring-state">
          {{ query ? 'No schools match this search.' : 'No school monitoring data is available for this scope.' }}
        </p>
        <div v-else class="monitoring-table-wrap">
          <table class="monitoring-table monitoring-table--wide">
            <thead>
              <tr>
                <th scope="col">School</th>
                <th scope="col">Active students</th>
                <th scope="col">Classes</th>
                <th scope="col">Para-Teachers</th>
                <th scope="col">Sessions completed / total</th>
                <th scope="col">Attendance (present / eligible)</th>
                <th scope="col">Attendance %</th>
                <th scope="col">Evidence (with / eligible)</th>
                <th scope="col">Evidence completeness</th>
                <th scope="col">Observations (total / pending / complete)</th>
                <th scope="col">Inspections (total / pending / complete)</th>
                <th scope="col">Baseline avg.</th>
                <th scope="col">Endline avg.</th>
                <th scope="col">Matched change</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in visibleSchools" :key="item.school_id">
                <th scope="row">{{ item.school_name }} <small>{{ item.school_code }}</small></th>
                <td>{{ formatCount(item.active_students) }}</td>
                <td>{{ formatCount(item.class_divisions) }}</td>
                <td>{{ formatCount(item.para_teachers) }}</td>
                <td>{{ formatCount(item.delivery.completed_sessions) }} / {{ formatCount(item.delivery.total_sessions) }}</td>
                <td>{{ attendanceCount(item.attendance, 'present_record_count') }} / {{ attendanceCount(item.attendance, 'eligible_record_count') }}</td>
                <td>{{ attendancePercentage(item.attendance) }}</td>
                <td>{{ formatCount(item.evidence.sessions_with_evidence) }} / {{ formatCount(item.evidence.eligible_completed_sessions) }}</td>
                <td>{{ formatPercentage(item.evidence.completeness_percentage) }}</td>
                <td>{{ formatCount(item.observations.classroom_observations) }} / {{ formatCount(item.observations.classroom_reports_pending) }} / {{ formatCount(item.observations.classroom_reports_complete) }}</td>
                <td>{{ formatCount(item.observations.stem_inspections) }} / {{ formatCount(item.observations.stem_reports_pending) }} / {{ formatCount(item.observations.stem_reports_complete) }}</td>
                <td>
                  {{ item.assessment.baseline?.class_level
                    ? `Class ${item.assessment.baseline.class_level} · `
                    : '' }}{{ formatPercentage(item.assessment.baseline?.average_percentage) }}
                </td>
                <td>
                  {{ item.assessment.endline?.class_level
                    ? `Class ${item.assessment.endline.class_level} · `
                    : '' }}{{ formatPercentage(item.assessment.endline?.average_percentage) }}
                </td>
                <td>{{ formatChange(item.assessment.longitudinal?.average_percentage_point_change) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-else-if="activeTab === 'classes'">
        <div v-if="classLoading" class="monitoring-state" role="status">Loading class monitoring…</div>
        <div v-else-if="classError" class="monitoring-error" role="alert">
          <span>{{ classError }}</span>
          <button type="button" :disabled="classRetryLoading" @click="retryClassReport">
            {{ classRetryLoading ? 'Retrying…' : 'Retry' }}
          </button>
        </div>
        <p v-else-if="!visibleClasses.length" class="monitoring-state">
          {{ query ? 'No classes match this search.' : 'No class/division monitoring data is available for this scope.' }}
        </p>
        <div v-else class="monitoring-table-wrap">
          <table class="monitoring-table monitoring-table--wide">
            <thead>
              <tr>
                <th scope="col">Class / School</th>
                <th scope="col">Status</th>
                <th scope="col">Active students</th>
                <th scope="col">Para-Teachers</th>
                <th scope="col">Attendance (present / eligible)</th>
                <th scope="col">Attendance %</th>
                <th scope="col">Evidence completeness</th>
                <th scope="col">Baseline / Endline average</th>
                <th scope="col">Matched change</th>
                <th scope="col">Observations (pending / complete)</th>
                <th scope="col">Inspections (pending / complete)</th>
                <th scope="col">Attention flags</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in visibleClasses" :key="item.class_division_id">
                <th scope="row">{{ item.school_name }} · {{ classLabel(item) }} <small>{{ item.school_code }}</small></th>
                <td>{{ item.status }}</td>
                <td>{{ formatCount(item.active_students) }}</td>
                <td>{{ formatCount(item.para_teachers) }}</td>
                <td>{{ attendanceCount(item.attendance, 'present_record_count') }} / {{ attendanceCount(item.attendance, 'eligible_record_count') }}</td>
                <td>{{ attendancePercentage(item.attendance) }}</td>
                <td>
                  {{ formatCount(item.evidence.sessions_with_evidence) }} /
                  {{ formatCount(item.evidence.eligible_completed_sessions) }}
                  · {{ formatPercentage(item.evidence.completeness_percentage) }}
                </td>
                <td>{{ formatPercentage(item.assessment.baseline?.average_percentage) }} / {{ formatPercentage(item.assessment.endline?.average_percentage) }}</td>
                <td>{{ formatChange(item.assessment.longitudinal?.average_percentage_point_change) }}</td>
                <td>{{ formatCount(item.observations.classroom_reports_pending) }} / {{ formatCount(item.observations.classroom_reports_complete) }}</td>
                <td>{{ formatCount(item.observations.stem_reports_pending) }} / {{ formatCount(item.observations.stem_reports_complete) }}</td>
                <td class="attention-cell">
                  <span v-if="!item.attention.length">—</span>
                  <span
                    v-for="(flag, index) in item.attention"
                    :key="`${flag.code}-${index}`"
                    class="attention-flag"
                  >
                    {{ attentionLabel(flag) }}: {{ formatCount(flag.count) }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-else-if="activeTab === 'students' && !error">
        <p v-if="!students.length && !isLoading" class="monitoring-state">
          {{ studentSearch ? 'No students match this search and scope.' : 'No student monitoring data is available for this scope.' }}
        </p>
        <div v-else-if="students.length" class="monitoring-table-wrap">
          <table class="monitoring-table">
            <thead>
              <tr>
                <th scope="col">Student</th>
                <th scope="col">School / Class</th>
                <th scope="col">Status</th>
                <th scope="col">Attendance</th>
                <th scope="col">Latest assessment</th>
                <th scope="col">Baseline</th>
                <th scope="col">Endline</th>
                <th scope="col">Change</th>
                <th scope="col">Detail</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in students" :key="item.student_id">
                <th scope="row">{{ item.student_name }} <small>{{ item.student_code }}</small></th>
                <td>{{ item.school_code }} · {{ classLabel(item) }}</td>
                <td>{{ item.status }}</td>
                <td>{{ attendancePercentage(item.attendance) }}</td>
                <td>{{ latestAssessment(item) }}</td>
                <td>{{ assessmentScore(item.assessment.baseline) }}</td>
                <td>{{ assessmentScore(item.assessment.endline) }}</td>
                <td>{{ formatChange(item.assessment.percentage_point_change) }}</td>
                <td>
                  <button type="button" class="monitoring-link" @click="openStudentDetail(item)">
                    View
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
          <div class="monitoring-pagination">
            <span>
              Showing {{ formatCount(totalStudents ? studentPage * studentLimit + 1 : 0) }}–{{
                formatCount(Math.min((studentPage + 1) * studentLimit, totalStudents))
              }} of {{ formatCount(totalStudents) }}
            </span>
            <button type="button" :disabled="studentPage === 0 || isLoading" @click="changeStudentPage(studentPage - 1)">
              Previous
            </button>
            <button type="button" :disabled="(studentPage + 1) * studentLimit >= totalStudents || isLoading" @click="changeStudentPage(studentPage + 1)">
              Next
            </button>
          </div>
        </div>

        <section v-if="selectedStudentId" class="student-detail" aria-labelledby="student-detail-title">
          <div class="student-detail-heading">
            <h4 id="student-detail-title">
              Student detail
              <template v-if="selectedStudent"> · {{ selectedStudent.student_name }} ({{ selectedStudent.student_code }})</template>
            </h4>
            <button type="button" class="monitoring-link" @click="clearStudentSelection">Close detail</button>
          </div>
          <p v-if="studentDetailLoading" class="monitoring-state" role="status">Loading student detail…</p>
          <div v-else-if="studentDetailError" class="monitoring-error" role="alert">
            <span>{{ studentDetailError }}</span>
            <button
              v-if="selectedStudent"
              type="button"
              @click="openStudentDetail(selectedStudent)"
            >
              Retry
            </button>
          </div>
          <template v-else-if="studentDetail">
            <p class="monitoring-note">
              {{ studentDetail.school_name }} · {{ classLabel(studentDetail) }} · {{ studentDetail.status }}
            </p>
            <div class="student-detail-grid">
              <article>
                <h5>Attendance</h5>
                <dl>
                  <div><dt>Eligible records</dt><dd>{{ attendanceCount(studentDetail.attendance, 'eligible_record_count') }}</dd></div>
                  <div><dt>Present records</dt><dd>{{ attendanceCount(studentDetail.attendance, 'present_record_count') }}</dd></div>
                  <div><dt>Absent records</dt><dd>{{ attendanceCount(studentDetail.attendance, 'absent_record_count') }}</dd></div>
                  <div><dt>Record-weighted attendance</dt><dd>{{ attendancePercentage(studentDetail.attendance) }}</dd></div>
                </dl>
              </article>
              <article>
                <h5>Assessment results</h5>
                <dl>
                  <div><dt>Latest</dt><dd>{{ latestAssessment(studentDetail) }}</dd></div>
                  <div><dt>Baseline</dt><dd>{{ assessmentScore(studentDetail.assessment.baseline) }}</dd></div>
                  <div><dt>Endline</dt><dd>{{ assessmentScore(studentDetail.assessment.endline) }}</dd></div>
                  <div><dt>Percentage-point change</dt><dd>{{ formatChange(studentDetail.assessment.percentage_point_change) }}</dd></div>
                </dl>
                <p v-if="!studentDetail.assessment.latest && !studentDetail.assessment.baseline && !studentDetail.assessment.endline" class="monitoring-note">
                  No assessment result is available for this student and academic year.
                </p>
              </article>
            </div>
          </template>
        </section>
      </template>

      <template v-else-if="activeTab === 'para-teachers' && !error">
        <p v-if="!visibleParaTeachers.length" class="monitoring-state">
          {{ query ? 'No Para-Teachers match this search.' : 'No Para-Teacher monitoring data is available for this scope.' }}
        </p>
        <div v-else class="monitoring-table-wrap">
          <table class="monitoring-table monitoring-table--wide">
            <thead>
              <tr>
                <th scope="col">Para-Teacher / School</th>
                <th scope="col">Sessions completed / total</th>
                <th scope="col">Teaching hours</th>
                <th scope="col">Engagement average</th>
                <th scope="col">Scored / missing</th>
                <th scope="col">TLM used / N/A / missing</th>
                <th scope="col">Distinct TLMs</th>
                <th scope="col">TLM evidence</th>
                <th scope="col">Usage / recording completeness</th>
                <th scope="col">Observations (total / pending / complete)</th>
                <th scope="col">Inspections (total / pending / complete)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in visibleParaTeachers" :key="`${item.para_teacher_id}-${item.school_id}`">
                <th scope="row">
                  {{ item.para_teacher_name || 'Unnamed Para-Teacher' }}
                  <small>{{ item.para_teacher_code || 'Code unavailable' }} · {{ item.school_name }} ({{ item.school_code }})</small>
                </th>
                <td>{{ formatCount(item.completed_sessions) }} / {{ formatCount(item.total_sessions) }}</td>
                <td>{{ item.teaching_hours == null ? '—' : `${formatCount(item.teaching_hours)} hrs` }}</td>
                <td>{{ item.engagement?.average_engagement == null ? '—' : `${item.engagement.average_engagement.toFixed(2)} / 10` }}</td>
                <td>{{ formatCount(item.engagement?.scored_session_count) }} / {{ formatCount(item.engagement?.missing_engagement_count) }}</td>
                <td>{{ formatCount(item.tlm?.sessions_with_tlm) }} / {{ formatCount(item.tlm?.explicit_na_sessions) }} / {{ formatCount(item.tlm?.missing_tlm_sessions) }}</td>
                <td>{{ formatCount(item.tlm?.distinct_tlms_used) }}</td>
                <td>{{ formatCount(item.tlm?.sessions_with_tlm_evidence) }}</td>
                <td>{{ formatPercentage(item.tlm?.usage_coverage_percentage) }} / {{ formatPercentage(item.tlm?.recording_completeness_percentage) }}</td>
                <td>{{ formatCount(item.observations.classroom_observations) }} / {{ formatCount(item.observations.classroom_reports_pending) }} / {{ formatCount(item.observations.classroom_reports_complete) }}</td>
                <td>{{ formatCount(item.observations.stem_inspections) }} / {{ formatCount(item.observations.stem_reports_pending) }} / {{ formatCount(item.observations.stem_reports_complete) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.monitoring {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.monitoring-tabs {
  display: flex;
  gap: 7px;
  overflow-x: auto;
  padding: 2px 0;
}

.monitoring-tabs button {
  flex: 0 0 auto;
  padding: 8px 11px;
  border: 1px solid var(--ov-border);
  border-radius: 999px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-secondary);
  font: inherit;
  font-size: 11px;
  cursor: pointer;
}

.monitoring-tabs button.is-active {
  border-color: var(--ov-brand);
  background: var(--ov-brand);
  color: var(--ov-button-primary-text);
}

.monitoring-toolbar {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}

.monitoring-toolbar label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--ov-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.monitoring-toolbar input,
.monitoring-toolbar select {
  min-width: min(280px, 70vw);
  min-height: 36px;
  padding: 6px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
  font-size: 12px;
}

.monitoring-toolbar .page-size select {
  min-width: 86px;
}

.monitoring-toolbar button,
.monitoring-error button,
.monitoring-pagination button,
.monitoring-link {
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

.monitoring-toolbar button:disabled,
.monitoring-pagination button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.monitoring-note,
.monitoring-state {
  margin: 0;
  color: var(--ov-text-muted);
  font-size: 11px;
  line-height: 1.5;
}

.monitoring-error {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  color: #b42318;
  font-size: 12px;
}

.monitoring-table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 8px;
}

.monitoring-table {
  width: 100%;
  min-width: 1000px;
  border-collapse: collapse;
  color: var(--ov-text-primary);
  font-size: 11px;
}

.monitoring-table--wide {
  min-width: 1450px;
}

.monitoring-table th,
.monitoring-table td {
  padding: 9px 10px;
  border-bottom: 1px solid var(--ov-border-subtle);
  text-align: left;
  vertical-align: top;
  white-space: nowrap;
}

.monitoring-table thead th {
  position: sticky;
  top: 0;
  background: var(--ov-bg-surface-subtle);
  color: var(--ov-text-secondary);
  font-size: 10px;
  font-weight: 700;
}

.monitoring-table tbody tr:last-child th,
.monitoring-table tbody tr:last-child td {
  border-bottom: 0;
}

.monitoring-table tbody th {
  font-weight: 600;
}

.monitoring-table small {
  display: block;
  margin-top: 3px;
  color: var(--ov-text-muted);
  font-size: 10px;
  font-weight: 400;
}

.attention-cell {
  max-width: 250px;
  white-space: normal !important;
}

.attention-flag {
  display: block;
  margin-bottom: 4px;
}

.monitoring-pagination {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px;
  border-top: 1px solid var(--ov-border-subtle);
  color: var(--ov-text-muted);
  font-size: 11px;
}

.monitoring-pagination span {
  margin-right: auto;
}

.student-detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  border: 1px solid var(--ov-border);
  border-radius: 8px;
  background: var(--ov-bg-surface);
}

.student-detail-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.student-detail-heading h4 {
  margin: 0;
  font-size: 13px;
}

.student-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.student-detail-grid article {
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 7px;
}

.student-detail-grid h5 {
  margin: 0 0 10px;
  font-size: 12px;
}

.student-detail-grid dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 10px;
  margin: 0;
}

.student-detail-grid dt {
  color: var(--ov-text-muted);
  font-size: 10px;
}

.student-detail-grid dd {
  margin: 4px 0 0;
  font-size: 12px;
  font-weight: 600;
}

@media (max-width: 600px) {
  .student-detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
