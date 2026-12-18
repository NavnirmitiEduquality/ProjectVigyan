import { getSessionToken } from './auth'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '')

export type SessionPlanActivityType = 'CLASSROOM' | 'STEM_LAB' | 'OBSERVATION'

export interface SessionPlanWeek {
  id: string
  para_teacher_id: string
  week_start_date: string
  week_end_date: string
  data_origin: string
  created_at: string
  updated_at: string
}

export interface SessionPlanItem {
  id: string
  session_plan_week_id: string
  class_division_id: string
  activity_type: SessionPlanActivityType | null
  school_teacher_id: string | null
  school_teacher_name?: string | null
  para_teacher_id?: string
  para_teacher_name?: string
  observation_id: string | null
  topic_id: string | null
  planned_date: string
  planned_start_time: string | null
  planned_end_time: string | null
  sequence_no: number
  data_origin: string
  created_at: string
  updated_at: string
}

export interface Topic {
  id: string
  class_division_id: string
  name: string
  description: string | null
  is_active: boolean
}

export interface SessionTopicProgress {
  topic_id: string | null
  topic_name: string | null
  progress_status: 'IN_PROGRESS' | 'COMPLETED' | null
  progress_notes: string | null
}

export interface SessionTopicProgressRecord {
  id: string
  teaching_session_id: string
  topic_id: string
  para_teacher_id: string
  progress_status: 'IN_PROGRESS' | 'COMPLETED'
  progress_notes: string | null
  recorded_at: string
  data_origin: string
  created_at: string
  updated_at: string
}

export interface SessionPlanContent {
  id: string
  session_plan_item_id: string
  content: string
  data_origin: string
  created_at: string
  updated_at: string
}

export interface SessionPlanWeekDetail {
  week: SessionPlanWeek
  items: SessionPlanItem[]
}

export interface SessionPlanAllWeeksDetail {
  week_start_date: string
  week_end_date: string
  weeks: SessionPlanWeek[]
  items: SessionPlanItem[]
}

export interface SessionPlanTeachingSession {
  id: string
  session_plan_item_id: string | null
  activity_type: SessionPlanActivityType | null
  class_division_id: string
  para_teacher_id: string
  session_date: string
  planned_start_time: string | null
  planned_end_time: string | null
  actual_start_time: string | null
  actual_end_time: string | null
  duration_minutes: number | null
  status: string
  remarks: string | null
  feedback_submitted: boolean
  submitted_at: string | null
  data_origin: string
}

export type AttendanceStatus = 'PRESENT' | 'ABSENT'

export interface SessionAttendanceRecord {
  student_id: string
  status: AttendanceStatus
}

export interface SessionAttendanceResponse {
  session_id: string
  records: SessionAttendanceRecord[]
  summary: {
    total_students: number
    present: number
    absent: number
    attendance_percentage: number
  }
}

export interface SessionEngagement {
  id: string
  teaching_session_id: string
  score: number
  data_origin: 'PRODUCTION' | 'DEMO' | 'TEST'
}

export type SessionEngagementInput = {
  score: number
}

export interface TLMCatalogueItem {
  id: string
  name: string
  description: string | null
}

export interface SessionTLM {
  id: string
  teaching_session_id: string
  tlm_id: string
  tlm_name: string
  quantity: number
  usage: string | null
  photo_id: string | null
  data_origin: 'PRODUCTION' | 'DEMO' | 'TEST'
  created_at: string
  updated_at: string
}

export interface SessionTLMListResponse {
  items: SessionTLM[]
  total: number
}

export interface SessionEvidence {
  id: string
  teaching_session_id: string
  photo_id: string
  data_origin: 'PRODUCTION' | 'DEMO' | 'TEST'
  created_at: string
  updated_at: string
}

export interface SessionEvidenceInput {
  photo: File
  captured_at: string
  latitude: number
  longitude: number
}

export interface SessionPlanCreateWeekInput {
  week_start_date: string
}

export interface SessionPlanCreateItemInput {
  session_plan_week_id: string
  class_division_id: string
  activity_type: SessionPlanActivityType
  school_teacher_id?: string | null
  topic_id?: string | null
  planned_date: string
  sequence_no: number
  planned_start_time?: string
  planned_end_time?: string
}

