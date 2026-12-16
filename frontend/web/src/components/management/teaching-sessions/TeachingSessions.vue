<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { CurrentUser } from '../../../services/auth'
import {
    getTeachingSession,
    listTeachingSessions,
    startTeachingSession,
    submitTeachingSessionFeedback,
    completeTeachingSession,
    getSessionAttendance,
    saveSessionAttendance,
    getSessionTopicProgress,
    saveSessionTopicProgress,
    SessionPlanServiceError,
    getSessionEngagement,
    saveSessionEngagement,
    listTLMCatalogue,
    getSessionTLMs,
    getSessionTLM,
    createSessionTLM,
    updateSessionTLM,
    deleteSessionTLM,
    downloadSessionTLMPhoto,
    getSessionEvidence,
    saveSessionEvidence,
    updateSessionEvidence,
    deleteSessionEvidence,
    downloadSessionEvidencePhoto,
    type SessionEvidence,
    type SessionEvidenceInput,
    type SessionEngagement,
    type TLMCatalogueItem,
    type SessionTLM,
    type SessionPlanTeachingSession,
    type TeachingSessionListFilters,
    type AttendanceStatus,
    type SessionTopicProgress,
} from '../../../services/sessionPlans'
import {
    listStudents,
    type Student,
} from '../../../services/students'
import {
    listClassDivisions,
    type ClassDivision,
} from '../../../services/classDivisions'
import {
    listParaTeachers,
    type ParaTeacher,
} from '../../../services/teachers'
import { compressEvidencePhoto } from '../../../services/photoProcessing'

const props = defineProps<{
    currentUser: CurrentUser | null
}>()

const canViewSessions = computed(
    () => props.currentUser?.permissions.includes('session.view') ?? false,
)
const canViewClasses = computed(
    () => props.currentUser?.permissions.includes('class.view') ?? false,
)
const canViewTeachers = computed(
    () => props.currentUser?.permissions.includes('session_plan.view_all') ?? false,
)

const sessions = ref<SessionPlanTeachingSession[]>([])
const classes = ref<ClassDivision[]>([])
const teachers = ref<ParaTeacher[]>([])
const selectedSession = ref<SessionPlanTeachingSession | null>(null)
const detailLoading = ref(false)
const detailError = ref('')
const actionLoading = ref(false)
const completionLoading = ref(false)
const completionError = ref('')
const completionMessage = ref('')
const actionError = ref('')
const feedbackRemarks = ref('')
const feedbackSaving = ref(false)
const feedbackError = ref('')
const feedbackMessage = ref('')
const attendanceStudents = ref<Student[]>([])
const attendanceValues = ref<Record<string, AttendanceStatus | ''>>({})
const attendanceSummary = ref<{
    total_students: number
    present: number
    absent: number
    attendance_percentage: number
} | null>(null)

const attendanceLoading = ref(false)
const attendanceSaving = ref(false)
const attendanceError = ref('')
const attendanceMessage = ref('')
const engagementRecord = ref<SessionEngagement | null>(null)
const engagementScore = ref<number | null>(null)
const engagementLoading = ref(false)
const engagementSaving = ref(false)
const engagementError = ref('')
const engagementMessage = ref('')
const topicProgress = ref<SessionTopicProgress | null>(null)
const topicProgressStatus = ref<'IN_PROGRESS' | 'COMPLETED'>('IN_PROGRESS')
const topicProgressNotes = ref('')
const topicProgressLoading = ref(false)
const topicProgressSaving = ref(false)
const topicProgressError = ref('')
const topicProgressMessage = ref('')
const tlmCatalogue = ref<TLMCatalogueItem[]>([])
const sessionTlms = ref<SessionTLM[]>([])

const selectedTlmId = ref('')
const tlmQuantity = ref(1)
const tlmUsage = ref('')
const tlmPhotoInput = ref<HTMLInputElement | null>(null)
const tlmPhotoFile = ref<File | null>(null)
const tlmPhotoCapturedAt = ref('')
const tlmPhotoUrl = ref('')
const tlmPhotoLoadingId = ref('')
const editingTlmId = ref('')
const editingTlmCatalogueId = ref('')
const editingTlmQuantity = ref(1)
const editingTlmUsage = ref('')
const editingTlmPhotoInput = ref<HTMLInputElement | null>(null)
const editingTlmPhotoFile = ref<File | null>(null)
const editingTlmPhotoCapturedAt = ref('')
const editingTlmRemovePhoto = ref(false)
const editingTlmSaving = ref(false)
const deletingTlmId = ref('')

const tlmCatalogueLoading = ref(false)
const sessionTlmsLoading = ref(false)
const tlmSaving = ref(false)

const tlmCatalogueError = ref('')
const tlmSaveError = ref('')
const sessionTlmsError = ref('')
const tlmMessage = ref('')
const evidenceRecord = ref<SessionEvidence | null>(null)
const evidencePhotoUrl = ref('')
const evidencePhotoFile = ref<File | null>(null)
const evidencePhotoInput = ref<HTMLInputElement | null>(null)
const evidenceCapturedAt = ref('')
const evidenceLatitude = ref<number | null>(null)
const evidenceLongitude = ref<number | null>(null)
const evidenceLoading = ref(false)
const evidenceSaving = ref(false)
const evidenceDeleting = ref(false)

const evidenceError = ref('')
const evidenceMessage = ref('')
const canSaveEngagement = computed(() => {
    if (engagementRecord.value) {
        return canUpdateEngagement.value
    }

    return canCreateEngagement.value
})
const attendanceSelectedCount = computed(
    () => Object.values(attendanceValues.value).filter(Boolean).length,
)

const attendanceComplete = computed(
    () => attendanceStudents.value.length > 0
        && attendanceSelectedCount.value === attendanceStudents.value.length,
)
const canUpdateSessions = computed(
    () => props.currentUser?.permissions.includes('session.update') ?? false,
)
const canViewStudents = computed(
    () => props.currentUser?.permissions.includes('student.view') ?? false,
)

const canViewAttendance = computed(
    () => props.currentUser?.permissions.includes('attendance.view') ?? false,
)

const canCreateAttendance = computed(
    () => props.currentUser?.permissions.includes('attendance.create') ?? false,
)
const canViewEngagement = computed(
    () => props.currentUser?.permissions.includes('engagement.view') ?? false,
)

const canCreateEngagement = computed(
    () => props.currentUser?.permissions.includes('engagement.create') ?? false,
)

const canUpdateEngagement = computed(
    () => props.currentUser?.permissions.includes('engagement.update') ?? false,
)
const canViewTlmCatalogue = computed(
    () => props.currentUser?.permissions.includes('tlm.view') ?? false,
)

const canViewSessionTlms = computed(
    () => props.currentUser?.permissions.includes('session_tlm.view') ?? false,
)

const canCreateSessionTlm = computed(
    () => props.currentUser?.permissions.includes('session_tlm.create') ?? false,
)
const canUpdateSessionTlm = computed(
    () => props.currentUser?.permissions.includes('session_tlm.update') ?? false,
)
const canDeleteSessionTlm = computed(
    () => props.currentUser?.permissions.includes('session_tlm.delete') ?? false,
)
const canViewSessionEvidence = computed(
    () => props.currentUser?.permissions.includes('session_evidence.view') ?? false,
)

const canCreateSessionEvidence = computed(
    () => props.currentUser?.permissions.includes('session_evidence.create') ?? false,
)

const canUpdateSessionEvidence = computed(
    () => props.currentUser?.permissions.includes('session_evidence.update') ?? false,
)

const canDeleteSessionEvidence = computed(
    () => props.currentUser?.permissions.includes('session_evidence.delete') ?? false,
)
const loading = ref(false)
const errorMessage = ref('')
const lookupMessage = ref('')

const statusFilter = ref('')
const dateFilter = ref('')
const classFilter = ref('')
const activityTypeFilter = ref<'CLASSROOM' | 'STEM_LAB' | ''>('')

const classOptions = computed(() =>
    [...classes.value].sort((a, b) =>
        a.class_level - b.class_level || a.division.localeCompare(b.division),
    ),
)

const classNames = computed(() => {
    const result = new Map<string, string>()
    for (const item of classes.value) {
        result.set(item.id, `Class ${item.class_level} · ${item.division}`)
    }
    return result
})

const teacherNames = computed(() => {
    const result = new Map<string, string>()
    for (const teacher of teachers.value) {
        result.set(teacher.id, teacher.full_name)
    }
    return result
})

function serviceMessage(reason: unknown, fallback: string): string {
    if (reason instanceof SessionPlanServiceError) return reason.message
    if (reason instanceof Error) return reason.message
    return fallback
}

function formatDate(value: string): string {
    if (!value) return '—'

    const date = new Date(`${value.slice(0, 10)}T12:00:00`)
    if (Number.isNaN(date.getTime())) return value

    return new Intl.DateTimeFormat('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
    }).format(date)
}

function closeSessionDetails(): void {
    clearEvidencePhotoUrl()
    clearTlmPhotoUrl()
    selectedSession.value = null
    topicProgress.value = null
}

function handleModalKeydown(event: KeyboardEvent): void {
    if (event.key === 'Escape' && selectedSession.value) {
        closeSessionDetails()
    }
}

function formatTime(value: string | null): string {
    if (!value) return '—'

    // Handle full ISO datetime values returned for actual session times.
    if (value.includes('T')) {
        const date = new Date(value)

        if (Number.isNaN(date.getTime())) return value

        return new Intl.DateTimeFormat('en-IN', {
            hour: '2-digit',
            minute: '2-digit',
            hour12: true,
        }).format(date)
    }

    // Handle planned time values such as HH:mm or HH:mm:ss.
    const match = value.match(/^(\d{1,2}):(\d{2})/)
    if (!match) return value

    const hours = Number(match[1])
    const minutes = match[2]
    const suffix = hours >= 12 ? 'PM' : 'AM'
    const displayHours = hours % 12 || 12

    return `${displayHours}:${minutes} ${suffix}`
}

function classLabel(id: string): string {
    return classNames.value.get(id) ?? 'Class unavailable'
}

