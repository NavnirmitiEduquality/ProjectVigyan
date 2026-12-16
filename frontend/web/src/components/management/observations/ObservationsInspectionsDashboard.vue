<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { CurrentUser } from '../../../services/auth'
import {
  listClassDivisions,
  type ClassDivision,
} from '../../../services/classDivisions'
import {
  listSchools,
  type School,
} from '../../../services/schools'
import { compressEvidencePhoto } from '../../../services/photoProcessing'
import {
  correctInspectionReport,
  correctObservationReport,
  createInspection,
  createParaTeacherObservation,
  createSchoolTeacherObservation,
  downloadInspectionPhoto,
  downloadObservationPhoto,
  getInspection,
  getInspectionReport,
  getObservation,
  getObservationReport,
  listInspectionParaTeachers,
  listObservationTargets,
  listPendingReportNotifications,
  submitInspectionReportLink,
  submitObservationReportLink,
  uploadInspectionReport,
  uploadObservationReport,
  type InspectionParaTeacher,
  type InspectionRecord,
  type ObservationRecord,
  type ObservationTarget,
  type PendingReportNotification,
  type PhotoEvidenceInput,
  type ReportSubmission,
} from '../../../services/observations'

const props = defineProps<{
  currentUser: CurrentUser | null
  observations: ObservationRecord[]
  inspections: InspectionRecord[]
  canViewObservations: boolean
  canViewInspections: boolean
  isLoading: boolean
  observationsError: string
  inspectionsError: string
}>()
const route = useRoute()
const router = useRouter()

const emit = defineEmits<{
  refresh: []
}>()

type Section = 'observations' | 'inspections'
type ObservationTargetType = 'PARA_TEACHER' | 'SCHOOL_TEACHER'
type SelectedDetail =
  | { kind: 'observation'; record: ObservationRecord }
  | { kind: 'inspection'; record: InspectionRecord }

interface EvidenceDraft {
  file: File | null
  capturedAt: string
  previewUrl: string
  message: string
}

const hasPermission = (permission: string) =>
  props.currentUser?.permissions.includes(permission) ?? false

const canCreateObservation = computed(() =>
  hasPermission('classroom_observation.create'),
)
const canCreateInspection = computed(() =>
  hasPermission('stem_inspection.create'),
)
const canSubmitObservationReport = computed(() =>
  hasPermission('classroom_observation.report.submit'),
)
const canSubmitInspectionReport = computed(() =>
  hasPermission('stem_inspection.report.submit'),
)
const canCorrectReports = computed(() =>
  hasPermission('observation_report.admin_correction'),
)
const canViewNotifications = computed(() =>
  hasPermission('observation_notification.view'),
)

const activeSection = ref<Section>(
  props.canViewObservations || canCreateObservation.value
    ? 'observations'
    : 'inspections',
)
const observationTargets = ref<ObservationTarget[]>([])
const inspectionParaTeachers = ref<InspectionParaTeacher[]>([])
const schools = ref<School[]>([])
const classDivisions = ref<ClassDivision[]>([])
const notifications = ref<PendingReportNotification[]>([])
const optionsLoading = ref(false)
const optionsError = ref('')
const referenceDataWarning = ref('')
const notificationsError = ref('')

const observationFormOpen = ref(false)
const inspectionFormOpen = ref(false)
const observationSaving = ref(false)
const inspectionSaving = ref(false)
const observationError = ref('')
const inspectionError = ref('')
const successMessage = ref('')

const observationTargetType = ref<ObservationTargetType>('PARA_TEACHER')
const observationTargetId = ref('')
const plannedObservationItemId = ref('')
const observationDivisionId = ref('')
const observationSubject = ref('')
const observationTopic = ref('')
const observationEvidence = ref<EvidenceDraft>({
  file: null,
  capturedAt: '',
  previewUrl: '',
  message: '',
})

const inspectionSchoolId = ref('')
const inspectionParaTeacherId = ref('')
const inspectionDivisionId = ref('')
const inspectionTopic = ref('')
const inspectionEvidence = ref<EvidenceDraft>({
  file: null,
  capturedAt: '',
  previewUrl: '',
  message: '',
})

const selectedDetail = ref<SelectedDetail | null>(null)
const detailLoading = ref(false)
const detailError = ref('')
const reportMode = ref<'upload' | 'link'>('upload')
const reportFile = ref<File | null>(null)
const reportUrl = ref('')
const sharingConfirmed = ref(false)
const correctionReason = ref('')
const reportSaving = ref(false)
const reportError = ref('')
const reportMessage = ref('')
const reportObjectUrl = ref('')
const reportExternalUrl = ref('')
const reportLoading = ref(false)
const detailPhotoUrl = ref('')
const detailPhotoLoading = ref(false)
const detailPhotoError = ref('')
let detailPhotoRequestId = 0

const paraObservationTargets = computed(() =>
  observationTargets.value.filter(
    target => target.teacher_type === 'PARA_TEACHER',
  ),
)
const schoolTeacherTargets = computed(() =>
  observationTargets.value.filter(
    target => target.teacher_type === 'SCHOOL_TEACHER',
  ),
)
const selectableObservationTargets = computed(() =>
  observationTargetType.value === 'PARA_TEACHER'
    ? paraObservationTargets.value
    : schoolTeacherTargets.value,
)
const selectedObservationTarget = computed(() =>
  selectableObservationTargets.value.find(
    target => target.id === observationTargetId.value,
  ) ?? null,
)
const selectedObservationDivision = computed(() =>
  classDivisions.value.find(
    division => division.id === observationDivisionId.value,
  ) ?? null,
)
const observationDivisions = computed(() =>
  classDivisions.value.filter(
    division =>
      division.school_id === selectedObservationTarget.value?.school_id
      && division.status === 'ACTIVE',
  ),
)

const inspectionSchools = computed(() => {
  const unique = new Map<string, InspectionParaTeacher>()
  for (const teacher of inspectionParaTeachers.value) {
    unique.set(teacher.school_id, teacher)
  }
  return [...unique.values()]
})
const inspectionTeachersForSchool = computed(() =>
  inspectionParaTeachers.value.filter(
    teacher => teacher.school_id === inspectionSchoolId.value,
  ),
)
const selectedInspectionTeacher = computed(() =>
  inspectionTeachersForSchool.value.find(
    teacher => teacher.id === inspectionParaTeacherId.value,
  ) ?? null,
)
const inspectionDivisions = computed(() =>
  classDivisions.value.filter(
    division =>
      division.school_id === inspectionSchoolId.value
      && division.status === 'ACTIVE',
  ),
)

