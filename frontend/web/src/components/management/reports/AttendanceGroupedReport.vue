<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  getAttendanceReport,
  searchReportStudents,
  type AttendanceGroup,
  type AttendanceReportItem,
  type ReportingFilters,
  type StudentReportOption,
} from '../../../services/reporting'

const props = defineProps<{
  filters: ReportingFilters
  summary: AttendanceReportItem | null
  summaryLoading: boolean
  summaryError: string
}>()
const emit = defineEmits<{
  'update:groupBy': [value: AttendanceGroup]
}>()

const groups: { value: AttendanceGroup; label: string }[] = [
  { value: 'project', label: 'Project' },
  { value: 'school', label: 'School' },
  { value: 'class_division', label: 'Class / Division' },
  { value: 'student', label: 'Student' },
]

const groupBy = ref<AttendanceGroup>('school')
const offset = ref(0)
const limit = ref(100)
const studentId = ref('')
const selectedStudent = ref<StudentReportOption | null>(null)
const searchTerm = ref('')
const studentOptions = ref<StudentReportOption[]>([])
const isSearchingStudents = ref(false)
const studentSearchError = ref('')
const items = ref<AttendanceReportItem[]>([])
const totalGroups = ref(0)
const isLoading = ref(false)
const error = ref('')
let requestId = 0
let studentSearchRequestId = 0
let lastRequestKey = ''
let lastStudentSearchKey = ''

const apiFilters = computed<ReportingFilters>(() => ({
  academicYearId: props.filters.academicYearId,
  startDate: props.filters.startDate,
  endDate: props.filters.endDate,
  schoolId: props.filters.schoolId,
  classDivisionId: props.filters.classDivisionId,
}))

const filtersKey = computed(() => JSON.stringify(apiFilters.value))
const useProjectSummary = computed(
  () => groupBy.value === 'project' && !studentId.value,
)
const rows = computed(() =>
  useProjectSummary.value
    ? props.summary && props.summary.eligible_record_count > 0
      ? [props.summary]
      : []
    : items.value,
)
const loading = computed(() =>
  useProjectSummary.value ? props.summaryLoading : isLoading.value,
)
const reportError = computed(() =>
  useProjectSummary.value ? props.summaryError : error.value,
)
const resultCount = computed(() =>
  useProjectSummary.value
    ? rows.value.length
    : totalGroups.value,
)
const hasNextPage = computed(
  () => offset.value + limit.value < totalGroups.value,
)

watch(
  filtersKey,
  () => {
    requestId += 1
    studentSearchRequestId += 1
    offset.value = 0
    studentId.value = ''
    selectedStudent.value = null
    studentOptions.value = []
    isSearchingStudents.value = false
    studentSearchError.value = ''
    isLoading.value = false
    lastRequestKey = ''
    lastStudentSearchKey = ''
    if (!useProjectSummary.value) void loadReport()
  },
  { immediate: true },
)

watch(groupBy, value => {
  emit('update:groupBy', value)
  offset.value = 0
  void loadReport()
})

function buildRequestKey(): string {
  return JSON.stringify([
    filtersKey.value,
    groupBy.value,
    studentId.value,
    offset.value,
    limit.value,
  ])
}

async function loadReport(force = false): Promise<void> {
  if (useProjectSummary.value) {
    requestId += 1
    items.value = []
    totalGroups.value = 0
    isLoading.value = false
    error.value = ''
    lastRequestKey = ''
    return
  }

  const key = buildRequestKey()
  if (!force && key === lastRequestKey) return
  lastRequestKey = key
  const id = ++requestId
  isLoading.value = true
  error.value = ''

  try {
    const result = await getAttendanceReport(apiFilters.value, groupBy.value, {
      studentId: studentId.value || undefined,
      offset: offset.value,
      limit: limit.value,
    })
    if (id !== requestId) return
    items.value = result.items
    totalGroups.value = result.total_groups
  } catch (cause) {
    if (id !== requestId) return
    items.value = []
    totalGroups.value = 0
    error.value = cause instanceof Error
      ? cause.message
      : 'Unable to load attendance details.'
  } finally {
    if (id === requestId) isLoading.value = false
  }
}

async function findStudents(): Promise<void> {
  const search = searchTerm.value.trim()
  if (search.length < 2) {
    studentSearchError.value = 'Enter at least two characters to search.'
    studentOptions.value = []
    return
  }

  const key = JSON.stringify([filtersKey.value, search])
  if (key === lastStudentSearchKey) return
  lastStudentSearchKey = key
  const id = ++studentSearchRequestId
  isSearchingStudents.value = true
  studentSearchError.value = ''

  try {
    const results = await searchReportStudents(apiFilters.value, search)
    if (id !== studentSearchRequestId) return
    studentOptions.value = results
    if (studentOptions.value.length === 0) {
      studentSearchError.value = 'No matching students found in this scope.'
    } else if (studentOptions.value.length === 100) {
      studentSearchError.value = 'Showing the first 100 matches. Refine your search if needed.'
    }
  } catch (cause) {
    if (id !== studentSearchRequestId) return
    studentOptions.value = []
    studentSearchError.value = cause instanceof Error
      ? cause.message
      : 'Unable to search students.'
    lastStudentSearchKey = ''
  } finally {
    if (id === studentSearchRequestId) isSearchingStudents.value = false
  }
}

function chooseStudent(event: Event): void {
  const id = (event.target as HTMLSelectElement).value
  if (id === studentId.value) return
  selectedStudent.value =
    studentOptions.value.find(student => student.student_id === id) ?? null
  studentId.value = selectedStudent.value?.student_id ?? ''
  offset.value = 0
  void loadReport()
}