function teacherLabel(id: string): string {
    return teacherNames.value.get(id) ?? 'Teacher unavailable'
}

function statusLabel(status: string): string {
    return status.replaceAll('_', ' ')
}

function activityTypeLabel(activityType: SessionPlanTeachingSession['activity_type']): string {
    if (activityType === 'CLASSROOM') return 'Classroom session'
    if (activityType === 'STEM_LAB') return 'STEM lab session'
    if (activityType === 'OBSERVATION') return 'School teacher observation'
    return 'Unclassified'
}

async function loadLookups(): Promise<void> {
    lookupMessage.value = ''

    const tasks: Promise<void>[] = []

    if (canViewClasses.value) {
        tasks.push(
            listClassDivisions()
                .then((result) => {
                    classes.value = result
                })
                .catch(() => {
                    lookupMessage.value = 'Class names could not be loaded.'
                }),
        )
    } else {
        classes.value = []
    }

    if (canViewTeachers.value) {
        tasks.push(
            listParaTeachers()
                .then((result) => {
                    teachers.value = result
                })
                .catch(() => {
                    lookupMessage.value = lookupMessage.value
                        ? `${lookupMessage.value} Teacher names could not be loaded.`
                        : 'Teacher names could not be loaded.'
                }),
        )
    } else {
        teachers.value = []
    }

    await Promise.all(tasks)
}

async function loadSessions(): Promise<void> {
    if (!canViewSessions.value) {
        sessions.value = []
        return
    }

    loading.value = true
    errorMessage.value = ''

    const filters: TeachingSessionListFilters = {}

    if (statusFilter.value) filters.status_filter = statusFilter.value
    if (dateFilter.value) filters.session_date = dateFilter.value
    if (classFilter.value) filters.class_division_id = classFilter.value
    if (activityTypeFilter.value) filters.activity_type_filter = activityTypeFilter.value

    try {
        sessions.value = await listTeachingSessions(filters)
    } catch (reason) {
        errorMessage.value = serviceMessage(
            reason,
            'Unable to load teaching sessions.',
        )
        sessions.value = []
    } finally {
        loading.value = false
    }
}

async function loadAttendance(session: SessionPlanTeachingSession): Promise<void> {
    attendanceStudents.value = []
    attendanceValues.value = {}
    attendanceSummary.value = null
    attendanceError.value = ''
    attendanceMessage.value = ''

    if (!canViewStudents.value || !canViewAttendance.value) {
        attendanceError.value =
            'Attendance requires student.view and attendance.view permissions.'
        return
    }

    attendanceLoading.value = true

    try {
        const [students, attendance] = await Promise.all([
            listStudents({
                class_division_id: session.class_division_id,
            }),
            getSessionAttendance(session.id),
        ])

        attendanceStudents.value = students.filter(
            student => student.status === 'ACTIVE',
        )

        const savedValues: Record<string, AttendanceStatus | ''> = {}

        const defaultStatus: AttendanceStatus | '' =
            session.status === 'IN_PROGRESS' ? 'PRESENT' : ''

        for (const student of attendanceStudents.value) {
            savedValues[student.id] = defaultStatus
        }

        for (const record of attendance.records) {
            if (record.student_id in savedValues) {
                savedValues[record.student_id] = record.status
            }
        }

        attendanceValues.value = savedValues
        attendanceSummary.value = attendance.summary
    } catch (reason) {
        attendanceError.value = serviceMessage(
            reason,
            'Unable to load the attendance roster.',
        )
    } finally {
        attendanceLoading.value = false
    }
}

async function loadEngagement(session: SessionPlanTeachingSession): Promise<void> {
    engagementRecord.value = null
    engagementScore.value = null
    engagementError.value = ''
    engagementMessage.value = ''

    if (!canViewEngagement.value) {
        engagementError.value =
            'You do not have permission to view session engagement.'
        return
    }

    engagementLoading.value = true

    try {
        const result = await getSessionEngagement(session.id)

        engagementRecord.value = result
        engagementScore.value = result?.score ?? null
    } catch (reason) {
        engagementError.value = serviceMessage(
            reason,
            'Unable to load session engagement.',
        )
    } finally {
        engagementLoading.value = false
    }
}

async function loadTopicProgress(session: SessionPlanTeachingSession): Promise<void> {
    topicProgress.value = null
    topicProgressStatus.value = 'IN_PROGRESS'
    topicProgressNotes.value = ''
    topicProgressError.value = ''
    topicProgressMessage.value = ''
    topicProgressLoading.value = true

    try {
        topicProgress.value = await getSessionTopicProgress(session.id)
        topicProgressStatus.value = topicProgress.value.progress_status ?? 'IN_PROGRESS'
        topicProgressNotes.value = topicProgress.value.progress_notes ?? ''
    } catch (reason) {
        topicProgressError.value = serviceMessage(
            reason,
            'Unable to load planned-topic progress.',
        )
    } finally {
        topicProgressLoading.value = false
    }
}

async function saveTopicProgress(): Promise<void> {
    const session = selectedSession.value
    const currentProgress = topicProgress.value
    if (
        !session
        || !currentProgress?.topic_id
        || topicProgressSaving.value
        || !canUpdateSessions.value
    ) return

    topicProgressSaving.value = true
    topicProgressError.value = ''
    topicProgressMessage.value = ''

    try {
        const saved = await saveSessionTopicProgress(
            session.id,
            topicProgressStatus.value,
            topicProgressNotes.value.trim() || null,
        )
        topicProgress.value = {
            ...currentProgress,
            progress_status: saved.progress_status,
            progress_notes: saved.progress_notes,
        }
        topicProgressStatus.value = saved.progress_status
        topicProgressNotes.value = saved.progress_notes ?? ''
        topicProgressMessage.value = 'Topic progress saved successfully.'
    } catch (reason) {
        topicProgressError.value = serviceMessage(
            reason,
            'Unable to save planned-topic progress.',
        )
    } finally {
        topicProgressSaving.value = false
    }
}

async function loadTlmCatalogue(): Promise<void> {
    tlmCatalogue.value = []
    tlmCatalogueError.value = ''
    selectedTlmId.value = ''

    if (!canViewTlmCatalogue.value) {
        tlmCatalogueError.value =
            'You do not have permission to view the TLM catalogue.'
        return
    }

    tlmCatalogueLoading.value = true

    try {
        tlmCatalogue.value = await listTLMCatalogue()
    } catch (reason) {
        tlmCatalogueError.value = serviceMessage(
            reason,
            'Unable to load the TLM catalogue.',
        )
    } finally {
        tlmCatalogueLoading.value = false
    }
}

async function loadSessionTlms(
    session: SessionPlanTeachingSession,
): Promise<void> {
    clearTlmPhotoUrl()
    sessionTlms.value = []
    editingTlmId.value = ''
    editingTlmPhotoFile.value = null
    tlmPhotoFile.value = null
    sessionTlmsError.value = ''
    tlmMessage.value = ''

    if (!canViewSessionTlms.value) {
        sessionTlmsError.value =
            'You do not have permission to view TLM usage records.'
        return
    }

    sessionTlmsLoading.value = true

    try {
        const result = await getSessionTLMs(session.id)
        sessionTlms.value = result.items
    } catch (reason) {
        sessionTlmsError.value = serviceMessage(
            reason,
            'Unable to load session TLM records.',
        )
    } finally {
        sessionTlmsLoading.value = false
    }
}

function clearTlmPhotoUrl(): void {
    if (tlmPhotoUrl.value) {
        URL.revokeObjectURL(tlmPhotoUrl.value)
        tlmPhotoUrl.value = ''
    }
    tlmPhotoLoadingId.value = ''
}

async function viewTlmPhoto(item: SessionTLM): Promise<void> {
    const session = selectedSession.value
    if (!session || !item.photo_id || !canViewSessionTlms.value) return

    if (tlmPhotoLoadingId.value === item.id) return
    clearTlmPhotoUrl()
    tlmPhotoLoadingId.value = item.id
    tlmSaveError.value = ''
    try {
        const photo = await downloadSessionTLMPhoto(session.id, item.id)
        if (selectedSession.value?.id !== session.id) return
        tlmPhotoUrl.value = URL.createObjectURL(photo)
    } catch (reason) {
        tlmSaveError.value = serviceMessage(reason, 'Unable to load the TLM photo.')
    } finally {
        tlmPhotoLoadingId.value = ''
    }
}

async function handleTlmPhotoSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]
    tlmPhotoFile.value = null
    tlmSaveError.value = ''
    if (!file) return
    if (!['image/jpeg', 'image/jpg'].includes(file.type)) {
        tlmSaveError.value = 'Please select a JPEG/JPG image.'
        input.value = ''
        return
    }
    try {
        tlmPhotoFile.value = await compressEvidencePhoto(file)
        tlmPhotoCapturedAt.value = new Date().toISOString()
    } catch (reason) {
        tlmSaveError.value = reason instanceof Error
            ? reason.message
            : 'Unable to prepare the TLM photograph.'
        input.value = ''
    }
}

async function handleEditingTlmPhotoSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]
    editingTlmPhotoFile.value = null
    tlmSaveError.value = ''
    if (!file) return
    if (!['image/jpeg', 'image/jpg'].includes(file.type)) {
        tlmSaveError.value = 'Please select a JPEG/JPG image.'
        input.value = ''
        return
    }
    try {
        editingTlmPhotoFile.value = await compressEvidencePhoto(file)
        editingTlmPhotoCapturedAt.value = new Date().toISOString()
        editingTlmRemovePhoto.value = false
    } catch (reason) {
        tlmSaveError.value = reason instanceof Error
            ? reason.message
            : 'Unable to prepare the TLM photograph.'
        input.value = ''
    }
}