const schoolNames = computed(
  () => new Map(schools.value.map(school => [school.id, school.school_name])),
)
const observationPending = computed(() =>
  props.observations.filter(record => record.report_status === 'PENDING').length,
)
const observationComplete = computed(() =>
  props.observations.filter(record => record.report_status === 'COMPLETE').length,
)
const inspectionPending = computed(() =>
  props.inspections.filter(record => record.report_status === 'PENDING').length,
)
const inspectionComplete = computed(() =>
  props.inspections.filter(record => record.report_status === 'COMPLETE').length,
)

const selectedReportStatus = computed(
  () => selectedDetail.value?.record.report_status ?? '',
)
const selectedReportCanSubmit = computed(() => {
  if (!selectedDetail.value || selectedReportStatus.value !== 'PENDING') {
    return false
  }

  return selectedDetail.value.kind === 'observation'
    ? canSubmitObservationReport.value
    : canSubmitInspectionReport.value
})
const selectedReportCanCorrect = computed(
  () => selectedReportStatus.value === 'COMPLETE' && canCorrectReports.value,
)
const selectedReportCanView = computed(() => {
  if (!selectedDetail.value) return false
  return selectedDetail.value.kind === 'observation'
    ? props.canViewObservations
    : props.canViewInspections
})

function schoolLabel(schoolId: string): string {
  return schoolNames.value.get(schoolId) ?? schoolId
}

function divisionLabel(divisionId: string | null): string {
  if (!divisionId) return 'Not specified'
  const division = classDivisions.value.find(item => item.id === divisionId)
  return division
    ? `Grade ${division.class_level} · ${division.division}`
    : divisionId
}

function formatDate(value: string | null): string {
  if (!value) return 'Not recorded'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

async function loadOptions(): Promise<void> {
  optionsLoading.value = true
  optionsError.value = ''
  referenceDataWarning.value = ''
  notificationsError.value = ''

  const [observationResult, inspectionResult, schoolResult, divisionResult, notificationResult] =
    await Promise.allSettled([
      canCreateObservation.value ? listObservationTargets() : Promise.resolve([]),
      canCreateInspection.value ? listInspectionParaTeachers() : Promise.resolve([]),
      props.canViewObservations || props.canViewInspections
        ? listSchools()
        : Promise.resolve([]),
      props.canViewObservations || props.canViewInspections || canCreateObservation.value
        ? listClassDivisions()
        : Promise.resolve([]),
      canViewNotifications.value
        ? listPendingReportNotifications()
        : Promise.resolve([]),
    ])

  if (observationResult.status === 'fulfilled') {
    observationTargets.value = observationResult.value
  } else {
    optionsError.value = observationResult.reason instanceof Error
      ? observationResult.reason.message
      : 'Unable to load observation targets.'
  }

  if (inspectionResult.status === 'fulfilled') {
    inspectionParaTeachers.value = inspectionResult.value
  } else {
    optionsError.value = [
      optionsError.value,
      inspectionResult.reason instanceof Error
        ? inspectionResult.reason.message
        : 'Unable to load eligible Para-Teachers for inspections.',
    ].filter(Boolean).join(' ')
  }

  if (schoolResult.status === 'fulfilled') {
    schools.value = schoolResult.value
  } else {
    referenceDataWarning.value = 'School names could not be loaded.'
  }

  if (divisionResult.status === 'fulfilled') {
    classDivisions.value = divisionResult.value
  } else {
    referenceDataWarning.value = [
      referenceDataWarning.value,
      'Class divisions could not be loaded.',
    ].filter(Boolean).join(' ')
  }

  if (notificationResult.status === 'fulfilled') {
    notifications.value = notificationResult.value
  } else {
    notificationsError.value = notificationResult.reason instanceof Error
      ? notificationResult.reason.message
      : 'Unable to load pending report notifications.'
  }

  optionsLoading.value = false
}

watch([observationTargetType, observationTargetId], () => {
  observationDivisionId.value = ''
  observationSubject.value =
    selectedObservationTarget.value?.teacher_type === 'SCHOOL_TEACHER'
      ? selectedObservationTarget.value.subjects[0] ?? ''
      : ''
})

watch(inspectionSchoolId, () => {
  inspectionParaTeacherId.value = ''
  inspectionDivisionId.value = ''
})

function clearEvidence(draft: EvidenceDraft): EvidenceDraft {
  if (draft.previewUrl) {
    URL.revokeObjectURL(draft.previewUrl)
  }
  return { file: null, capturedAt: '', previewUrl: '', message: '' }
}

function resetObservationEvidence(): void {
  observationEvidence.value = clearEvidence(observationEvidence.value)
}

function resetInspectionEvidence(): void {
  inspectionEvidence.value = clearEvidence(inspectionEvidence.value)
}

function setEvidenceDraft(kind: Section, draft: EvidenceDraft): void {
  if (kind === 'observations') {
    observationEvidence.value = draft
  } else {
    inspectionEvidence.value = draft
  }
}

function currentEvidence(kind: Section): EvidenceDraft {
  return kind === 'observations'
    ? observationEvidence.value
    : inspectionEvidence.value
}

async function handlePhotoSelected(event: Event, kind: Section): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  const existing = currentEvidence(kind)
  if (existing.previewUrl) URL.revokeObjectURL(existing.previewUrl)
  setEvidenceDraft(kind, {
    file: null,
    capturedAt: '',
    previewUrl: '',
    message: '',
  })

  if (!file) return

  if (!['image/jpeg', 'image/jpg'].includes(file.type)) {
    setFormError(kind, 'Select a JPEG photograph.')
    input.value = ''
    return
  }

  try {
    const processed = await compressEvidencePhoto(file)
    setEvidenceDraft(kind, {
      file: processed,
      capturedAt: new Date().toISOString(),
      previewUrl: URL.createObjectURL(processed),
      message: processed.size < file.size
        ? `Photograph compressed to ${(processed.size / 1024).toFixed(0)} KiB.`
        : `Photograph ready: ${(processed.size / 1024).toFixed(0)} KiB.`,
    })
    setFormError(kind, '')
  } catch (error) {
    setFormError(
      kind,
      error instanceof Error
        ? error.message
        : 'Unable to prepare the photograph for upload.',
    )
    input.value = ''
  }
}

function setFormError(kind: Section, message: string): void {
  if (kind === 'observations') {
    observationError.value = message
  } else {
    inspectionError.value = message
  }
}

function captureLocation(): Promise<{ latitude: number; longitude: number }> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('Geolocation is not supported by this browser.'))
      return
    }

    navigator.geolocation.getCurrentPosition(
      position => resolve({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
      }),
      () => reject(new Error(
        'Location permission is required to save this photo evidence.',
      )),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
    )
  })
}