function clearStudent(): void {
  selectedStudent.value = null
  studentId.value = ''
  offset.value = 0
  void loadReport()
}

function changeLimit(event: Event): void {
  limit.value = Number((event.target as HTMLSelectElement).value)
  offset.value = 0
  void loadReport()
}

function changePage(nextOffset: number): void {
  offset.value = Math.max(0, nextOffset)
  void loadReport()
}

function groupLabel(item: AttendanceReportItem): string {
  if (groupBy.value === 'project') return 'Project'
  if (groupBy.value === 'school') {
    return [item.school_name, item.school_code].filter(Boolean).join(' · ') || 'Unnamed school'
  }
  if (groupBy.value === 'class_division') {
    return item.class_level == null
      ? 'Class / Division'
      : `Class ${item.class_level} – ${item.division ?? '—'}`
  }
  return [item.student_name, item.student_code].filter(Boolean).join(' · ') || 'Unnamed student'
}

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : new Intl.NumberFormat('en-IN').format(value)
}

function formatPercentage(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(2)}%`
}

const visibleFrom = computed(() => totalGroups.value ? offset.value + 1 : 0)
const visibleTo = computed(() =>
  Math.min(offset.value + rows.value.length, totalGroups.value),
)
</script>

<template>
  <div class="detail-report">
    <div class="detail-toolbar">
      <label>
        <span>Group attendance by</span>
        <select v-model="groupBy">
          <option v-for="group in groups" :key="group.value" :value="group.value">
            {{ group.label }}
          </option>
        </select>
      </label>

      <form class="student-search" @submit.prevent="findStudents">
        <label>
          <span>Find a student</span>
          <input
            v-model="searchTerm"
            type="search"
            minlength="2"
            placeholder="Name or student code"
          />
        </label>
        <button type="submit" :disabled="isSearchingStudents">
          {{ isSearchingStudents ? 'Searching…' : 'Find' }}
        </button>
      </form>

      <label v-if="studentOptions.length">
        <span>Student filter</span>
        <select :value="studentId" @change="chooseStudent">
          <option value="">All students</option>
          <option
            v-for="student in studentOptions"
            :key="student.student_id"
            :value="student.student_id"
          >
            {{ student.student_code }} · {{ student.student_name }}
          </option>
        </select>
      </label>
      <button v-if="selectedStudent" type="button" class="clear-student" @click="clearStudent">
        Clear {{ selectedStudent.student_code }} filter
      </button>
    </div>

    <p v-if="studentSearchError" class="detail-state" role="status">
      {{ studentSearchError }}
    </p>
    <p v-if="selectedStudent" class="active-filter">
      Student filter: {{ selectedStudent.student_code }} · {{ selectedStudent.student_name }}
    </p>

    <p v-if="loading" class="detail-state" role="status">Loading attendance details…</p>
    <div v-else-if="reportError" class="detail-state detail-error" role="alert">
      <span>{{ reportError }}</span>
      <button v-if="!useProjectSummary" type="button" @click="loadReport(true)">Retry</button>
    </div>
    <p v-else-if="rows.length === 0" class="detail-state">
      No attendance records match the selected filters.
    </p>
    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{{ groupBy === 'project' ? 'Scope' : 'Group' }}</th>
            <th scope="col">Eligible records</th>
            <th scope="col">Present</th>
            <th scope="col">Absent</th>
            <th scope="col">Record-weighted attendance</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(item, index) in rows" :key="item.group_id ?? `${groupBy}-${index}`">
            <th scope="row">{{ groupLabel(item) }}</th>
            <td>{{ formatCount(item.eligible_record_count) }}</td>
            <td>{{ formatCount(item.present_record_count) }}</td>
            <td>{{ formatCount(item.absent_record_count) }}</td>
            <td>{{ formatPercentage(item.attendance_percentage) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="!loading && !reportError && rows.length" class="pagination">
      <p>
        {{ useProjectSummary ? 'Project summary' : `Showing ${visibleFrom}–${visibleTo} of ${resultCount} groups` }}
      </p>
      <template v-if="!useProjectSummary">
        <label>
          <span>Rows per page</span>
          <select :value="limit" @change="changeLimit">
            <option :value="100">100</option>
            <option :value="250">250</option>
            <option :value="500">500</option>
          </select>
        </label>
        <button type="button" :disabled="offset === 0" @click="changePage(offset - limit)">
          Previous
        </button>
        <button
          type="button"
          :disabled="!hasNextPage"
          @click="changePage(offset + limit)"
        >
          Next
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.detail-report {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.detail-toolbar {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 10px;
}

.detail-toolbar label,
.pagination label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--ov-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.detail-toolbar input,
.detail-toolbar select,
.pagination select {
  min-height: 36px;
  max-width: 260px;
  padding: 6px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
  font-size: 12px;
}

.student-search {
  display: flex;
  align-items: flex-end;
  gap: 6px;
}

.detail-toolbar button,
.pagination button {
  min-height: 36px;
  padding: 6px 10px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-secondary);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.detail-toolbar button:disabled,
.pagination button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.detail-state,
.active-filter,
.pagination p {
  margin: 0;
  color: var(--ov-text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.active-filter {
  color: var(--ov-brand);
}

.detail-error {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #b42318;
}

.table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 8px;
}

table {
  width: 100%;
  min-width: 650px;
  border-collapse: collapse;
  color: var(--ov-text-primary);
  font-size: 12px;
}

th,
td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--ov-border-subtle);
  text-align: right;
  white-space: nowrap;
}

thead th {
  background: var(--ov-bg-surface-subtle);
  color: var(--ov-text-secondary);
  font-size: 11px;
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

.pagination {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.pagination p {
  margin-right: auto;
}

.clear-student {
  color: var(--ov-brand) !important;
}
</style>