async function editSessionTlm(item: SessionTLM): Promise<void> {
    const session = selectedSession.value
    if (!session || !canUpdateSessionTlm.value) return
    tlmSaveError.value = ''
    try {
        const detail = await getSessionTLM(session.id, item.id)
        editingTlmId.value = detail.id
        editingTlmCatalogueId.value = detail.tlm_id
        editingTlmQuantity.value = detail.quantity
        editingTlmUsage.value = detail.usage ?? ''
        editingTlmPhotoFile.value = null
        editingTlmRemovePhoto.value = false
    } catch (reason) {
        tlmSaveError.value = serviceMessage(reason, 'Unable to load TLM details.')
    }
}

function cancelEditSessionTlm(): void {
    editingTlmId.value = ''
    editingTlmCatalogueId.value = ''
    editingTlmPhotoFile.value = null
    editingTlmRemovePhoto.value = false
    if (editingTlmPhotoInput.value) editingTlmPhotoInput.value.value = ''
}

async function saveSessionTlmEdit(): Promise<void> {
    const session = selectedSession.value
    const item = sessionTlms.value.find(record => record.id === editingTlmId.value)
    if (
        !session || !item || !canUpdateSessionTlm.value
        || !Number.isInteger(editingTlmQuantity.value) || editingTlmQuantity.value < 1
        || editingTlmSaving.value
    ) return

    editingTlmSaving.value = true
    tlmSaveError.value = ''
    tlmMessage.value = ''
    try {
        const location = editingTlmPhotoFile.value
            ? await captureSessionPhotoLocation()
            : null
        const updated = await updateSessionTLM(session.id, item.id, {
            tlm_id: editingTlmCatalogueId.value,
            quantity: editingTlmQuantity.value,
            usage: editingTlmUsage.value.trim() || null,
            ...(editingTlmRemovePhoto.value ? { remove_photo: true } : {}),
            ...(editingTlmPhotoFile.value && location
                ? {
                    photo: editingTlmPhotoFile.value,
                    captured_at: editingTlmPhotoCapturedAt.value,
                    latitude: location.latitude,
                    longitude: location.longitude,
                }
                : {}),
        })
        sessionTlms.value = sessionTlms.value.map(record =>
            record.id === updated.id ? updated : record,
        )
        clearTlmPhotoUrl()
        cancelEditSessionTlm()
        tlmMessage.value = 'TLM usage updated successfully.'
    } catch (reason) {
        tlmSaveError.value = serviceMessage(reason, 'Unable to update TLM usage.')
    } finally {
        editingTlmSaving.value = false
    }
}

async function removeSessionTlm(item: SessionTLM): Promise<void> {
    const session = selectedSession.value
    if (!session || !canDeleteSessionTlm.value || deletingTlmId.value) return
    if (!window.confirm(`Delete ${item.tlm_name} from this session?`)) return

    deletingTlmId.value = item.id
    tlmSaveError.value = ''
    tlmMessage.value = ''
    try {
        await deleteSessionTLM(session.id, item.id)
        sessionTlms.value = sessionTlms.value.filter(record => record.id !== item.id)
        if (editingTlmId.value === item.id) cancelEditSessionTlm()
        clearTlmPhotoUrl()
        tlmMessage.value = 'TLM usage deleted successfully.'
    } catch (reason) {
        tlmSaveError.value = serviceMessage(reason, 'Unable to delete TLM usage.')
    } finally {
        deletingTlmId.value = ''
    }
}

function clearEvidencePhotoUrl(): void {
    if (evidencePhotoUrl.value) {
        URL.revokeObjectURL(evidencePhotoUrl.value)
        evidencePhotoUrl.value = ''
    }
}

function resetSessionEvidence(): void {
    clearEvidencePhotoUrl()

    evidenceRecord.value = null
    evidencePhotoFile.value = null
    evidenceCapturedAt.value = ''
    evidenceLatitude.value = null
    evidenceLongitude.value = null

    evidenceError.value = ''
    evidenceMessage.value = ''
}

async function loadSessionEvidence(
    session: SessionPlanTeachingSession,
): Promise<void> {
    resetSessionEvidence()

    if (!canViewSessionEvidence.value) {
        evidenceError.value =
            'You do not have permission to view session evidence.'
        return
    }

    evidenceLoading.value = true

    try {
        const result = await getSessionEvidence(session.id)

        evidenceRecord.value = result

        if (result) {
            const photo = await downloadSessionEvidencePhoto(session.id)
            if (selectedSession.value?.id !== session.id) return
            evidencePhotoUrl.value = URL.createObjectURL(photo)
        }
    } catch (reason) {
        evidenceError.value = serviceMessage(
            reason,
            'Unable to load session evidence.',
        )
    } finally {
        evidenceLoading.value = false
    }
}

async function handleEvidencePhotoSelected(event: Event): Promise<void> {
    const target = event.target as HTMLInputElement
    const file = target.files?.[0]

    evidenceError.value = ''
    evidenceMessage.value = ''
    evidencePhotoFile.value = null

    if (!file) return

    if (!['image/jpeg', 'image/jpg'].includes(file.type)) {
        evidenceError.value = 'Please select a JPEG/JPG image.'
        target.value = ''
        return
    }

    try {
        const processedFile = await compressEvidencePhoto(file)

        evidencePhotoFile.value = processedFile
        evidenceCapturedAt.value = new Date().toISOString()

        evidenceMessage.value = processedFile.size < file.size
            ? `Photograph compressed from ${(file.size / 1024 / 1024).toFixed(2)} MiB to ${(processedFile.size / 1024 / 1024).toFixed(2)} MiB.`
            : `Photograph ready: ${(processedFile.size / 1024).toFixed(0)} KiB.`
    } catch (reason) {
        evidenceError.value = reason instanceof Error
            ? reason.message
            : 'Unable to prepare the photograph for upload.'

        target.value = ''
    }
}

function captureSessionPhotoLocation(): Promise<{
    latitude: number
    longitude: number
}> {
    return new Promise((resolve, reject) => {
        if (!navigator.geolocation) {
            reject(new Error('Geolocation is not supported by this browser.'))
            return
        }

        navigator.geolocation.getCurrentPosition(
            position => {
                resolve({
                    latitude: position.coords.latitude,
                    longitude: position.coords.longitude,
                })
            },
            () => {
                reject(new Error(
                    'Location permission is required to save the session photo.',
                ))
            },
            {
                enableHighAccuracy: true,
                timeout: 15000,
                maximumAge: 0,
            },
        )
    })
}

async function saveEvidence(): Promise<void> {
    const session = selectedSession.value
    const file = evidencePhotoFile.value
    const isExisting = Boolean(evidenceRecord.value)

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !file
        || evidenceSaving.value
        || (isExisting && !canUpdateSessionEvidence.value)
        || (!isExisting && !canCreateSessionEvidence.value)
    ) {
        return
    }

    evidenceSaving.value = true
    evidenceError.value = ''
    evidenceMessage.value = ''

    try {
        const location = await captureSessionPhotoLocation()

        evidenceLatitude.value = location.latitude
        evidenceLongitude.value = location.longitude

        const input: SessionEvidenceInput = {
            photo: file,
            captured_at: evidenceCapturedAt.value,
            latitude: location.latitude,
            longitude: location.longitude,
        }

        const result = isExisting
            ? await updateSessionEvidence(session.id, input)
            : await saveSessionEvidence(session.id, input)

        evidenceRecord.value = result
        evidencePhotoFile.value = null

        if (evidencePhotoInput.value) {
            evidencePhotoInput.value.value = ''
        }

        clearEvidencePhotoUrl()

        const photo = await downloadSessionEvidencePhoto(session.id)
        evidencePhotoUrl.value = URL.createObjectURL(photo)

        evidenceMessage.value = isExisting
            ? 'Session evidence updated successfully.'
            : 'Session evidence saved successfully.'
    } catch (reason) {
        evidenceError.value = serviceMessage(
            reason,
            'Unable to save session evidence.',
        )
    } finally {
        evidenceSaving.value = false
    }
}

async function removeSessionEvidence(): Promise<void> {
    const session = selectedSession.value

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !evidenceRecord.value
        || !canDeleteSessionEvidence.value
        || evidenceDeleting.value
    ) {
        return
    }

    evidenceDeleting.value = true
    evidenceError.value = ''
    evidenceMessage.value = ''

    try {
        await deleteSessionEvidence(session.id)

        resetSessionEvidence()
        evidenceMessage.value = 'Session evidence deleted successfully.'
    } catch (reason) {
        evidenceError.value = serviceMessage(
            reason,
            'Unable to delete session evidence.',
        )
    } finally {
        evidenceDeleting.value = false
    }
}

async function addSessionTlm(): Promise<void> {
    const session = selectedSession.value
    const quantity = tlmQuantity.value

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !canCreateSessionTlm.value
        || !selectedTlmId.value
        || !Number.isInteger(quantity)
        || quantity < 1
        || tlmSaving.value
    ) {
        return
    }

    tlmSaving.value = true
    tlmSaveError.value = ''
    tlmMessage.value = ''

    try {
        const location = tlmPhotoFile.value
            ? await captureSessionPhotoLocation()
            : null
        const result = await createSessionTLM(session.id, {
            tlm_id: selectedTlmId.value,
            quantity,
            usage: tlmUsage.value.trim() || undefined,
            ...(tlmPhotoFile.value && location
                ? {
                    photo: tlmPhotoFile.value,
                    captured_at: tlmPhotoCapturedAt.value,
                    latitude: location.latitude,
                    longitude: location.longitude,
                }
                : {}),
        })

        if (canViewSessionTlms.value) {
            sessionTlms.value = [...sessionTlms.value, result]
        }

        selectedTlmId.value = ''
        tlmQuantity.value = 1
        tlmUsage.value = ''
        tlmPhotoFile.value = null
        tlmPhotoCapturedAt.value = ''
        if (tlmPhotoInput.value) tlmPhotoInput.value.value = ''

        tlmMessage.value = 'TLM usage saved successfully.'
    } catch (reason) {
        tlmSaveError.value = serviceMessage(
            reason,
            'Unable to save TLM usage.',
        )
    } finally {
        tlmSaving.value = false
    }
}