async function photoInput(draft: EvidenceDraft): Promise<PhotoEvidenceInput> {
  if (!draft.file || !draft.capturedAt) {
    throw new Error('Choose a JPEG photograph before submitting.')
  }

  const location = await captureLocation()
  return {
    photo: draft.file,
    captured_at: draft.capturedAt,
    latitude: location.latitude,
    longitude: location.longitude,
  }
}

async function submitObservation(): Promise<void> {
  const target = selectedObservationTarget.value
  const division = selectedObservationDivision.value

  observationError.value = ''
  successMessage.value = ''

  if (!target || !division || !observationTopic.value.trim()) {
    observationError.value = 'Select a teacher and class division, and enter a topic.'
    return
  }
  if (target.teacher_type === 'SCHOOL_TEACHER' && !observationSubject.value) {
    observationError.value = 'Select an active subject for this School Teacher.'
    return
  }

  observationSaving.value = true
  try {
    const evidence = await photoInput(observationEvidence.value)
    const record = target.teacher_type === 'PARA_TEACHER'
      ? await createParaTeacherObservation(
        target.id,
        division.class_level,
        division.id,
        observationTopic.value.trim(),
        evidence,
      )
      : await createSchoolTeacherObservation(
        target.id,
        division.class_level,
        division.id,
        observationSubject.value,
        observationTopic.value.trim(),
        evidence,
        plannedObservationItemId.value || undefined,
      )

    selectedDetail.value = { kind: 'observation', record }
    observationFormOpen.value = false
    observationTopic.value = ''
    observationTargetId.value = ''
    plannedObservationItemId.value = ''
    resetObservationEvidence()
    successMessage.value = 'Classroom observation submitted.'
    const query = { ...route.query }
    delete query.planned_item_id
    delete query.school_teacher_id
    delete query.class_division_id
    delete query.week_start
    try {
      await router.replace({ query })
    } catch (routeError) {
      successMessage.value = routeError instanceof Error
        ? `Classroom observation submitted, but its planning link could not be cleared: ${routeError.message}`
        : 'Classroom observation submitted, but its planning link could not be cleared.'
    }
    emit('refresh')
    if (canViewNotifications.value) void loadNotifications()
  } catch (error) {
    observationError.value = error instanceof Error
      ? error.message
      : 'Unable to submit the classroom observation.'
  } finally {
    observationSaving.value = false
  }
}

async function submitInspection(): Promise<void> {
  const target = selectedInspectionTeacher.value
  inspectionError.value = ''
  successMessage.value = ''

  if (!inspectionSchoolId.value || !target) {
    inspectionError.value = 'Select a school and eligible Para-Teacher.'
    return
  }

  inspectionSaving.value = true
  try {
    const evidence = await photoInput(inspectionEvidence.value)
    const record = await createInspection(
      target.id,
      inspectionDivisionId.value,
      inspectionTopic.value.trim(),
      evidence,
    )

    selectedDetail.value = { kind: 'inspection', record }
    inspectionFormOpen.value = false
    inspectionTopic.value = ''
    inspectionSchoolId.value = ''
    resetInspectionEvidence()
    successMessage.value = 'STEM inspection submitted.'
    emit('refresh')
    if (canViewNotifications.value) void loadNotifications()
  } catch (error) {
    inspectionError.value = error instanceof Error
      ? error.message
      : 'Unable to submit the STEM inspection.'
  } finally {
    inspectionSaving.value = false
  }
}

function openObservationForm(): void {
  successMessage.value = ''
  observationError.value = ''
  resetReportForm()
  clearDetailPhoto()
  selectedDetail.value = null
  plannedObservationItemId.value = ''
  observationFormOpen.value = true
}

async function openPlannedObservationForm(): Promise<void> {
  const planItemId = route.query.planned_item_id
  const schoolTeacherId = route.query.school_teacher_id
  const classDivisionId = route.query.class_division_id
  if (
    typeof planItemId !== 'string'
    || typeof schoolTeacherId !== 'string'
    || typeof classDivisionId !== 'string'
  ) return

  activeSection.value = 'observations'
  openObservationForm()
  observationTargetType.value = 'SCHOOL_TEACHER'
  observationTargetId.value = schoolTeacherId
  plannedObservationItemId.value = planItemId
  await nextTick()
  observationDivisionId.value = classDivisionId
  const topic = route.query.topic
  if (typeof topic === 'string') observationTopic.value = topic

  if (
    !schoolTeacherTargets.value.some(target => target.id === schoolTeacherId)
    || !observationDivisions.value.some(division => division.id === classDivisionId)
  ) {
    observationError.value =
      'The planned observation target is unavailable in your authorized school scope.'
  }
}

function openInspectionForm(): void {
  successMessage.value = ''
  inspectionError.value = ''
  resetReportForm()
  clearDetailPhoto()
  selectedDetail.value = null
  inspectionFormOpen.value = true
}

async function openObservation(recordId: string): Promise<void> {
  detailLoading.value = true
  detailError.value = ''
  clearDetailPhoto()
  clearReport()
  resetReportForm()
  observationFormOpen.value = false
  inspectionFormOpen.value = false

  try {
    selectedDetail.value = {
      kind: 'observation',
      record: await getObservation(recordId),
    }
    reportMessage.value = ''
    reportError.value = ''
    void loadDetailPhoto()
  } catch (error) {
    detailError.value = error instanceof Error
      ? error.message
      : 'Unable to load observation details.'
  } finally {
    detailLoading.value = false
  }
}

async function openInspection(recordId: string): Promise<void> {
  detailLoading.value = true
  detailError.value = ''
  clearDetailPhoto()
  clearReport()
  resetReportForm()
  observationFormOpen.value = false
  inspectionFormOpen.value = false

  try {
    selectedDetail.value = {
      kind: 'inspection',
      record: await getInspection(recordId),
    }
    reportMessage.value = ''
    reportError.value = ''
    void loadDetailPhoto()
  } catch (error) {
    detailError.value = error instanceof Error
      ? error.message
      : 'Unable to load inspection details.'
  } finally {
    detailLoading.value = false
  }
}

function closeDetails(): void {
  selectedDetail.value = null
  detailError.value = ''
  clearDetailPhoto()
  clearReport()
}

function clearDetailPhoto(): void {
  detailPhotoRequestId += 1
  if (detailPhotoUrl.value) {
    URL.revokeObjectURL(detailPhotoUrl.value)
  }
  detailPhotoUrl.value = ''
  detailPhotoError.value = ''
  detailPhotoLoading.value = false
}