export interface SessionPlanUpdateItemInput {
  class_division_id?: string
  activity_type?: SessionPlanActivityType | null
  school_teacher_id?: string | null
  topic_id?: string | null
  planned_date?: string
  sequence_no?: number
  planned_start_time?: string
  planned_end_time?: string
}

export interface SessionPlanContentInput {
  content: string
}

export interface SessionPlanAttachment {
  id: string
  session_plan_content_id: string
  original_filename: string
  content_type: string
  file_size_bytes: number
  data_origin: string
  created_at: string
  updated_at: string
}

export class SessionPlanServiceError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'SessionPlanServiceError'
    this.status = status
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = getSessionToken()
  if (!token) {
    throw new SessionPlanServiceError('Your session is missing. Please sign in again.')
  }

  let response: Response
  try {
    const headers = new Headers(init.headers)

    headers.set('Authorization', `Bearer ${token}`)
    headers.set('Accept', 'application/json')

    if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }

    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers,
    })
  } catch {
    throw new SessionPlanServiceError('Unable to reach the session-planning service.')
  }

  if (response.status === 401) {
    throw new SessionPlanServiceError('Your session has expired. Please sign in again.', 401)
  }
  if (response.status === 403) {
    throw new SessionPlanServiceError('You do not have permission to access session planning.', 403)
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as
      { detail?: string | { message?: string } } | null
    const detail = typeof body?.detail === 'string'
      ? body.detail
      : body?.detail?.message
    throw new SessionPlanServiceError(
      detail || `Unable to complete the request (HTTP ${response.status}).`,
      response.status,
    )
  }

  if (response.status === 204) return undefined as T
  try {
    return await response.json() as T
  } catch {
    throw new SessionPlanServiceError('The session-planning service returned an invalid response.')
  }
}

export const getWeek = (weekStartDate: string, paraTeacherId?: string) => {
  const query = paraTeacherId
    ? `?${new URLSearchParams({ para_teacher_id: paraTeacherId }).toString()}`
    : ''

  return request<SessionPlanWeekDetail>(
    `/session-plans/weeks/${weekStartDate}${query}`,
  )
}

export const getAllWeeks = (weekStartDate: string) =>
  request<SessionPlanAllWeeksDetail>(
    `/session-plans/weeks/${weekStartDate}/all`,
  )

export const createWeek = (input: SessionPlanCreateWeekInput) =>
  request<SessionPlanWeek>('/session-plans/weeks', {
    method: 'POST',
    body: JSON.stringify(input),
  })

export const listTopics = (classDivisionId: string) =>
  request<Topic[]>(
    `/session-plans/topics?${new URLSearchParams({ class_division_id: classDivisionId }).toString()}`,
  )

export const createTopic = (input: {
  class_division_id: string
  name: string
  description?: string
}) =>
  request<Topic>('/session-plans/topics', {
    method: 'POST',
    body: JSON.stringify(input),
  })

export const createItem = (input: SessionPlanCreateItemInput) =>
  request<SessionPlanItem>('/session-plans/items', {
    method: 'POST',
    body: JSON.stringify(input),
  })