async function saveAttendance(): Promise<void> {
    const session = selectedSession.value

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !canCreateAttendance.value
        || !attendanceComplete.value
        || attendanceSaving.value
    ) {
        return
    }

    attendanceSaving.value = true
    attendanceError.value = ''
    attendanceMessage.value = ''

    try {
        const records = attendanceStudents.value.map(student => ({
            student_id: student.id,
            status: attendanceValues.value[student.id] as AttendanceStatus,
        }))

        const result = await saveSessionAttendance(session.id, records)

        attendanceSummary.value = result.summary
        attendanceMessage.value = 'Attendance saved successfully.'
    } catch (reason) {
        attendanceError.value = serviceMessage(
            reason,
            'Unable to save attendance.',
        )
    } finally {
        attendanceSaving.value = false
    }
}

async function saveEngagement(): Promise<void> {
    const session = selectedSession.value
    const score = engagementScore.value

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !canSaveEngagement.value
        || score === null
        || !Number.isInteger(score)
        || score < 1
        || score > 10
        || engagementSaving.value
    ) {
        return
    }

    engagementSaving.value = true
    engagementError.value = ''
    engagementMessage.value = ''

    try {
        const result = await saveSessionEngagement(session.id, score)

        engagementRecord.value = result
        engagementScore.value = result.score
        engagementMessage.value = 'Student engagement score saved successfully.'
    } catch (reason) {
        engagementError.value = serviceMessage(
            reason,
            'Unable to save the engagement score.',
        )
    } finally {
        engagementSaving.value = false
    }
}

async function openSessionDetails(session: SessionPlanTeachingSession): Promise<void> {
    selectedSession.value = session
    detailLoading.value = true
    detailError.value = ''
    actionError.value = ''

    try {
        selectedSession.value = await getTeachingSession(session.id)
        feedbackRemarks.value = selectedSession.value.remarks ?? ''
        feedbackError.value = ''
        feedbackMessage.value = ''
        if (
            selectedSession.value.status === 'IN_PROGRESS'
            || selectedSession.value.status === 'COMPLETED'
        ) {
            const tasks: Promise<void>[] = [
                loadAttendance(selectedSession.value),
                loadEngagement(selectedSession.value),
                loadTopicProgress(selectedSession.value),
                loadSessionTlms(selectedSession.value),
                loadSessionEvidence(selectedSession.value),
            ]
            if (selectedSession.value.status === 'IN_PROGRESS') {
                tasks.push(loadTlmCatalogue())
            } else {
                tlmCatalogue.value = []
                tlmCatalogueError.value = ''
                selectedTlmId.value = ''
            }
            await Promise.all(tasks)
        } else {
            attendanceStudents.value = []
            attendanceValues.value = {}
            attendanceSummary.value = null
            attendanceError.value = ''
            attendanceMessage.value = ''
            engagementRecord.value = null
            engagementScore.value = null
            engagementError.value = ''
            engagementMessage.value = ''
            topicProgress.value = null
            topicProgressError.value = ''
            topicProgressMessage.value = ''
            tlmCatalogue.value = []
            sessionTlms.value = []
            selectedTlmId.value = ''
            tlmQuantity.value = 1
            tlmUsage.value = ''
            tlmCatalogueError.value = ''
            sessionTlmsError.value = ''
            tlmSaveError.value = ''
            tlmMessage.value = ''
            resetSessionEvidence()
        }
    } catch (reason) {
        detailError.value = serviceMessage(
            reason,
            'Unable to load session details.',
        )
    } finally {
        detailLoading.value = false
    }
}

async function startSelectedSession(): Promise<void> {
    const session = selectedSession.value

    if (!session || session.status !== 'PLANNED' || !canUpdateSessions.value) {
        return
    }

    actionLoading.value = true
    actionError.value = ''

    try {
        const updatedSession = await startTeachingSession(session.id)
        selectedSession.value = updatedSession
        await Promise.all([
            loadAttendance(updatedSession),
            loadEngagement(updatedSession),
            loadTopicProgress(updatedSession),
            loadTlmCatalogue(),
            loadSessionTlms(updatedSession),
            loadSessionEvidence(updatedSession),
        ])

        const index = sessions.value.findIndex(
            (item) => item.id === updatedSession.id,
        )

        if (index !== -1) {
            sessions.value[index] = updatedSession
        }
    } catch (reason) {
        actionError.value = serviceMessage(
            reason,
            'Unable to start the teaching session.',
        )
    } finally {
        actionLoading.value = false
    }
}

async function submitSessionFeedback(): Promise<void> {
    const session = selectedSession.value

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !canUpdateSessions.value
        || feedbackSaving.value
    ) {
        return
    }

    feedbackSaving.value = true
    feedbackError.value = ''
    feedbackMessage.value = ''

    try {
        const updatedSession = await submitTeachingSessionFeedback(
            session.id,
            feedbackRemarks.value.trim() || null,
        )

        selectedSession.value = updatedSession
        feedbackRemarks.value = updatedSession.remarks ?? ''

        const index = sessions.value.findIndex(
            (item) => item.id === updatedSession.id,
        )

        if (index !== -1) {
            sessions.value[index] = updatedSession
        }

        feedbackMessage.value = 'Session feedback submitted successfully.'
    } catch (reason) {
        feedbackError.value = serviceMessage(
            reason,
            'Unable to submit session feedback.',
        )
    } finally {
        feedbackSaving.value = false
    }
}

async function completeSelectedSession(): Promise<void> {
    const session = selectedSession.value

    if (
        !session
        || session.status !== 'IN_PROGRESS'
        || !canUpdateSessions.value
        || completionLoading.value
    ) {
        return
    }

    completionLoading.value = true
    completionError.value = ''
    completionMessage.value = ''

    try {
        const updatedSession = await completeTeachingSession(session.id)

        selectedSession.value = updatedSession

        const index = sessions.value.findIndex(
            (item) => item.id === updatedSession.id,
        )

        if (index !== -1) {
            sessions.value[index] = updatedSession
        }

        completionMessage.value = 'Teaching session completed successfully.'
    } catch (reason) {
        completionError.value = serviceMessage(
            reason,
            'Unable to complete the teaching session.',
        )
    } finally {
        completionLoading.value = false
    }
}

async function loadPage(): Promise<void> {
    if (!canViewSessions.value) return

    await Promise.all([
        loadSessions(),
        loadLookups(),
    ])
}

function clearFilters(): void {
    statusFilter.value = ''
    dateFilter.value = ''
    classFilter.value = ''
    activityTypeFilter.value = ''
    void loadSessions()
}

onMounted(() => {
    window.addEventListener('keydown', handleModalKeydown)
    void loadPage()
})

onBeforeUnmount(() => {
    window.removeEventListener('keydown', handleModalKeydown)
    clearEvidencePhotoUrl()
    clearTlmPhotoUrl()
})

watch(
    () => props.currentUser?.user_id,
    () => {
        void loadPage()
    },
)
</script>