async function loadDetailPhoto(): Promise<void> {
  const selected = selectedDetail.value
  if (!selected) return

  const requestId = ++detailPhotoRequestId
  if (detailPhotoUrl.value) {
    URL.revokeObjectURL(detailPhotoUrl.value)
    detailPhotoUrl.value = ''
  }
  detailPhotoLoading.value = true
  detailPhotoError.value = ''

  try {
    const blob = selected.kind === 'observation'
      ? await downloadObservationPhoto(selected.record.id)
      : await downloadInspectionPhoto(selected.record.id)
    if (requestId !== detailPhotoRequestId) return
    detailPhotoUrl.value = URL.createObjectURL(blob)
  } catch (error) {
    if (requestId !== detailPhotoRequestId) return
    detailPhotoError.value = error instanceof Error
      ? error.message
      : 'Unable to load photo evidence.'
  } finally {
    if (requestId === detailPhotoRequestId) {
      detailPhotoLoading.value = false
    }
  }
}

function clearReport(): void {
  if (reportObjectUrl.value) {
    URL.revokeObjectURL(reportObjectUrl.value)
  }
  reportObjectUrl.value = ''
  reportExternalUrl.value = ''
  reportError.value = ''
}

function resetReportForm(): void {
  reportMode.value = 'upload'
  reportFile.value = null
  reportUrl.value = ''
  sharingConfirmed.value = false
  correctionReason.value = ''
}

function handleReportFileSelected(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  reportError.value = ''
  reportFile.value = null

  if (!file) return

  const extension = file.name.toLowerCase().split('.').pop()
  if (!extension || !['pdf', 'docx', 'txt'].includes(extension)) {
    reportError.value = 'Choose a PDF, DOCX, or TXT report.'
    input.value = ''
    return
  }
  if (file.size === 0 || file.size > 5 * 1024 * 1024) {
    reportError.value = 'The report must be non-empty and no larger than 5 MiB.'
    input.value = ''
    return
  }

  reportFile.value = file
}

function validHttpsLink(value: string): boolean {
  if (value.length > 2048) return false
  try {
    const parsed = new URL(value.trim())
    return parsed.protocol === 'https:'
      && !parsed.username
      && !parsed.password
      && Boolean(parsed.host)
  } catch {
    return false
  }
}

async function submitReport(): Promise<void> {
  const selected = selectedDetail.value
  if (!selected) return

  reportError.value = ''
  reportMessage.value = ''
  const correcting = selectedReportCanCorrect.value

  if (reportMode.value === 'upload' && !reportFile.value) {
    reportError.value = 'Choose a report document to upload.'
    return
  }
  if (reportMode.value === 'link') {
    if (!validHttpsLink(reportUrl.value)) {
      reportError.value = 'Enter a valid HTTPS link without embedded credentials.'
      return
    }
    if (!sharingConfirmed.value) {
      reportError.value = 'Confirm that the external document link is shared with the required viewers.'
      return
    }
  }
  if (correcting && !correctionReason.value.trim()) {
    reportError.value = 'Enter a reason for correcting this report.'
    return
  }

  reportSaving.value = true
  try {
    let result: ReportSubmission
    if (correcting) {
      result = selected.kind === 'observation'
        ? await correctObservationReport(
          selected.record.id,
          reportFile.value!,
          correctionReason.value.trim(),
        )
        : await correctInspectionReport(
          selected.record.id,
          reportFile.value!,
          correctionReason.value.trim(),
        )
    } else if (reportMode.value === 'upload') {
      result = selected.kind === 'observation'
        ? await uploadObservationReport(selected.record.id, reportFile.value!)
        : await uploadInspectionReport(selected.record.id, reportFile.value!)
    } else {
      const input = {
        external_url: reportUrl.value.trim(),
        sharing_confirmed: sharingConfirmed.value,
      }
      result = selected.kind === 'observation'
        ? await submitObservationReportLink(selected.record.id, input)
        : await submitInspectionReportLink(selected.record.id, input)
    }

    if (selected.kind === 'observation') {
      selectedDetail.value = {
        kind: 'observation',
        record: { ...selected.record, report_status: result.status },
      }
    } else {
      selectedDetail.value = {
        kind: 'inspection',
        record: { ...selected.record, report_status: result.status },
      }
    }

    clearReport()
    resetReportForm()
    reportMessage.value = correcting
      ? 'Report correction submitted.'
      : 'Report submitted successfully.'
    emit('refresh')
    if (canViewNotifications.value) void loadNotifications()
  } catch (error) {
    reportError.value = error instanceof Error
      ? error.message
      : 'Unable to submit the report.'
  } finally {
    reportSaving.value = false
  }
}

async function loadReport(): Promise<void> {
  const selected = selectedDetail.value
  if (!selected || !selectedReportCanView.value) return

  clearReport()
  reportLoading.value = true
  reportError.value = ''
  try {
    const result = selected.kind === 'observation'
      ? await getObservationReport(selected.record.id)
      : await getInspectionReport(selected.record.id)

    if (!result) {
      reportError.value = 'No report document is available.'
    } else if (result instanceof Blob) {
      reportObjectUrl.value = URL.createObjectURL(result)
    } else if (result.mode === 'LINK' && result.external_url) {
      reportExternalUrl.value = result.external_url
    } else {
      reportError.value = 'The report is not available.'
    }
  } catch (error) {
    reportError.value = error instanceof Error
      ? error.message
      : 'Unable to retrieve the report.'
  } finally {
    reportLoading.value = false
  }
}

async function loadNotifications(): Promise<void> {
  if (!canViewNotifications.value) return

  notificationsError.value = ''
  try {
    notifications.value = await listPendingReportNotifications()
  } catch (error) {
    notificationsError.value = error instanceof Error
      ? error.message
      : 'Unable to load pending report notifications.'
  }
}

function openNotification(notification: PendingReportNotification): void {
  if (notification.observation_id) {
    void openObservation(notification.observation_id)
  } else if (notification.inspection_id) {
    void openInspection(notification.inspection_id)
  }
}

function dismissForms(): void {
  observationFormOpen.value = false
  inspectionFormOpen.value = false
  observationError.value = ''
  inspectionError.value = ''
}

onMounted(async () => {
  await loadOptions()
  await openPlannedObservationForm()
})

onUnmounted(() => {
  resetObservationEvidence()
  resetInspectionEvidence()
  clearDetailPhoto()
  clearReport()
})
</script>