export const updateItem = (id: string, input: SessionPlanUpdateItemInput) =>
  request<SessionPlanItem>(`/session-plans/items/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })

export const deleteItem = (id: string) =>
  request<void>(`/session-plans/items/${id}`, { method: 'DELETE' })

export async function getContent(id: string): Promise<SessionPlanContent | null> {
  try {
    return await request<SessionPlanContent>(`/session-plans/items/${id}/content`)
  } catch (error) {
    if (error instanceof SessionPlanServiceError && error.status === 404) return null
    throw error
  }
}

export const saveContent = (id: string, input: SessionPlanContentInput) =>
  request<SessionPlanContent>(`/session-plans/items/${id}/content`, {
    method: 'PUT',
    body: JSON.stringify(input),
  })

export const validateItem = (id: string) =>
  request<SessionPlanItem>(`/session-plans/items/${id}/validate`, { method: 'POST' })

export const createTeachingSession = (id: string) =>
  request<SessionPlanTeachingSession>(`/session-plans/items/${id}/teaching-session`, {
    method: 'POST',
  })

export const listAttachments = (itemId: string) =>
  request<SessionPlanAttachment[]>(
    `/session-plans/items/${itemId}/attachments`,
  )

export interface TeachingSessionListFilters {
  status_filter?: string
  session_date?: string
  class_division_id?: string
  activity_type_filter?: 'CLASSROOM' | 'STEM_LAB'
}

export const listTeachingSessions = (
  filters: TeachingSessionListFilters = {},
) => {
  const params = new URLSearchParams()

  if (filters.status_filter) {
    params.set('status_filter', filters.status_filter)
  }
  if (filters.session_date) {
    params.set('session_date', filters.session_date)
  }
  if (filters.class_division_id) {
    params.set('class_division_id', filters.class_division_id)
  }
  if (filters.activity_type_filter) {
    params.set('activity_type_filter', filters.activity_type_filter)
  }

  const query = params.toString()
  return request<SessionPlanTeachingSession[]>(
    `/sessions${query ? `?${query}` : ''}`,
  )
}

export const getTeachingSession = (id: string) =>
  request<SessionPlanTeachingSession>(`/sessions/${id}`)

export const getSessionAttendance = (sessionId: string) =>
  request<SessionAttendanceResponse>(
    `/sessions/${sessionId}/attendance`,
  )

export const saveSessionAttendance = (
  sessionId: string,
  records: SessionAttendanceRecord[],
) =>
  request<SessionAttendanceResponse>(
    `/sessions/${sessionId}/attendance`,
    {
      method: 'POST',
      body: JSON.stringify({ records }),
    },
  )

export const startTeachingSession = (id: string) =>
  request<SessionPlanTeachingSession>(`/sessions/${id}/start`, {
    method: 'POST',
  })

export const submitTeachingSessionFeedback = (
  id: string,
  remarks: string | null,
) =>
  request<SessionPlanTeachingSession>(`/sessions/${id}/feedback`, {
    method: 'PATCH',
    body: JSON.stringify({ remarks }),
  })

export const getSessionTopicProgress = (id: string) =>
  request<SessionTopicProgress>(`/sessions/${id}/topic-progress`)

export const saveSessionTopicProgress = (
  id: string,
  progressStatus: 'IN_PROGRESS' | 'COMPLETED',
  progressNotes: string | null,
) =>
  request<SessionTopicProgressRecord>(`/sessions/${id}/topic-progress`, {
    method: 'PATCH',
    body: JSON.stringify({
      progress_status: progressStatus,
      progress_notes: progressNotes,
    }),
  })

export const completeTeachingSession = (id: string) =>
  request<SessionPlanTeachingSession>(`/sessions/${id}/complete`, {
    method: 'POST',
  })

export async function uploadAttachment(
  itemId: string,
  file: File,
): Promise<SessionPlanAttachment> {
  const token = getSessionToken()

  if (!token) {
    throw new SessionPlanServiceError(
      'Your session is missing. Please sign in again.',
    )
  }

  const formData = new FormData()
  formData.append('attachment', file)

  let response: Response

  try {
    response = await fetch(
      `${apiBaseUrl}/session-plans/items/${itemId}/attachments`,
      {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
        },
        body: formData,
      },
    )
  } catch {
    throw new SessionPlanServiceError(
      'Unable to reach the session-planning service.',
    )
  }

  if (response.status === 401) {
    throw new SessionPlanServiceError(
      'Your session has expired. Please sign in again.',
      401,
    )
  }

  if (response.status === 403) {
    throw new SessionPlanServiceError(
      'You do not have permission to upload attachments.',
      403,
    )
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null) as
      { detail?: string | { message?: string } } | null

    const detail = typeof body?.detail === 'string'
      ? body.detail
      : body?.detail?.message

    throw new SessionPlanServiceError(
      detail || `Unable to upload attachment (HTTP ${response.status}).`,
      response.status,
    )
  }

  try {
    return await response.json() as SessionPlanAttachment
  } catch {
    throw new SessionPlanServiceError(
      'The session-planning service returned an invalid attachment response.',
    )
  }
}

export async function downloadAttachment(
  itemId: string,
  attachmentId: string,
): Promise<Blob> {
  const token = getSessionToken()

  if (!token) {
    throw new SessionPlanServiceError(
      'Your session is missing. Please sign in again.',
    )
  }

  let response: Response

  try {
    response = await fetch(
      `${apiBaseUrl}/session-plans/items/${itemId}/attachments/${attachmentId}`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      },
    )
  } catch {
    throw new SessionPlanServiceError(
      'Unable to reach the session-planning service.',
    )
  }

  if (response.status === 401) {
    throw new SessionPlanServiceError(
      'Your session has expired. Please sign in again.',
      401,
    )
  }

  if (response.status === 403) {
    throw new SessionPlanServiceError(
      'You do not have permission to download this attachment.',
      403,
    )
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null) as
      { detail?: string | { message?: string } } | null

    const detail = typeof body?.detail === 'string'
      ? body.detail
      : body?.detail?.message

    throw new SessionPlanServiceError(
      detail || `Unable to download attachment (HTTP ${response.status}).`,
      response.status,
    )
  }

  return response.blob()
}

export const deleteAttachment = (
  itemId: string,
  attachmentId: string,
) =>
  request<void>(
    `/session-plans/items/${itemId}/attachments/${attachmentId}`,
    { method: 'DELETE' },
  )

  export const getSessionEngagement = (sessionId: string) =>
  request<SessionEngagement | null>(
    `/sessions/${sessionId}/engagement`,
  )

export const saveSessionEngagement = (
  sessionId: string,
  score: number,
) =>
  request<SessionEngagement>(
    `/sessions/${sessionId}/engagement`,
    {
      method: 'POST',
      body: JSON.stringify({ score }),
    },
  )

export const listTLMCatalogue = () =>
  request<TLMCatalogueItem[]>('/tlms')

export const getSessionTLMs = (sessionId: string) =>
  request<SessionTLMListResponse>(
    `/sessions/${sessionId}/tlms`,
  )

export const getSessionTLM = (sessionId: string, sessionTlmId: string) =>
  request<SessionTLM>(
    `/sessions/${sessionId}/tlms/${sessionTlmId}`,
  )

export const createSessionTLM = (
  sessionId: string,
  input: {
    tlm_id: string
    quantity: number
    usage?: string
    photo?: File
    captured_at?: string
    latitude?: number
    longitude?: number
  },
) => {
  const formData = new FormData()

  formData.append('tlm_id', input.tlm_id)
  formData.append('quantity', String(input.quantity))

  if (input.usage?.trim()) {
    formData.append('usage', input.usage.trim())
  }
  if (input.photo) {
    formData.append('photo', input.photo)
    if (input.captured_at) formData.append('captured_at', input.captured_at)
    if (input.latitude !== undefined) formData.append('latitude', String(input.latitude))
    if (input.longitude !== undefined) formData.append('longitude', String(input.longitude))
  }

  return request<SessionTLM>(
    `/sessions/${sessionId}/tlms`,
    {
      method: 'POST',
      body: formData,
    },
  )
}

export const updateSessionTLM = (
  sessionId: string,
  sessionTlmId: string,
  input: {
    tlm_id?: string
    quantity?: number
    usage?: string | null
    photo?: File
    remove_photo?: boolean
    captured_at?: string
    latitude?: number
    longitude?: number
  },
) => {
  const formData = new FormData()
  if (input.tlm_id) formData.append('tlm_id', input.tlm_id)
  if (input.quantity !== undefined) formData.append('quantity', String(input.quantity))
  if (input.usage !== undefined) formData.append('usage', input.usage?.trim() ?? '')
  if (input.remove_photo) formData.append('remove_photo', 'true')
  if (input.photo) {
    formData.append('photo', input.photo)
    if (input.captured_at) formData.append('captured_at', input.captured_at)
    if (input.latitude !== undefined) formData.append('latitude', String(input.latitude))
    if (input.longitude !== undefined) formData.append('longitude', String(input.longitude))
  }

  return request<SessionTLM>(
    `/sessions/${sessionId}/tlms/${sessionTlmId}`,
    { method: 'PATCH', body: formData },
  )
}

export const deleteSessionTLM = (sessionId: string, sessionTlmId: string) =>
  request<void>(
    `/sessions/${sessionId}/tlms/${sessionTlmId}`,
    { method: 'DELETE' },
  )

export async function downloadSessionTLMPhoto(
  sessionId: string,
  sessionTlmId: string,
): Promise<Blob> {
  const token = getSessionToken()
  if (!token) {
    throw new SessionPlanServiceError('Your session is missing. Please sign in again.')
  }

  let response: Response
  try {
    response = await fetch(
      `${apiBaseUrl}/sessions/${sessionId}/tlms/${sessionTlmId}/photo`,
      { headers: { Authorization: `Bearer ${token}`, Accept: 'image/jpeg' } },
    )
  } catch {
    throw new SessionPlanServiceError('Unable to reach the TLM service.')
  }

  if (response.status === 401) {
    throw new SessionPlanServiceError('Your session has expired. Please sign in again.', 401)
  }
  if (response.status === 403) {
    throw new SessionPlanServiceError('You do not have permission to view this TLM photo.', 403)
  }
  if (!response.ok) {
    throw new SessionPlanServiceError(
      `Unable to retrieve the TLM photo (HTTP ${response.status}).`,
      response.status,
    )
  }
  if (response.headers.get('Content-Type')?.split(';', 1)[0].trim() !== 'image/jpeg') {
    throw new SessionPlanServiceError('The TLM service returned an unexpected photo format.')
  }
  return response.blob()
}

export async function getSessionEvidence(
  sessionId: string,
): Promise<SessionEvidence | null> {
  try {
    return await request<SessionEvidence>(
      `/sessions/${sessionId}/evidence`,
    )
  } catch (error) {
    if (
      error instanceof SessionPlanServiceError
      && error.status === 404
    ) {
      return null
    }

    throw error
  }
}

export const saveSessionEvidence = (
  sessionId: string,
  input: SessionEvidenceInput,
) => {
  const formData = new FormData()

  formData.append('photo', input.photo)
  formData.append('captured_at', input.captured_at)
  formData.append('latitude', String(input.latitude))
  formData.append('longitude', String(input.longitude))

  return request<SessionEvidence>(
    `/sessions/${sessionId}/evidence`,
    {
      method: 'POST',
      body: formData,
    },
  )
}

export const updateSessionEvidence = (
  sessionId: string,
  input: SessionEvidenceInput,
) => {
  const formData = new FormData()

  formData.append('photo', input.photo)
  formData.append('captured_at', input.captured_at)
  formData.append('latitude', String(input.latitude))
  formData.append('longitude', String(input.longitude))

  return request<SessionEvidence>(
    `/sessions/${sessionId}/evidence`,
    {
      method: 'PATCH',
      body: formData,
    },
  )
}

export const deleteSessionEvidence = (sessionId: string) =>
  request<void>(
    `/sessions/${sessionId}/evidence`,
    { method: 'DELETE' },
  )

export async function downloadSessionEvidencePhoto(
  sessionId: string,
): Promise<Blob> {
  const token = getSessionToken()

  if (!token) {
    throw new SessionPlanServiceError(
      'Your session is missing. Please sign in again.',
    )
  }

  let response: Response

  try {
    response = await fetch(
      `${apiBaseUrl}/sessions/${sessionId}/evidence/photo`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      },
    )
  } catch {
    throw new SessionPlanServiceError(
      'Unable to reach the session-planning service.',
    )
  }

  if (response.status === 401) {
    throw new SessionPlanServiceError(
      'Your session has expired. Please sign in again.',
      401,
    )
  }

  if (response.status === 403) {
    throw new SessionPlanServiceError(
      'You do not have permission to view session evidence.',
      403,
    )
  }

  if (!response.ok) {
    throw new SessionPlanServiceError(
      `Unable to retrieve session evidence (HTTP ${response.status}).`,
      response.status,
    )
  }

  return response.blob()
}