<template>
    <section class="teaching-sessions">
        <header class="page-header">
            <div>
                <h2>Teaching Sessions</h2>
                <p class="page-description">
                    View and monitor scheduled and completed teaching sessions.
                </p>
            </div>

            <button v-if="canViewSessions" type="button" class="refresh-button" :disabled="loading" @click="loadPage">
                Refresh
            </button>
        </header>

        <div v-if="!canViewSessions" class="message-panel">
            You do not have permission to view teaching sessions.
        </div>

        <template v-else>
            <div class="filters-panel">
                <div class="filter-field">
                    <label for="session-status">Status</label>
                    <select id="session-status" v-model="statusFilter">
                        <option value="">All statuses</option>
                        <option value="PLANNED">Planned</option>
                        <option value="IN_PROGRESS">In progress</option>
                        <option value="COMPLETED">Completed</option>
                        <option value="CANCELLED">Cancelled</option>
                    </select>
                </div>

                <div class="filter-field">
                    <label for="session-date">Session date</label>
                    <input id="session-date" v-model="dateFilter" type="date">
                </div>

                <div v-if="canViewClasses" class="filter-field">
                    <label for="session-class">Class</label>
                    <select id="session-class" v-model="classFilter">
                        <option value="">All classes</option>
                        <option v-for="item in classOptions" :key="item.id" :value="item.id">
                            Class {{ item.class_level }} · {{ item.division }}
                        </option>
                    </select>
                </div>

                <div class="filter-field">
                    <label for="session-activity-type">Activity</label>
                    <select id="session-activity-type" v-model="activityTypeFilter">
                        <option value="">All activities</option>
                        <option value="CLASSROOM">Classroom session</option>
                        <option value="STEM_LAB">STEM lab session</option>
                    </select>
                </div>

                <div class="filter-actions">
                    <button type="button" class="primary-button" :disabled="loading" @click="loadSessions">
                        Apply filters
                    </button>
                    <button type="button" class="secondary-button" :disabled="loading" @click="clearFilters">
                        Clear
                    </button>
                </div>
            </div>

            <p v-if="lookupMessage" class="lookup-message">
                {{ lookupMessage }}
            </p>

            <div v-if="selectedSession" class="modal-backdrop" @click.self="closeSessionDetails">
                <section class="detail-modal" role="dialog" aria-modal="true" aria-labelledby="session-modal-title">
                    <div class="detail-header">
                        <h3 id="session-modal-title">Teaching Session Details</h3>
                        <button type="button" class="secondary-button" @click="closeSessionDetails">
                            Close
                        </button>
                    </div>

                    <p v-if="detailLoading" class="message-panel">
                        Loading session details…
                    </p>

                    <p v-else-if="detailError" class="error-panel">
                        {{ detailError }}
                    </p>

                    <template v-else>
                        <div class="detail-grid">
                            <div>
                                <span class="detail-label">Date</span>
                                <strong>{{ formatDate(selectedSession.session_date) }}</strong>
                            </div>

                            <div>
                                <span class="detail-label">Status</span>
                                <strong>{{ statusLabel(selectedSession.status) }}</strong>
                            </div>

                            <div>
                                <span class="detail-label">Class</span>
                                <strong>
                                    {{ canViewClasses
                                        ? classLabel(selectedSession.class_division_id)
                                        : '—' }}
                                </strong>
                            </div>

                            <div>
                                <span class="detail-label">Activity</span>
                                <strong>{{ activityTypeLabel(selectedSession.activity_type) }}</strong>
                            </div>

                            <div>
                                <span class="detail-label">Para-teacher</span>
                                <strong>
                                    {{ canViewTeachers
                                        ? teacherLabel(selectedSession.para_teacher_id)
                                        : '—' }}
                                </strong>
                            </div>

                            <div>
                                <span class="detail-label">Planned time</span>
                                <strong>
                                    {{ formatTime(selectedSession.planned_start_time) }}
                                    <span v-if="selectedSession.planned_end_time">
                                        – {{ formatTime(selectedSession.planned_end_time) }}
                                    </span>
                                </strong>
                            </div>

                            <div>
                                <span class="detail-label">Actual start</span>
                                <strong>{{ formatTime(selectedSession.actual_start_time) }}</strong>
                            </div>

                            <div>
                                <span class="detail-label">Actual end</span>
                                <strong>{{ formatTime(selectedSession.actual_end_time) }}</strong>
                            </div>

                            <div>
                                <span class="detail-label">Duration</span>
                                <strong>
                                    {{ selectedSession.duration_minutes != null
                                        ? `${selectedSession.duration_minutes} min`
                                        : '—' }}
                                </strong>
                            </div>

                            <div>
                                <span class="detail-label">Feedback</span>
                                <strong>
                                    {{ selectedSession.feedback_submitted ? 'Submitted' : 'Pending' }}
                                </strong>
                            </div>

                            <div>
                                <span class="detail-label">Session Plan linked</span>
                                <strong>
                                    {{ selectedSession.session_plan_item_id ? 'Yes' : 'No' }}
                                </strong>
                            </div>
                        </div>

                        <div v-if="selectedSession.status === 'IN_PROGRESS' || selectedSession.status === 'COMPLETED'" class="attendance-section">
                            <div class="attendance-header">
                                <h4>Student Attendance</h4>
                                <span v-if="attendanceStudents.length">
                                    {{ attendanceSelectedCount }} / {{ attendanceStudents.length }} marked
                                </span>
                            </div>

                            <p v-if="attendanceLoading" class="message-panel">
                                Loading student roster and attendance…
                            </p>

                            <p v-else-if="attendanceError" class="error-panel">
                                {{ attendanceError }}
                            </p>

                            <template v-else>
                                <div v-if="attendanceSummary" class="attendance-summary">
                                    <span>Total: {{ attendanceSummary.total_students }}</span>
                                    <span>Present: {{ attendanceSummary.present }}</span>
                                    <span>Absent: {{ attendanceSummary.absent }}</span>
                                    <span>Attendance: {{ attendanceSummary.attendance_percentage }}%</span>
                                </div>

                                <p v-if="attendanceMessage" class="success-message">
                                    {{ attendanceMessage }}
                                </p>

                                <div v-if="attendanceStudents.length" class="attendance-table-wrapper">
                                    <table class="attendance-table">
                                        <thead>
                                            <tr>
                                                <th>Roll No.</th>
                                                <th>Student Name</th>
                                                <th>Attendance</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="student in attendanceStudents" :key="student.id">
                                                <td>{{ student.roll_no }}</td>
                                                <td>{{ student.full_name }}</td>
                                                <td>
                                                    <select v-model="attendanceValues[student.id]"
                                                        :disabled="selectedSession.status !== 'IN_PROGRESS' || !canCreateAttendance || attendanceSaving"
                                                        aria-label="Attendance status">
                                                        <option v-if="attendanceValues[student.id] === ''" value="">Select</option>
                                                        <option value="PRESENT">Present</option>
                                                        <option value="ABSENT">Absent</option>
                                                    </select>
                                                </td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>

                                <p v-else-if="!attendanceError" class="message-panel">
                                    No active students were found for this class.
                                </p>

                                <p v-if="selectedSession.status === 'IN_PROGRESS' && !canCreateAttendance" class="detail-hint">
                                    You do not have permission to record attendance.
                                </p>

                                <div v-if="selectedSession.status === 'IN_PROGRESS'" class="attendance-actions">
                                    <span v-if="attendanceStudents.length && !attendanceComplete" class="detail-hint">
                                        Please mark all {{ attendanceStudents.length }} active students.
                                    </span>

                                    <button v-if="canCreateAttendance" type="button" class="primary-button"
                                        :disabled="!attendanceComplete || attendanceSaving || attendanceLoading"
                                        @click="saveAttendance">
                                        {{ attendanceSaving ? 'Saving…' : 'Save Attendance' }}
                                    </button>
                                </div>
                            </template>
                        </div>
                        <div v-if="selectedSession.status === 'IN_PROGRESS' || selectedSession.status === 'COMPLETED'" class="attendance-section">
                            <div class="attendance-header">
                                <h4>Student Engagement</h4>
                                <span v-if="engagementRecord">Score saved</span>
                            </div>

                            <p v-if="engagementLoading" class="message-panel">
                                Loading engagement score…
                            </p>

                            <p v-else-if="engagementError" class="error-panel">
                                {{ engagementError }}
                            </p>

                            <template v-else>
                                <div class="filter-field">
                                    <label for="engagement-score">Engagement score (1–10)</label>
                                    <select id="engagement-score" v-model.number="engagementScore"
                                        :disabled="selectedSession.status !== 'IN_PROGRESS' || !canSaveEngagement || engagementSaving">
                                        <option :value="null">Select score</option>
                                        <option v-for="score in 10" :key="score" :value="score">
                                            {{ score }}
                                        </option>
                                    </select>
                                </div>

                                <p v-if="engagementMessage" class="success-message">
                                    {{ engagementMessage }}
                                </p>

                                <p v-if="selectedSession.status === 'IN_PROGRESS' && !canSaveEngagement" class="detail-hint">
                                    You do not have permission to {{ engagementRecord ? 'update' : 'create' }} this
                                    engagement score.
                                </p>

                                <div v-if="selectedSession.status === 'IN_PROGRESS'" class="attendance-actions">
                                    <button v-if="canSaveEngagement" type="button" class="primary-button"
                                        :disabled="engagementScore === null || engagementSaving || engagementLoading"
                                        @click="saveEngagement">
                                        {{ engagementSaving ? 'Saving…' : 'Save Engagement' }}
                                    </button>
                                </div>
                            </template>
                        </div>
                        <div v-if="selectedSession.status === 'IN_PROGRESS' || selectedSession.status === 'COMPLETED'" class="attendance-section">
                            <div class="attendance-header">
                                <h4>Planned-topic Progress</h4>
                                <span v-if="topicProgress?.progress_status">
                                    {{ topicProgress.progress_status === 'COMPLETED' ? 'Completed' : 'In progress' }}
                                </span>
                            </div>

                            <p v-if="topicProgressLoading" class="message-panel">
                                Loading planned-topic progress…
                            </p>
                            <p v-else-if="topicProgressError" class="error-panel" role="alert">
                                {{ topicProgressError }}
                            </p>
                            <template v-else-if="topicProgress?.topic_id">
                                <p class="detail-hint">Topic: {{ topicProgress.topic_name }}</p>
                                <div class="filter-field">
                                    <label for="topic-progress-status">Progress</label>
                                    <select id="topic-progress-status" v-model="topicProgressStatus"
                                        :disabled="selectedSession.status !== 'IN_PROGRESS' || !canUpdateSessions || topicProgressSaving">
                                        <option value="IN_PROGRESS">In progress</option>
                                        <option value="COMPLETED">Completed</option>
                                    </select>
                                </div>
                                <div class="filter-field">
                                    <label for="topic-progress-notes">Notes (optional)</label>
                                    <textarea id="topic-progress-notes" v-model="topicProgressNotes" rows="2"
                                        maxlength="2000"
                                        :disabled="selectedSession.status !== 'IN_PROGRESS' || !canUpdateSessions || topicProgressSaving"></textarea>
                                </div>
                                <p v-if="topicProgressMessage" class="success-message" role="status">
                                    {{ topicProgressMessage }}
                                </p>
                                <p v-if="selectedSession.status === 'IN_PROGRESS' && !canUpdateSessions" class="detail-hint">
                                    You do not have permission to update planned-topic progress.
                                </p>
                                <div v-else-if="selectedSession.status === 'IN_PROGRESS'" class="attendance-actions">
                                    <button type="button" class="primary-button"
                                        :disabled="topicProgressSaving || topicProgressLoading"
                                        @click="saveTopicProgress">
                                        {{ topicProgressSaving ? 'Saving…' : 'Save Progress' }}
                                    </button>
                                </div>
                            </template>
                            <p v-else class="message-panel">
                                No topic is linked to this planned session.
                            </p>
                        </div>
                        <!-- Teaching-Learning Materials -->
                        <div v-if="selectedSession.status === 'IN_PROGRESS' || selectedSession.status === 'COMPLETED'" class="attendance-section">
                            <div class="attendance-header">
                                <h4>Teaching-Learning Materials (TLM)</h4>
                                <span v-if="canViewSessionTlms">
                                    {{ sessionTlms.length }} recorded
                                </span>
                            </div>

                            <p v-if="tlmCatalogueLoading || sessionTlmsLoading" class="message-panel">
                                Loading TLM information…
                            </p>

                            <p v-if="tlmCatalogueError" class="error-panel">
                                {{ tlmCatalogueError }}
                            </p>

                            <p v-if="sessionTlmsError" class="error-panel">
                                {{ sessionTlmsError }}
                            </p>

                            <!-- Previously recorded TLM usage -->
                            <div v-if="canViewSessionTlms && !sessionTlmsLoading && !sessionTlmsError">
                                <div v-if="sessionTlms.length" class="attendance-table-wrapper">
                                    <table class="attendance-table">
                                        <thead>
                                            <tr>
                                                <th>TLM</th>
                                                <th>Quantity</th>
                                                <th>Usage</th>
                                                <th>Actions</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="item in sessionTlms" :key="item.id">
                                                <td>{{ item.tlm_name }}</td>
                                                <td>{{ item.quantity }}</td>
                                                <td>{{ item.usage || '—' }}</td>
                                                <td>
                                                    <button v-if="item.photo_id && canViewSessionTlms" type="button"
                                                        class="secondary-button"
                                                        :disabled="tlmPhotoLoadingId === item.id"
                                                        @click="viewTlmPhoto(item)">
                                                        {{ tlmPhotoLoadingId === item.id ? 'Loading photo…' : 'View photo' }}
                                                    </button>
                                                    <button v-if="selectedSession.status === 'IN_PROGRESS' && canUpdateSessionTlm" type="button"
                                                        class="secondary-button" :disabled="editingTlmSaving"
                                                        @click="editSessionTlm(item)">Edit</button>
                                                    <button v-if="selectedSession.status === 'IN_PROGRESS' && canDeleteSessionTlm" type="button"
                                                        class="secondary-button" :disabled="deletingTlmId === item.id"
                                                        @click="removeSessionTlm(item)">
                                                        {{ deletingTlmId === item.id ? 'Deleting…' : 'Delete' }}
                                                    </button>
                                                </td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                                <p v-else class="message-panel">
                                    No TLM usage has been recorded for this session.
                                </p>

                                <div v-if="tlmPhotoUrl" class="session-evidence-preview">
                                    <img :src="tlmPhotoUrl" alt="TLM activity photograph"
                                        class="session-evidence-preview-image" />
                                    <button type="button" class="secondary-button" @click="clearTlmPhotoUrl">
                                        Close photo
                                    </button>
                                </div>

                                <form v-if="selectedSession.status === 'IN_PROGRESS' && editingTlmId" class="session-tlm-editor"
                                    @submit.prevent="saveSessionTlmEdit">
                                    <h5>Edit TLM usage</h5>
                                    <label for="edit-session-tlm">TLM</label>
                                    <select id="edit-session-tlm" v-model="editingTlmCatalogueId"
                                        :disabled="editingTlmSaving || !canViewTlmCatalogue">
                                        <option v-for="item in tlmCatalogue" :key="item.id" :value="item.id">
                                            {{ item.name }}
                                        </option>
                                    </select>
                                    <label for="edit-session-tlm-quantity">Quantity</label>
                                    <input id="edit-session-tlm-quantity" v-model.number="editingTlmQuantity"
                                        type="number" min="1" step="1" :disabled="editingTlmSaving" />
                                    <label for="edit-session-tlm-usage">Usage notes</label>
                                    <textarea id="edit-session-tlm-usage" v-model="editingTlmUsage" rows="2"
                                        :disabled="editingTlmSaving"></textarea>
                                    <label for="edit-session-tlm-photo">Replace photo</label>
                                    <input ref="editingTlmPhotoInput" id="edit-session-tlm-photo" type="file"
                                        accept="image/jpeg,.jpg,.jpeg" capture="environment"
                                        :disabled="editingTlmSaving" @change="handleEditingTlmPhotoSelected" />
                                    <p v-if="editingTlmPhotoFile" class="detail-hint">
                                        Selected: {{ editingTlmPhotoFile.name }}
                                    </p>
                                    <label v-if="sessionTlms.find(item => item.id === editingTlmId)?.photo_id"
                                        class="session-tlm-remove-photo">
                                        <input v-model="editingTlmRemovePhoto" type="checkbox"
                                            :disabled="editingTlmSaving || Boolean(editingTlmPhotoFile)" />
                                        Remove current photo
                                    </label>
                                    <div class="attendance-actions">
                                        <button type="button" class="secondary-button"
                                            :disabled="editingTlmSaving" @click="cancelEditSessionTlm">Cancel</button>
                                        <button type="submit" class="primary-button"
                                            :disabled="editingTlmSaving || !editingTlmCatalogueId
                                                || !Number.isInteger(editingTlmQuantity)
                                                || editingTlmQuantity < 1">
                                            {{ editingTlmSaving ? 'Saving…' : 'Save changes' }}
                                        </button>
                                    </div>
                                </form>

                            </div>

                            <p v-if="!canViewSessionTlms" class="detail-hint">
                                You do not have permission to view TLM usage records.
                            </p>

                            <!-- Add TLM usage -->
                            <template v-if="selectedSession.status === 'IN_PROGRESS' && canViewTlmCatalogue && canCreateSessionTlm">
                                <div class="filter-field">
                                    <label for="session-tlm">TLM</label>
                                    <select id="session-tlm" v-model="selectedTlmId"
                                        :disabled="tlmSaving || tlmCatalogueLoading">
                                        <option value="">Select TLM</option>
                                        <option v-for="item in tlmCatalogue" :key="item.id" :value="item.id">
                                            {{ item.name }}
                                        </option>
                                    </select>
                                </div>

                                <div class="filter-field">
                                    <label for="session-tlm-quantity">Quantity</label>
                                    <input id="session-tlm-quantity" v-model.number="tlmQuantity" type="number" min="1"
                                        step="1" :disabled="tlmSaving">
                                </div>

                                <div class="filter-field">
                                    <label for="session-tlm-usage">
                                        Usage notes (optional)
                                    </label>
                                    <textarea id="session-tlm-usage" v-model="tlmUsage" rows="2"
                                        :disabled="tlmSaving"></textarea>
                                </div>
                                <div class="filter-field">
                                    <label for="session-tlm-photo">Activity photo (optional)</label>
                                    <input ref="tlmPhotoInput" id="session-tlm-photo" type="file"
                                        accept="image/jpeg,.jpg,.jpeg" capture="environment"
                                        :disabled="tlmSaving" @change="handleTlmPhotoSelected" />
                                </div>
                                <p v-if="tlmPhotoFile" class="detail-hint">
                                    Selected: {{ tlmPhotoFile.name }} · Location is required when saving a photo.
                                </p>
                                <p v-if="tlmSaveError" class="error-panel">
                                    {{ tlmSaveError }}
                                </p>

                                <p v-if="tlmMessage" class="success-message">
                                    {{ tlmMessage }}
                                </p>

                                <div class="attendance-actions">
                                    <p v-if="tlmCatalogue.length === 0 && !tlmCatalogueLoading" class="detail-hint">
                                        No active production TLMs are currently available.
                                    </p>

                                    <button type="button" class="primary-button" :disabled="!selectedTlmId
                                        || !Number.isInteger(tlmQuantity)
                                        || tlmQuantity < 1
                                        || tlmSaving
                                        || tlmCatalogueLoading
                                        " @click="addSessionTlm">
                                        {{ tlmSaving ? 'Saving…' : 'Add TLM' }}
                                    </button>
                                </div>
                            </template>

                            <p v-else-if="selectedSession.status === 'IN_PROGRESS' && !canCreateSessionTlm" class="detail-hint">
                                You do not have permission to record TLM usage.
                            </p>

                            <p v-else-if="selectedSession.status === 'IN_PROGRESS' && !canViewTlmCatalogue" class="detail-hint">
                                You do not have permission to view the TLM catalogue.
                            </p>
                        </div>

                        <!-- Session Evidence -->
                        <div v-if="selectedSession.status === 'IN_PROGRESS' || selectedSession.status === 'COMPLETED'" class="attendance-section">
                            <div class="attendance-header">
                                <h4>Session Evidence</h4>
                                <span v-if="evidenceRecord">Photo recorded</span>
                            </div>

                            <p v-if="evidenceLoading" class="message-panel">
                                Loading session evidence…
                            </p>

                            <p v-if="evidenceError" class="error-panel">
                                {{ evidenceError }}
                            </p>

                            <!-- Previously saved photograph -->
                            <div v-if="evidenceRecord && evidencePhotoUrl" class="session-evidence-preview">
                                <img :src="evidencePhotoUrl" alt="Session evidence photograph"
                                    class="session-evidence-preview-image" />
                            </div>
                            <p v-else-if="selectedSession.status === 'COMPLETED' && !evidenceLoading && !evidenceError"
                                class="message-panel">
                                No session evidence photo was recorded.
                            </p>

                            <!-- Upload or retake photograph -->
                            <template v-if="
                                selectedSession.status === 'IN_PROGRESS' && (
                                    (evidenceRecord && canUpdateSessionEvidence)
                                    || (!evidenceRecord && canCreateSessionEvidence)
                                )
                            ">
                                <div class="filter-field">
                                    <label for="session-evidence-photo">
                                        {{ evidenceRecord ? 'Retake photograph' : 'Select session photograph' }}
                                    </label>

                                    <input ref="evidencePhotoInput" id="session-evidence-photo" type="file"
                                        accept="image/jpeg,.jpg,.jpeg" capture="environment"
                                        :disabled="evidenceSaving || evidenceLoading"
                                        @change="handleEvidencePhotoSelected" />
                                </div>

                                <p v-if="evidencePhotoFile" class="detail-hint">
                                    Selected: {{ evidencePhotoFile.name }}