<template>
  <div class="oi-dashboard">
    <header class="oi-heading">
      <div>
        <p class="oi-eyebrow">FIELD OPERATIONS</p>
        <h1>Observations &amp; Inspections</h1>
        <p class="oi-description">
          Record classroom observations and STEM inspections, and manage their reports.
        </p>
      </div>
    </header>

    <p v-if="successMessage" class="oi-success" role="status" aria-live="polite">
      {{ successMessage }}
    </p>
    <p v-if="referenceDataWarning" class="oi-warning" role="status">
      {{ referenceDataWarning }} Some record labels may show their IDs.
    </p>

    <nav class="oi-tabs" aria-label="Observation and inspection sections">
      <button
        v-if="canViewObservations || canCreateObservation"
        type="button"
        :class="{ 'is-active': activeSection === 'observations' }"
        @click="activeSection = 'observations'; dismissForms(); closeDetails()"
      >
        Classroom Observations
      </button>
      <button
        v-if="canViewInspections || canCreateInspection"
        type="button"
        :class="{ 'is-active': activeSection === 'inspections' }"
        @click="activeSection = 'inspections'; dismissForms(); closeDetails()"
      >
        STEM Inspections
      </button>
    </nav>

    <div v-if="optionsLoading" class="oi-state" role="status">
      Loading authorized schools, teachers, and class divisions…
    </div>
    <p v-if="optionsError" class="oi-error" role="alert">
      {{ optionsError }}
      <button type="button" class="oi-link-button" @click="loadOptions">Retry</button>
    </p>

    <section
      v-if="activeSection === 'observations' && (canViewObservations || canCreateObservation)"
      class="oi-section"
      aria-labelledby="oi-observations-title"
    >
      <header class="oi-section-heading">
        <div>
          <h2 id="oi-observations-title">Classroom Observations</h2>
          <p>Observation records and report-submission status.</p>
        </div>
        <button
          v-if="canCreateObservation"
          class="oi-primary-button"
          type="button"
          :disabled="optionsLoading || !observationTargets.length"
          @click="openObservationForm"
        >
          Create Observation
        </button>
      </header>

      <div v-if="canViewObservations" class="oi-summary">
        <span>{{ observations.length }} records</span>
        <span>{{ observationPending }} pending reports</span>
        <span>{{ observationComplete }} completed reports</span>
      </div>

      <form
        v-if="observationFormOpen"
        class="oi-form"
        @submit.prevent="submitObservation"
      >
        <div class="oi-form-heading">
          <h3>Create classroom observation</h3>
          <button type="button" class="oi-secondary-button" @click="observationFormOpen = false">
            Cancel
          </button>
        </div>
        <p v-if="plannedObservationItemId" class="oi-description">
          This observation is linked to a planned weekly activity.
        </p>

        <label class="oi-field">
          <span>Teacher type</span>
          <select v-model="observationTargetType" required :disabled="!!plannedObservationItemId">
            <option v-if="paraObservationTargets.length" value="PARA_TEACHER">Para-Teacher</option>
            <option v-if="schoolTeacherTargets.length" value="SCHOOL_TEACHER">School Teacher</option>
          </select>
        </label>

        <label class="oi-field">
          <span>{{ observationTargetType === 'PARA_TEACHER' ? 'Para-Teacher' : 'School Teacher' }}</span>
          <select v-model="observationTargetId" required :disabled="!!plannedObservationItemId">
            <option value="" disabled>Select teacher</option>
            <option
              v-for="target in selectableObservationTargets"
              :key="target.id"
              :value="target.id"
            >
              {{ target.full_name }} · {{ target.school_name }}
            </option>
          </select>
        </label>

        <label v-if="observationTargetType === 'SCHOOL_TEACHER'" class="oi-field">
          <span>Subject</span>
          <select v-model="observationSubject" required>
            <option value="" disabled>Select active subject</option>
            <option
              v-for="subject in selectedObservationTarget?.subjects ?? []"
              :key="subject"
              :value="subject"
            >
              {{ subject }}
            </option>
          </select>
        </label>

        <label class="oi-field">
          <span>Class division</span>
          <select v-model="observationDivisionId" required
            :disabled="!selectedObservationTarget || !!plannedObservationItemId">
            <option value="" disabled>Select class division</option>
            <option
              v-for="division in observationDivisions"
              :key="division.id"
              :value="division.id"
            >
              Grade {{ division.class_level }} · {{ division.division }}
            </option>
          </select>
          <small v-if="selectedObservationDivision">
            Class level {{ selectedObservationDivision.class_level }} will be sent with this division.
          </small>
        </label>

        <label class="oi-field">
          <span>Topic</span>
          <input v-model="observationTopic" type="text" maxlength="500" required>
        </label>

        <label class="oi-field oi-photo-field">
          <span>Photo evidence (JPEG, required)</span>
          <input
            type="file"
            accept="image/jpeg,.jpg,.jpeg"
            capture="environment"
            required
            @change="handlePhotoSelected($event, 'observations')"
          >
          <small>Captured time and location are required when submitting.</small>
          <small v-if="observationEvidence.message">{{ observationEvidence.message }}</small>
          <img
            v-if="observationEvidence.previewUrl"
            class="oi-photo-preview"
            :src="observationEvidence.previewUrl"
            alt="Selected photo evidence preview"
          >
        </label>

        <p v-if="observationError" class="oi-error" role="alert">{{ observationError }}</p>
        <button class="oi-primary-button" type="submit" :disabled="observationSaving">
          {{ observationSaving ? 'Submitting…' : 'Submit Observation' }}
        </button>
      </form>

      <div v-if="canViewObservations">
        <div v-if="isLoading" class="oi-state" role="status">Loading observations…</div>
        <p v-else-if="observationsError" class="oi-error" role="alert">
          {{ observationsError }}
          <button type="button" class="oi-link-button" @click="emit('refresh')">Retry</button>
        </p>
        <div v-else-if="!observations.length" class="oi-state">
          No classroom observations are available.
        </div>
        <div v-else class="oi-record-list">
          <article v-for="record in observations" :key="record.id" class="oi-record">
            <div>
              <h3>{{ record.topic || 'Classroom observation' }}</h3>
              <p>{{ schoolLabel(record.school_id) }} · {{ divisionLabel(record.class_division_id) }}</p>
              <p>{{ formatDate(record.observed_at) }}</p>
            </div>
            <div class="oi-record-actions">
              <span class="oi-status" :class="`status-${record.report_status.toLowerCase()}`">
                {{ record.report_status === 'COMPLETE' ? 'Report complete' : 'Report pending' }}
              </span>
              <button type="button" class="oi-secondary-button" @click="openObservation(record.id)">
                View details
              </button>
            </div>
          </article>
        </div>
      </div>

      <div v-if="detailLoading" class="oi-state" role="status">Loading record details…</div>
      <p v-if="detailError" class="oi-error" role="alert">{{ detailError }}</p>
      <section
        v-if="selectedDetail?.kind === 'observation'"
        class="oi-detail"
        aria-labelledby="oi-observation-detail-title"
      >
        <header class="oi-form-heading">
          <div>
            <p class="oi-eyebrow">OBSERVATION DETAIL</p>
            <h3 id="oi-observation-detail-title">{{ selectedDetail.record.topic || 'Classroom observation' }}</h3>
          </div>
          <button type="button" class="oi-secondary-button" @click="closeDetails">Close</button>
        </header>
        <dl class="oi-detail-grid">
          <div><dt>School</dt><dd>{{ schoolLabel(selectedDetail.record.school_id) }}</dd></div>
          <div><dt>Class division</dt><dd>{{ divisionLabel(selectedDetail.record.class_division_id) }}</dd></div>
          <div><dt>Observed</dt><dd>{{ formatDate(selectedDetail.record.observed_at) }}</dd></div>
          <div><dt>Report status</dt><dd>{{ selectedDetail.record.report_status }}</dd></div>
        </dl>
        <div class="oi-photo-section">
          <h4>Photo evidence</h4>
          <p v-if="detailPhotoLoading" class="oi-state" role="status">Loading photo evidence…</p>
          <p v-else-if="detailPhotoError" class="oi-error" role="alert">
            {{ detailPhotoError }}
            <button type="button" class="oi-link-button" @click="loadDetailPhoto">Retry</button>
          </p>
          <img
            v-else-if="detailPhotoUrl"
            class="oi-photo-preview"
            :src="detailPhotoUrl"
            alt="Classroom observation photo evidence"
          >
        </div>
        <div v-if="selectedReportCanSubmit || selectedReportCanCorrect" class="oi-report-form">
          <h4>{{ selectedReportCanCorrect ? 'Correct submitted report' : 'Submit observation report' }}</h4>
          <form @submit.prevent="submitReport">
            <fieldset v-if="!selectedReportCanCorrect" class="oi-report-mode">
              <legend>Report method</legend>
              <label><input v-model="reportMode" type="radio" value="upload"> Upload Document</label>
              <label><input v-model="reportMode" type="radio" value="link"> Submit Document Link</label>
            </fieldset>
            <label v-if="reportMode === 'upload'" class="oi-field">
              <span>Report document (PDF, DOCX, or TXT; up to 5 MiB)</span>
              <input
                type="file"
                accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
                required
                @change="handleReportFileSelected"
              >
              <small v-if="reportFile">{{ reportFile.name }}</small>
            </label>
            <template v-else>
              <label class="oi-field">
                <span>HTTPS document link</span>
                <input v-model="reportUrl" type="url" maxlength="2048" required>
              </label>
              <label class="oi-confirm">
                <input v-model="sharingConfirmed" type="checkbox" required>
                <span>I confirm the document is shared with the required viewers.</span>
              </label>
            </template>
            <label v-if="selectedReportCanCorrect" class="oi-field">
              <span>Correction reason</span>
              <textarea v-model="correctionReason" rows="3" required maxlength="2000" />
            </label>
            <p v-if="reportError" class="oi-error" role="alert">{{ reportError }}</p>
            <p v-if="reportMessage" class="oi-success" role="status">{{ reportMessage }}</p>
            <button class="oi-primary-button" type="submit" :disabled="reportSaving">
              {{ reportSaving ? 'Saving…' : selectedReportCanCorrect ? 'Submit Correction' : reportMode === 'upload' ? 'Upload Document' : 'Submit Document Link' }}
            </button>
          </form>
        </div>
        <div v-if="selectedDetail.record.report_status === 'COMPLETE' && selectedReportCanView" class="oi-report-view">
          <button type="button" class="oi-secondary-button" :disabled="reportLoading" @click="loadReport">
            {{ reportLoading ? 'Loading report…' : 'Access Report' }}
          </button>
          <a
            v-if="reportObjectUrl"
            :href="reportObjectUrl"
            target="_blank"
            rel="noopener noreferrer"
          >
            Open private report
          </a>
          <a
            v-if="reportExternalUrl"
            :href="reportExternalUrl"
            target="_blank"
            rel="noopener noreferrer"
          >
            Open externally hosted report
          </a>
          <p v-if="reportError" class="oi-error" role="alert">{{ reportError }}</p>
        </div>
      </section>
    </section>

    <section
      v-if="activeSection === 'inspections' && (canViewInspections || canCreateInspection)"
      class="oi-section"
      aria-labelledby="oi-inspections-title"
    >
      <header class="oi-section-heading">
        <div>
          <h2 id="oi-inspections-title">STEM Inspections</h2>
          <p>Inspection records and report-submission status.</p>
        </div>
        <button
          v-if="canCreateInspection"
          class="oi-primary-button"
          type="button"
          :disabled="optionsLoading || !inspectionParaTeachers.length"
          @click="openInspectionForm"
        >
          Create Inspection
        </button>
      </header>

      <div v-if="canViewInspections" class="oi-summary">
        <span>{{ inspections.length }} records</span>
        <span>{{ inspectionPending }} pending reports</span>
        <span>{{ inspectionComplete }} completed reports</span>
      </div>

      <form
        v-if="inspectionFormOpen"
        class="oi-form"
        @submit.prevent="submitInspection"
      >
        <div class="oi-form-heading">
          <h3>Create STEM inspection</h3>
          <button type="button" class="oi-secondary-button" @click="inspectionFormOpen = false">
            Cancel
          </button>
        </div>
        <label class="oi-field">
          <span>School</span>
          <select v-model="inspectionSchoolId" required>
            <option value="" disabled>Select school</option>
            <option
              v-for="school in inspectionSchools"
              :key="school.school_id"
              :value="school.school_id"
            >
              {{ school.school_name }}
            </option>
          </select>
        </label>
        <label class="oi-field">
          <span>Para-Teacher</span>
          <select v-model="inspectionParaTeacherId" required :disabled="!inspectionSchoolId">
            <option value="" disabled>Select eligible Para-Teacher</option>
            <option
              v-for="teacher in inspectionTeachersForSchool"
              :key="teacher.id"
              :value="teacher.id"
            >
              {{ teacher.full_name }}
            </option>
          </select>
        </label>
        <label class="oi-field">
          <span>Class division (optional)</span>
          <select v-model="inspectionDivisionId" :disabled="!inspectionSchoolId">
            <option value="">Not specified</option>
            <option
              v-for="division in inspectionDivisions"
              :key="division.id"
              :value="division.id"
            >
              Grade {{ division.class_level }} · {{ division.division }}
            </option>
          </select>
        </label>
        <label class="oi-field">
          <span>Topic (optional)</span>
          <input v-model="inspectionTopic" type="text" maxlength="500">
        </label>
        <label class="oi-field oi-photo-field">
          <span>Photo evidence (JPEG, required)</span>
          <input
            type="file"
            accept="image/jpeg,.jpg,.jpeg"
            capture="environment"
            required
            @change="handlePhotoSelected($event, 'inspections')"
          >
          <small>Captured time and location are required when submitting.</small>
          <small v-if="inspectionEvidence.message">{{ inspectionEvidence.message }}</small>
          <img
            v-if="inspectionEvidence.previewUrl"
            class="oi-photo-preview"
            :src="inspectionEvidence.previewUrl"
            alt="Selected inspection photo evidence preview"
          >
        </label>
        <p v-if="inspectionError" class="oi-error" role="alert">{{ inspectionError }}</p>
        <button class="oi-primary-button" type="submit" :disabled="inspectionSaving">
          {{ inspectionSaving ? 'Submitting…' : 'Submit Inspection' }}
        </button>
      </form>

      <div v-if="canViewInspections">
        <div v-if="isLoading" class="oi-state" role="status">Loading inspections…</div>
        <p v-else-if="inspectionsError" class="oi-error" role="alert">
          {{ inspectionsError }}
          <button type="button" class="oi-link-button" @click="emit('refresh')">Retry</button>
        </p>
        <div v-else-if="!inspections.length" class="oi-state">
          No STEM inspections are available.
        </div>
        <div v-else class="oi-record-list">
          <article v-for="record in inspections" :key="record.id" class="oi-record">
            <div>
              <h3>{{ record.topic || 'STEM inspection' }}</h3>
              <p>{{ schoolLabel(record.school_id) }} · {{ divisionLabel(record.class_division_id) }}</p>
              <p>{{ formatDate(record.inspected_at) }}</p>
            </div>
            <div class="oi-record-actions">
              <span class="oi-status" :class="`status-${record.report_status.toLowerCase()}`">
                {{ record.report_status === 'COMPLETE' ? 'Report complete' : 'Report pending' }}
              </span>
              <button type="button" class="oi-secondary-button" @click="openInspection(record.id)">
                View details
              </button>
            </div>
          </article>
        </div>
      </div>

      <div v-if="detailLoading" class="oi-state" role="status">Loading record details…</div>
      <p v-if="detailError" class="oi-error" role="alert">{{ detailError }}</p>
      <section
        v-if="selectedDetail?.kind === 'inspection'"
        class="oi-detail"
        aria-labelledby="oi-inspection-detail-title"
      >
        <header class="oi-form-heading">
          <div>
            <p class="oi-eyebrow">INSPECTION DETAIL</p>
            <h3 id="oi-inspection-detail-title">{{ selectedDetail.record.topic || 'STEM inspection' }}</h3>
          </div>
          <button type="button" class="oi-secondary-button" @click="closeDetails">Close</button>
        </header>
        <dl class="oi-detail-grid">
          <div><dt>School</dt><dd>{{ schoolLabel(selectedDetail.record.school_id) }}</dd></div>
          <div><dt>Class division</dt><dd>{{ divisionLabel(selectedDetail.record.class_division_id) }}</dd></div>
          <div><dt>Inspected</dt><dd>{{ formatDate(selectedDetail.record.inspected_at) }}</dd></div>
          <div><dt>Report status</dt><dd>{{ selectedDetail.record.report_status }}</dd></div>
        </dl>
        <div class="oi-photo-section">
          <h4>Photo evidence</h4>
          <p v-if="detailPhotoLoading" class="oi-state" role="status">Loading photo evidence…</p>
          <p v-else-if="detailPhotoError" class="oi-error" role="alert">
            {{ detailPhotoError }}
            <button type="button" class="oi-link-button" @click="loadDetailPhoto">Retry</button>
          </p>
          <img
            v-else-if="detailPhotoUrl"
            class="oi-photo-preview"
            :src="detailPhotoUrl"
            alt="STEM inspection photo evidence"
          >
        </div>
        <div v-if="selectedReportCanSubmit || selectedReportCanCorrect" class="oi-report-form">
          <h4>{{ selectedReportCanCorrect ? 'Correct submitted report' : 'Submit inspection report' }}</h4>
          <form @submit.prevent="submitReport">
            <fieldset v-if="!selectedReportCanCorrect" class="oi-report-mode">
              <legend>Report method</legend>
              <label><input v-model="reportMode" type="radio" value="upload"> Upload Document</label>
              <label><input v-model="reportMode" type="radio" value="link"> Submit Document Link</label>
            </fieldset>
            <label v-if="reportMode === 'upload'" class="oi-field">
              <span>Report document (PDF, DOCX, or TXT; up to 5 MiB)</span>
              <input
                type="file"
                accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
                required
                @change="handleReportFileSelected"
              >
              <small v-if="reportFile">{{ reportFile.name }}</small>
            </label>
            <template v-else>
              <label class="oi-field">
                <span>HTTPS document link</span>
                <input v-model="reportUrl" type="url" maxlength="2048" required>
              </label>
              <label class="oi-confirm">
                <input v-model="sharingConfirmed" type="checkbox" required>
                <span>I confirm the document is shared with the required viewers.</span>
              </label>
            </template>
            <label v-if="selectedReportCanCorrect" class="oi-field">
              <span>Correction reason</span>
              <textarea v-model="correctionReason" rows="3" required maxlength="2000" />
            </label>
            <p v-if="reportError" class="oi-error" role="alert">{{ reportError }}</p>
            <p v-if="reportMessage" class="oi-success" role="status">{{ reportMessage }}</p>
            <button class="oi-primary-button" type="submit" :disabled="reportSaving">
              {{ reportSaving ? 'Saving…' : selectedReportCanCorrect ? 'Submit Correction' : reportMode === 'upload' ? 'Upload Document' : 'Submit Document Link' }}
            </button>
          </form>
        </div>
        <div v-if="selectedDetail.record.report_status === 'COMPLETE' && selectedReportCanView" class="oi-report-view">
          <button type="button" class="oi-secondary-button" :disabled="reportLoading" @click="loadReport">
            {{ reportLoading ? 'Loading report…' : 'Access Report' }}
          </button>
          <a
            v-if="reportObjectUrl"
            :href="reportObjectUrl"
            target="_blank"
            rel="noopener noreferrer"
          >
            Open private report
          </a>
          <a
            v-if="reportExternalUrl"
            :href="reportExternalUrl"
            target="_blank"
            rel="noopener noreferrer"
          >
            Open externally hosted report
          </a>
          <p v-if="reportError" class="oi-error" role="alert">{{ reportError }}</p>
        </div>
      </section>
    </section>

    <section v-if="canViewNotifications" class="oi-notifications">
      <h2>Pending Report Notifications</h2>
      <p v-if="notificationsError" class="oi-error" role="alert">
        {{ notificationsError }}
        <button type="button" class="oi-link-button" @click="loadNotifications">Retry</button>
      </p>
      <p v-else-if="!notifications.length" class="oi-muted">No pending report notifications.</p>
      <ul v-else>
        <li v-for="notification in notifications" :key="notification.id">
          <span>{{ notification.message }}</span>
          <button type="button" class="oi-link-button" @click="openNotification(notification)">
            View record
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.oi-dashboard {
  display: grid;
  gap: 20px;
  max-width: 1200px;
  margin: 0 auto;
  padding: 28px;
  color: var(--ov-text, #24352b);
}

.oi-heading h1,
.oi-section-heading h2 {
  margin: 4px 0 8px;
}

.oi-heading h1 {
  font-size: clamp(24px, 3vw, 32px);
}

.oi-eyebrow {
  margin: 0;
  color: var(--ov-muted, #748276);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.oi-description,
.oi-section-heading p {
  margin: 0;
  color: var(--ov-muted, #748276);
  font-size: 14px;
}

.oi-tabs,
.oi-record-actions,
.oi-report-view {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.oi-tabs button,
.oi-secondary-button,
.oi-primary-button {
  border-radius: 8px;
  padding: 9px 13px;
  font: inherit;
  cursor: pointer;
}

.oi-tabs button,
.oi-secondary-button {
  border: 1px solid var(--ov-border, #dce5dc);
  color: var(--ov-text, #24352b);
  background: var(--ov-surface, #fff);
}

.oi-tabs button.is-active {
  border-color: #315744;
  background: #eaf1eb;
  font-weight: 700;
}

.oi-primary-button {
  border: 1px solid #244b3b;
  background: #244b3b;
  color: #fff;
}

.oi-primary-button:disabled,
.oi-secondary-button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.oi-section,
.oi-form,
.oi-detail,
.oi-notifications {
  display: grid;
  gap: 16px;
  min-width: 0;
  padding: 20px;
  border: 1px solid var(--ov-border, #dce5dc);
  border-radius: 14px;
  background: var(--ov-surface, #fff);
}

.oi-section-heading,
.oi-form-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
}

.oi-form-heading h3,
.oi-form-heading p {
  margin: 3px 0;
}

.oi-summary {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  color: var(--ov-muted, #647568);
  font-size: 13px;
}

.oi-state,
.oi-info,
.oi-warning,
.oi-success {
  padding: 13px 15px;
  border-radius: 10px;
  border: 1px solid var(--ov-border, #dce5dc);
  font-size: 14px;
}

.oi-info {
  margin: 0;
  color: #58675d;
  background: #f5f7f4;
}

.oi-warning {
  color: #74591c;
  background: #fff8e6;
}

.oi-success {
  color: #245c39;
  background: #eef7ef;
}

.oi-error {
  margin: 0;
  color: #a33b32;
  font-size: 14px;
}

.oi-link-button {
  margin-left: 8px;
  padding: 0;
  border: 0;
  color: #1d5e43;
  background: transparent;
  text-decoration: underline;
  cursor: pointer;
}

.oi-record-list {
  display: grid;
  gap: 10px;
}

.oi-record {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 15px;
  border: 1px solid var(--ov-border, #dce5dc);
  border-radius: 10px;
}

.oi-record h3,
.oi-record p {
  margin: 0 0 5px;
}

.oi-record p,
.oi-muted {
  color: var(--ov-muted, #748276);
  font-size: 13px;
}

.oi-status {
  padding: 5px 9px;
  border-radius: 999px;
  background: #fff3d4;
  color: #785913;
  font-size: 12px;
  white-space: nowrap;
}

.oi-status.status-complete {
  background: #e8f4eb;
  color: #28603b;
}

.oi-form {
  border-color: #bacabd;
  background: var(--ov-surface-muted, #f8faf7);
}

.oi-field {
  display: grid;
  gap: 6px;
  max-width: 620px;
  font-size: 14px;
  font-weight: 600;
}

.oi-field input,
.oi-field select,
.oi-field textarea {
  box-sizing: border-box;
  width: 100%;
  min-height: 40px;
  padding: 9px 10px;
  border: 1px solid #cbd6cc;
  border-radius: 7px;
  color: inherit;
  background: #fff;
  font: inherit;
}

.oi-field textarea {
  resize: vertical;
}

.oi-field small {
  color: var(--ov-muted, #748276);
  font-size: 12px;
  font-weight: 400;
}

.oi-photo-section {
  display: grid;
  gap: 8px;
}

.oi-photo-section h4 {
  margin: 0;
  font-size: 14px;
}

.oi-photo-preview {
  width: min(100%, 360px);
  max-height: 240px;
  border-radius: 8px;
  object-fit: contain;
}

.oi-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin: 0;
}

.oi-detail-grid > div {
  padding: 12px;
  border-radius: 8px;
  background: var(--ov-surface-muted, #f5f7f4);
}

.oi-detail-grid dt {
  color: var(--ov-muted, #748276);
  font-size: 12px;
}

.oi-detail-grid dd {
  margin: 4px 0 0;
  overflow-wrap: anywhere;
  font-weight: 600;
}

.oi-report-form {
  display: grid;
  gap: 12px;
  padding-top: 14px;
  border-top: 1px solid var(--ov-border, #dce5dc);
}

.oi-report-form h4 {
  margin: 0;
}

.oi-report-form form {
  display: grid;
  gap: 14px;
}

.oi-report-mode {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  border: 0;
  padding: 0;
}

.oi-report-mode legend {
  margin-bottom: 8px;
  font-weight: 600;
}

.oi-confirm {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  max-width: 620px;
  font-size: 14px;
}

.oi-report-view a {
  color: #1d5e43;
}

.oi-notifications ul {
  display: grid;
  gap: 8px;
  padding: 0;
  list-style: none;
}

.oi-notifications li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--ov-border, #dce5dc);
}

@media (max-width: 700px) {
  .oi-dashboard {
    padding: 16px;
  }

  .oi-section,
  .oi-form,
  .oi-detail,
  .oi-notifications {
    padding: 15px;
  }

  .oi-section-heading,
  .oi-record {
    align-items: flex-start;
    flex-direction: column;
  }

  .oi-detail-grid {
    grid-template-columns: 1fr;
  }

  .oi-record-actions {
    width: 100%;
    justify-content: space-between;
  }
}
</style>
