<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  getDeliveryReport,
  type DeliveryReportItem,
  type ReportingFilters,
  type ReportingGroup,
} from '../../../services/reporting'

const props = defineProps<{
  filters: ReportingFilters
  summary: DeliveryReportItem | null
  summaryLoading: boolean
  summaryError: string
}>()
const emit = defineEmits<{
  'update:groupBy': [value: ReportingGroup]
}>()

const groups: { value: ReportingGroup; label: string }[] = [
  { value: 'project', label: 'Project' },
  { value: 'school', label: 'School' },
  { value: 'class_division', label: 'Class / Division' },
  { value: 'para_teacher', label: 'Para-teacher' },
]

const groupBy = ref<ReportingGroup>('school')
const items = ref<DeliveryReportItem[]>([])
const isLoading = ref(false)
const error = ref('')
let requestId = 0
let lastRequestKey = ''

const filtersKey = computed(() => JSON.stringify(props.filters))
const useProjectSummary = computed(() => groupBy.value === 'project')
const rows = computed(() =>
  useProjectSummary.value
    ? props.summary && props.summary.total_sessions > 0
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

watch(
  filtersKey,
  () => {
    requestId += 1
    isLoading.value = false
    lastRequestKey = ''
    if (!useProjectSummary.value) void loadReport()
  },
  { immediate: true },
)

watch(groupBy, value => {
  emit('update:groupBy', value)
  void loadReport()
})

async function loadReport(force = false): Promise<void> {
  if (useProjectSummary.value) {
    requestId += 1
    items.value = []
    isLoading.value = false
    error.value = ''
    lastRequestKey = ''
    return
  }

  const key = JSON.stringify([filtersKey.value, groupBy.value])
  if (!force && key === lastRequestKey) return
  lastRequestKey = key
  const id = ++requestId
  isLoading.value = true
  error.value = ''

  try {
    const result = await getDeliveryReport(props.filters, groupBy.value)
    if (id !== requestId) return
    items.value = result.items
  } catch (cause) {
    if (id !== requestId) return
    items.value = []
    error.value = cause instanceof Error
      ? cause.message
      : 'Unable to load delivery details.'
  } finally {
    if (id === requestId) isLoading.value = false
  }
}

function groupLabel(item: DeliveryReportItem): string {
  if (groupBy.value === 'project') return 'Project'
  if (groupBy.value === 'school') {
    return [item.school_name, item.school_code].filter(Boolean).join(' · ') || 'Unnamed school'
  }
  if (groupBy.value === 'class_division') {
    return item.class_level == null
      ? 'Class / Division'
      : `Class ${item.class_level} – ${item.division ?? '—'}`
  }
  return [item.para_teacher_name, item.para_teacher_code].filter(Boolean).join(' · ') || 'Unnamed para-teacher'
}

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : new Intl.NumberFormat('en-IN').format(value)
}

function formatHours(value: number | null | undefined): string {
  return value == null ? '—' : `${new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 2,
  }).format(value)} hrs`
}

function formatPercentage(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(2)}%`
}
</script>

<template>
  <div class="detail-report">
    <label class="group-filter">
      <span>Group delivery by</span>
      <select v-model="groupBy">
        <option v-for="group in groups" :key="group.value" :value="group.value">
          {{ group.label }}
        </option>
      </select>
    </label>

    <p v-if="loading" class="detail-state" role="status">Loading delivery details…</p>
    <div v-else-if="reportError" class="detail-state detail-error" role="alert">
      <span>{{ reportError }}</span>
      <button v-if="!useProjectSummary" type="button" @click="loadReport(true)">Retry</button>
    </div>
    <p v-else-if="rows.length === 0" class="detail-state">
      No delivery sessions match the selected filters.
    </p>
    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Group</th>
            <th scope="col">Total</th>
            <th scope="col">Planned</th>
            <th scope="col">Upcoming</th>
            <th scope="col">In progress</th>
            <th scope="col">Completed</th>
            <th scope="col">Cancelled</th>
            <th scope="col">Completed duration</th>
            <th scope="col">Teaching hours</th>
            <th scope="col">Avg. completed duration</th>
            <th scope="col">Completion %</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(item, index) in rows" :key="`${groupBy}-${index}`">
            <th scope="row">{{ groupLabel(item) }}</th>
            <td>{{ formatCount(item.total_sessions) }}</td>
            <td>{{ formatCount(item.planned_sessions) }}</td>
            <td>{{ formatCount(item.upcoming_sessions) }}</td>
            <td>{{ formatCount(item.in_progress_sessions) }}</td>
            <td>{{ formatCount(item.completed_sessions) }}</td>
            <td>{{ formatCount(item.cancelled_sessions) }}</td>
            <td>{{ formatCount(item.completed_duration_minutes) }} min</td>
            <td>{{ formatHours(item.teaching_hours) }}</td>
            <td>
              {{
                item.average_completed_duration_minutes == null
                  ? '—'
                  : `${formatCount(item.average_completed_duration_minutes)} min`
              }}
            </td>
            <td>{{ formatPercentage(item.completion_percentage) }}</td>
          </tr>
        </tbody>
      </table>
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

.group-filter {
  display: flex;
  flex-direction: column;
  gap: 5px;
  align-self: flex-start;
  color: var(--ov-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.group-filter select {
  min-height: 36px;
  padding: 6px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-primary);
  font: inherit;
  font-size: 12px;
}

.detail-state {
  margin: 0;
  color: var(--ov-text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.detail-error {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #b42318;
}

.detail-error button {
  min-height: 32px;
  padding: 5px 9px;
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: var(--ov-bg-surface);
  color: var(--ov-text-secondary);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--ov-border-subtle);
  border-radius: 8px;
}

table {
  width: 100%;
  min-width: 1100px;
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
</style>