({{ (evidencePhotoFile.size / 1024).toFixed(0) }} KiB)
                                </p>

                                <p class="detail-hint">
                                    JPEG/JPG only. Photos are automatically compressed to a maximum of 1 MiB.
                                    Your location will be captured when you save.
                                </p>

                                <div class="attendance-actions">
                                    <button type="button" class="primary-button" :disabled="!evidencePhotoFile
                                        || evidenceSaving
                                        || evidenceLoading
                                        " @click="saveEvidence">
                                        {{ evidenceSaving
                                            ? 'Saving…'
                                            : evidenceRecord
                                                ? 'Save Retaken Photo'
                                                : 'Save Evidence'
                                        }}
                                    </button>
                                </div>
                            </template>

                            <p v-else-if="selectedSession.status === 'IN_PROGRESS' && !evidenceRecord && !canCreateSessionEvidence" class="detail-hint">
                                You do not have permission to record session evidence.
                            </p>

                            <!-- Delete existing evidence -->
                            <div v-if="selectedSession.status === 'IN_PROGRESS' && evidenceRecord && canDeleteSessionEvidence" class="attendance-actions">
                                <button type="button" class="secondary-button"
                                    :disabled="evidenceDeleting || evidenceSaving" @click="removeSessionEvidence">
                                    {{ evidenceDeleting ? 'Deleting…' : 'Delete Evidence' }}
                                </button>
                            </div>

                            <p v-if="evidenceMessage" class="success-message">
                                {{ evidenceMessage }}
                            </p>
                        </div>

                        <div class="detail-remarks">
                            <span class="detail-label">Session Feedback / Remarks</span>

                            <textarea v-if="selectedSession.status === 'IN_PROGRESS' && canUpdateSessions"
                                v-model="feedbackRemarks" rows="4" maxlength="2000"
                                placeholder="Enter session feedback or remarks..." :disabled="feedbackSaving" />

                            <p v-else>
                                {{ selectedSession.remarks || 'No remarks submitted.' }}
                            </p>

                            <div v-if="selectedSession.status === 'IN_PROGRESS' && canUpdateSessions"
                                class="attendance-actions">
                                <button type="button" class="primary-button" :disabled="feedbackSaving"
                                    @click="submitSessionFeedback">
                                    {{ feedbackSaving ? 'Submitting…' : 'Submit Feedback' }}
                                </button>
                            </div>

                            <p v-if="feedbackError" class="error-panel">
                                {{ feedbackError }}
                            </p>

                            <p v-if="feedbackMessage" class="success-message">
                                {{ feedbackMessage }}
                            </p>
                        </div>

                        <p v-if="actionError" class="error-panel">
                            {{ actionError }}
                        </p>

                        <div class="detail-actions">
                            <button v-if="selectedSession.status === 'PLANNED' && canUpdateSessions" type="button"
                                class="primary-button" :disabled="actionLoading" @click="startSelectedSession">
                                {{ actionLoading ? 'Starting…' : 'Start Session' }}
                            </button>

                            <template v-else-if="selectedSession.status === 'IN_PROGRESS'">
                                <span class="detail-hint">
                                    Session is in progress.
                                </span>

                                <button v-if="canUpdateSessions" type="button" class="primary-button"
                                    :disabled="completionLoading" @click="completeSelectedSession">
                                    {{ completionLoading ? 'Completing…' : 'Complete Session' }}
                                </button>
                            </template>

                            <span v-else-if="selectedSession.status === 'COMPLETED'" class="detail-hint">
                                This session has been completed.
                            </span>

                            <span v-else-if="selectedSession.status === 'CANCELLED'" class="detail-hint">
                                This session has been cancelled.
                            </span>
                        </div>

                        <p v-if="completionError" class="error-panel">
                            {{ completionError }}
                        </p>

                        <p v-if="completionMessage" class="success-message">
                            {{ completionMessage }}
                        </p>
                    </template>
                </section>
            </div>

            <div v-if="errorMessage" class="error-panel">
                {{ errorMessage }}
                <button type="button" @click="loadSessions">Try again</button>
            </div>

            <div v-else-if="loading" class="message-panel">
                Loading teaching sessions…
            </div>

            <div v-else-if="sessions.length === 0" class="message-panel">
                No teaching sessions found for the selected filters.
            </div>

            <div v-else class="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>Date</th>
                            <th>Class</th>
                            <th>Activity</th>
                            <th>Para-teacher</th>
                            <th>Planned time</th>
                            <th>Actual time</th>
                            <th>Duration</th>
                            <th>Status</th>
                            <th>Feedback</th>
                            <th>Action</th>
                        </tr>
                    </thead>

                    <tbody>
                        <tr v-for="session in sessions" :key="session.id">
                            <td>{{ formatDate(session.session_date) }}</td>
                            <td>
                                {{ canViewClasses
                                    ? classLabel(session.class_division_id)
                                    : '—' }}
                            </td>
                            <td>{{ activityTypeLabel(session.activity_type) }}</td>
                            <td>
                                {{ canViewTeachers
                                    ? teacherLabel(session.para_teacher_id)
                                    : '—' }}
                            </td>
                            <td>
                                {{ formatTime(session.planned_start_time) }}
                                <span v-if="session.planned_end_time">
                                    – {{ formatTime(session.planned_end_time) }}
                                </span>
                            </td>
                            <td>
                                {{ formatTime(session.actual_start_time) }}
                                <span v-if="session.actual_end_time">
                                    – {{ formatTime(session.actual_end_time) }}
                                </span>
                            </td>
                            <td>
                                {{ session.duration_minutes != null
                                    ? `${session.duration_minutes} min`
                                    : '—' }}
                            </td>
                            <td>
                                <span class="status-label" :class="`status-${session.status.toLowerCase()}`">
                                    {{ statusLabel(session.status) }}
                                </span>
                            </td>
                            <td>
                                {{ session.feedback_submitted ? 'Submitted' : 'Pending' }}
                            </td>
                            <td>
                                <button type="button" class="secondary-button" @click="openSessionDetails(session)">
                                    View
                                </button>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>

            <p v-if="!loading && sessions.length" class="result-count">
                {{ sessions.length }} session{{ sessions.length === 1 ? '' : 's' }}
            </p>
        </template>
    </section>
</template>

<style scoped>
.teaching-sessions {
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
    color: var(--ov-text-primary);
}

.page-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1rem;
}

.modal-backdrop {
    position: fixed;
    inset: 0;
    z-index: 1000;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
    background: rgba(20, 30, 25, 0.48);
    backdrop-filter: blur(2px);
}

.detail-modal {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    width: 100%;
    max-width: 760px;
    max-height: calc(100vh - 3rem);
    overflow-y: auto;
    padding: 1.5rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.75rem;
    background: var(--ov-bg-surface);
    color: var(--ov-text-primary);
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2);
}

.detail-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
}

.detail-header h3 {
    margin: 0;
    font-size: 1rem;
    font-weight: 650;
}

.detail-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 1rem;
}

.detail-grid>div {
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
}

.detail-label {
    color: var(--ov-text-muted);
    font-size: 0.78rem;
    font-weight: 600;
}

.detail-grid strong {
    font-size: 0.88rem;
    font-weight: 600;
}

.detail-remarks {
    padding-top: 0.85rem;
    border-top: 1px solid var(--ov-border);
}

.detail-remarks p {
    margin: 0.4rem 0 0;
    font-size: 0.88rem;
}

.detail-remarks textarea {
    display: block;
    width: 100%;
    min-height: 110px;
    margin-top: 0.65rem;
    padding: 0.8rem 0.9rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.6rem;
    background: var(--ov-bg-page);
    color: var(--ov-text-primary);
    font: inherit;
    font-size: 0.88rem;
    line-height: 1.5;
    resize: vertical;
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.detail-remarks textarea:focus {
    outline: none;
    border-color: var(--ov-brand);
    box-shadow: 0 0 0 3px rgba(23, 107, 77, 0.12);
}

.detail-remarks textarea:disabled {
    opacity: 0.65;
    cursor: not-allowed;
}

.detail-remarks textarea::placeholder {
    color: var(--ov-text-muted);
}

.detail-remarks .attendance-actions {
    margin-top: 0.75rem;
}

.success-message {
    margin: 0.5rem 0 0;
    padding: 0.75rem 1rem;
    border: 1px solid #8bc9a5;
    border-radius: 0.55rem;
    background: #edf8f1;
    color: #176b3b;
    font-size: 0.85rem;
    line-height: 1.5;
}

.detail-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.75rem;
    padding-top: 1rem;
    border-top: 1px solid var(--ov-border);
}

.detail-hint {
    color: var(--ov-text-muted);
    font-size: 0.85rem;
}

.session-evidence-preview {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    min-height: 180px;
    padding: 0.75rem;
    overflow: hidden;
    border: 1px solid var(--ov-border);
    border-radius: 0.75rem;
    background: var(--ov-bg-surface);
}

.session-evidence-preview-image {
    display: block;
    width: 100%;
    max-width: 100%;
    max-height: 400px;
    object-fit: contain;
    object-position: center;
    border-radius: 0.5rem;
}

.session-tlm-editor {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.75rem;
}

.session-tlm-editor label {
    font-weight: 600;
}

.session-tlm-editor select,
.session-tlm-editor input:not([type="checkbox"]),
.session-tlm-editor textarea {
    box-sizing: border-box;
    width: 100%;
    padding: 0.65rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.5rem;
    background: var(--ov-bg-surface);
    color: var(--ov-text-primary);
}

.session-tlm-remove-photo {
    display: flex;
    align-items: center;
    gap: 0.5rem;
}

.page-header h2 {
    margin: 0;
    font-size: 1.25rem;
    font-weight: 650;
}

.page-description {
    margin: 0.4rem 0 0;
    color: var(--ov-text-muted);
    font-size: 0.9rem;
}

.filters-panel {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: 1rem;
    padding: 1rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.75rem;
    background: var(--ov-bg-surface);
}

.filter-field {
    display: flex;
    flex: 1 1 160px;
    flex-direction: column;
    gap: 0.4rem;
}

.filter-field label {
    color: var(--ov-text-muted);
    font-size: 0.8rem;
    font-weight: 600;
}

.filter-field select,
.filter-field input {
    width: 100%;
    min-height: 2.5rem;
    padding: 0.5rem 0.65rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.45rem;
    background: var(--ov-bg-page);
    color: var(--ov-text-primary);
    font: inherit;
}

.filter-field input[type='file'] {
    padding: 0.35rem;
}

.filter-field input[type='file']::file-selector-button {
    margin-right: 0.65rem;
    padding: 0.45rem 0.75rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.4rem;
    background: var(--ov-bg-surface);
    color: var(--ov-text-primary);
    font: inherit;
    font-weight: 600;
    cursor: pointer;
    transition: background-color 0.18s ease, border-color 0.18s ease;
}

.filter-field input[type='file']::file-selector-button:hover {
    border-color: var(--ov-brand);
    background: var(--ov-bg-page);
}

.filter-actions {
    display: flex;
    gap: 0.5rem;
}

button {
    min-height: 2.4rem;
    padding: 0.45rem 0.85rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.45rem;
    cursor: pointer;
    font: inherit;
    font-size: 0.85rem;
    font-weight: 600;
}

button:disabled {
    cursor: not-allowed;
    opacity: 0.6;
}

.primary-button,
.refresh-button {
    border-color: var(--ov-brand);
    background: var(--ov-brand);
    color: white;
}

.secondary-button {
    background: var(--ov-bg-surface);
    color: var(--ov-text-primary);
}

.message-panel,
.error-panel {
    padding: 1.25rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.65rem;
    background: var(--ov-bg-surface);
    color: var(--ov-text-muted);
    text-align: center;
}

.error-panel {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    border-color: #dc7777;
    color: #b42318;
}

.lookup-message {
    margin: 0;
    color: var(--ov-text-muted);
    font-size: 0.82rem;
}

.table-container {
    overflow-x: auto;
    border: 1px solid var(--ov-border);
    border-radius: 0.7rem;
    background: var(--ov-bg-surface);
}

table {
    width: 100%;
    border-collapse: collapse;
    white-space: nowrap;
    font-size: 0.85rem;
}

th,
td {
    padding: 0.85rem 0.9rem;
    border-bottom: 1px solid var(--ov-border);
    text-align: left;
}

th {
    background: var(--ov-bg-page);
    color: var(--ov-text-muted);
    font-size: 0.75rem;
    font-weight: 650;
}

/* Attendance status dropdown */
.attendance-table select {
    min-width: 130px;
    padding: 0.55rem 2rem 0.55rem 0.75rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.5rem;
    background-color: var(--ov-bg-surface);
    color: var(--ov-text-primary);
    font-size: 0.875rem;
    font-weight: 500;
    cursor: pointer;
    transition:
        border-color 0.2s ease,
        box-shadow 0.2s ease,
        background-color 0.2s ease;
}

.attendance-table select:hover:not(:disabled) {
    border-color: var(--ov-primary, #176b4d);
}

.attendance-table select:focus {
    outline: none;
    border-color: var(--ov-primary, #176b4d);
    box-shadow: 0 0 0 3px rgba(23, 107, 77, 0.14);
}

.attendance-table select:disabled {
    opacity: 0.6;
    cursor: not-allowed;
}

.attendance-table select option {
    padding: 0.5rem;
    background-color: var(--ov-bg-surface);
    color: var(--ov-text-primary);
}

tbody tr:last-child td {
    border-bottom: 0;
}

.status-label {
    display: inline-block;
    padding: 0.25rem 0.55rem;
    border-radius: 999px;
    background: var(--ov-bg-page);
    font-size: 0.75rem;
    font-weight: 650;
    text-transform: capitalize;
}

.status-planned {
    color: var(--ov-text-muted);
}

.status-in_progress {
    color: #9a6700;
}

.status-completed {
    color: #16804a;
}

.status-cancelled {
    color: #b42318;
}

.result-count {
    margin: 0;
    color: var(--ov-text-muted);
    font-size: 0.8rem;
}


/* =========================================================
   Session detail sections
   ========================================================= */

.attendance-section {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding: 1rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.85rem;
    background: var(--ov-bg-surface);
    box-shadow: 0 2px 8px rgba(20, 40, 30, 0.035);
}

.attendance-section > .filter-field {
    flex: 0 1 auto;
}

.attendance-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.65rem;
    padding-bottom: 0.8rem;
    border-bottom: 1px solid var(--ov-border);
}

.attendance-header h4 {
    margin: 0;
    color: var(--ov-text-primary);
    font-size: 0.98rem;
    font-weight: 700;
}

.attendance-header > span {
    display: inline-flex;
    align-items: center;
    padding: 0.3rem 0.65rem;
    border-radius: 999px;
    background: var(--ov-bg-page);
    color: var(--ov-text-muted);
    font-size: 0.75rem;
    font-weight: 650;
}

/* Attendance summary indicators */

.attendance-summary {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.7rem;
}

.attendance-summary span {
    display: flex;
    flex-direction: column;
    justify-content: center;
    min-height: 65px;
    padding: 0.8rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.7rem;
    background: var(--ov-bg-page);
    color: var(--ov-text-primary);
    font-size: 0.82rem;
    font-weight: 650;
    text-align: center;
}

/* Attendance and TLM tables */

.attendance-table-wrapper {
    width: 100%;
    overflow-x: auto;
    border: 1px solid var(--ov-border);
    border-radius: 0.7rem;
}

.attendance-table {
    width: 100%;
    min-width: 420px;
    border-collapse: collapse;
    background: var(--ov-bg-surface);
    white-space: normal;
}

.attendance-table th {
    padding: 0.8rem 0.9rem;
    background: var(--ov-bg-page);
    color: var(--ov-text-muted);
    font-size: 0.73rem;
    font-weight: 700;
    letter-spacing: 0.025em;
    text-transform: uppercase;
}

.attendance-table td {
    padding: 0.8rem 0.9rem;
    color: var(--ov-text-primary);
    font-size: 0.84rem;
    vertical-align: middle;
}

.attendance-table tbody tr {
    transition: background-color 0.15s ease;
}

.attendance-table tbody tr:hover {
    background: var(--ov-bg-page);
}

/* Form fields inside the session sections */

.filter-field textarea,
.filter-field select,
.filter-field input {
    transition:
        border-color 0.2s ease,
        box-shadow 0.2s ease,
        background-color 0.2s ease;
}

.filter-field textarea {
    width: 100%;
    min-height: 75px;
    padding: 0.7rem 0.8rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.55rem;
    background: var(--ov-bg-page);
    color: var(--ov-text-primary);
    font: inherit;
    font-size: 0.86rem;
    line-height: 1.5;
    resize: vertical;
}

.filter-field textarea:focus,
.filter-field select:focus,
.filter-field input:focus {
    outline: none;
    border-color: var(--ov-brand);
    box-shadow: 0 0 0 3px rgba(23, 107, 77, 0.12);
}

.filter-field textarea:disabled,
.filter-field select:disabled,
.filter-field input:disabled {
    opacity: 0.65;
    cursor: not-allowed;
}

/* Section action rows */

.attendance-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.75rem;
    padding-top: 0.25rem;
}

.attendance-actions .detail-hint {
    flex: 1 1 220px;
    margin: 0;
}

/* Buttons and interaction states */

button {
    transition:
        background-color 0.18s ease,
        border-color 0.18s ease,
        box-shadow 0.18s ease,
        transform 0.18s ease;
}

button:not(:disabled):hover {
    transform: translateY(-1px);
}

.primary-button:not(:disabled):hover,
.refresh-button:not(:disabled):hover {
    filter: brightness(0.94);
    box-shadow: 0 3px 9px rgba(23, 107, 77, 0.16);
}

.secondary-button:not(:disabled):hover {
    border-color: var(--ov-brand);
    background: var(--ov-bg-page);
}

button:focus-visible {
    outline: 3px solid rgba(23, 107, 77, 0.2);
    outline-offset: 2px;
}

/* Evidence photograph */

.session-evidence-preview {
    min-height: 200px;
    padding: 1rem;
    border-style: dashed;
    background: var(--ov-bg-page);
}

.session-evidence-preview-image {
    max-height: 360px;
    object-fit: contain;
}

/* Feedback area */

.detail-remarks {
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
    padding: 1.15rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.85rem;
    background: var(--ov-bg-surface);
}

.detail-remarks textarea {
    margin-top: 0;
    min-height: 120px;
}

/* Consistent feedback messages */

.success-message {
    display: flex;
    align-items: flex-start;
    gap: 0.5rem;
    border-color: #a8d8b9;
    background: #edf8f1;
    color: #176b3b;
    text-align: left;
}

.error-panel {
    text-align: left;
}

/* Session detail information cards */

.detail-grid > div {
    min-height: 70px;
    padding: 0.8rem;
    border: 1px solid var(--ov-border);
    border-radius: 0.65rem;
    background: var(--ov-bg-page);
}

.detail-grid strong {
    overflow-wrap: anywhere;
}

/* Main session list */

.table-container {
    box-shadow: 0 2px 10px rgba(20, 40, 30, 0.035);
}

.table-container table {
    min-width: 900px;
}

.table-container tbody tr {
    transition: background-color 0.15s ease;
}

.table-container tbody tr:hover {
    background: var(--ov-bg-page);
}

.status-label {
    padding: 0.32rem 0.65rem;
    border: 1px solid transparent;
}

.status-planned {
    border-color: var(--ov-border);
    background: var(--ov-bg-page);
}

.status-in_progress {
    border-color: #e8cf8b;
    background: #fff7df;
    color: #8a5b00;
}

.status-completed {
    border-color: #a8d8b9;
    background: #edf8f1;
    color: #176b3b;
}

.status-cancelled {
    border-color: #efb5b5;
    background: #fff0f0;
    color: #b42318;
}

.result-count {
    text-align: right;
}

@media (max-width: 600px) {
    .modal-backdrop {
        padding: 0.75rem;
    }

    .detail-modal {
        max-height: calc(100vh - 1.5rem);
        padding: 1rem;
    }

    .detail-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

        .attendance-section {
        padding: 0.85rem;
        gap: 0.85rem;
    }

    .attendance-summary {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .attendance-summary span {
        min-height: 58px;
        padding: 0.65rem;
        font-size: 0.78rem;
    }

    .attendance-header {
        align-items: flex-start;
    }

    .attendance-actions {
        align-items: stretch;
        flex-direction: column;
    }

    .attendance-actions button {
        width: 100%;
    }

    .detail-remarks {
        padding: 0.9rem;
    }

    .detail-actions {
        align-items: stretch;
        flex-direction: column;
    }

    .detail-actions button {
        width: 100%;
    }

    .detail-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.65rem;
    }

    .detail-grid > div {
        min-width: 0;
        padding: 0.65rem;
    }

    .page-header {
        align-items: center;
    }

    .filters-panel {
        align-items: stretch;
        flex-direction: column;
    }

    .filters-panel > .filter-field {
        flex: 0 1 auto;
    }

    .filter-actions {
        width: 100%;
    }

    .filter-actions button {
        flex: 1;
    }

    .error-panel {
        align-items: flex-start;
        flex-direction: column;
    }
}
</style>
