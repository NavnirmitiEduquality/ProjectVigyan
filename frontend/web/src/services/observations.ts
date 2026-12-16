import { getSessionToken } from './auth'

const apiBaseUrl = (
  import.meta.env.VITE_API_BASE_URL || '/api/v1'
).replace(/\/+$/, '')

export interface ObservationRecord {
  id: string
  school_id: string
  class_division_id: string | null
  topic: string | null
  observed_at: string | null
  session_plan_item_id: string | null
  report_status: string
}

export interface InspectionRecord {
  id: string
  school_id: string
  class_division_id: string | null
  topic: string | null
  inspected_at: string | null
  report_status: string
}

export interface ObservationTarget {
  teacher_type: 'PARA_TEACHER' | 'SCHOOL_TEACHER'
  id: string
  full_name: string
  school_id: string
  school_name: string
  subjects: string[]
}

export interface InspectionParaTeacher {
  id: string
  full_name: string
  school_id: string
  school_name: string
}

export interface PhotoEvidenceInput {
  photo: File
  captured_at: string
  latitude: number
  longitude: number
}

export interface ReportSubmission {
  status: string
  mode: 'UPLOAD' | 'LINK'
  externally_hosted: boolean
  external_url: string | null
}

export interface ReportLinkInput {
  external_url: string
  sharing_confirmed: boolean
}

export interface PendingReportNotification {
  id: string
  message: string
  observation_id: string | null
  inspection_id: string | null
  is_read: boolean
}

export class ObservationServiceError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ObservationServiceError'
    this.status = status
  }
}

async function send(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const token = getSessionToken()

  if (!token) {
    throw new ObservationServiceError(
      'Your session is missing. Please sign in again.',
    )
  }

  const headers = new Headers(init.headers)
  headers.set('Authorization', `Bearer ${token}`)
  headers.set('Accept', 'application/json')

  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let response: Response

  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers,
    })
  } catch {
    throw new ObservationServiceError(
      'Unable to reach the observations service.',
    )
  }

  if (response.status === 401) {
    throw new ObservationServiceError(
      'Your session has expired. Please sign in again.',
      401,
    )
  }

  if (response.status === 403) {
    throw new ObservationServiceError(
      'You do not have permission to perform this action.',
      403,
    )
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null) as
      { detail?: string | { message?: string } } | null
    const detail = typeof body?.detail === 'string'
      ? body.detail
      : body?.detail?.message

    throw new ObservationServiceError(
      detail || `Unable to complete the request (HTTP ${response.status}).`,
      response.status,
    )
  }

  return response
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await send(path, init)

  try {
    return await response.json() as T
  } catch {
    throw new ObservationServiceError(
      'The observations service returned an invalid response.',
    )
  }
}

function photoEvidenceForm(
  fields: Record<string, string>,
  evidence: PhotoEvidenceInput,
): FormData {
  const form = new FormData()

  for (const [name, value] of Object.entries(fields)) {
    form.append(name, value)
  }

  form.append('photo', evidence.photo)
  form.append('captured_at', evidence.captured_at)
  form.append('latitude', String(evidence.latitude))
  form.append('longitude', String(evidence.longitude))

  return form
}

function reportFileForm(file: File, reason?: string): FormData {
  const form = new FormData()
  form.append('report_file', file)

  if (reason !== undefined) {
    form.append('reason', reason)
  }

  return form
}

export const listObservations = () =>
  request<ObservationRecord[]>('/observations')

export const getObservation = (recordId: string) =>
  request<ObservationRecord>(`/observations/${recordId}`)

export const listInspections = () =>
  request<InspectionRecord[]>('/inspections')

export const getInspection = (recordId: string) =>
  request<InspectionRecord>(`/inspections/${recordId}`)

export const listObservationTargets = () =>
  request<ObservationTarget[]>('/observations/eligible-targets')

export const listInspectionParaTeachers = () =>
  request<InspectionParaTeacher[]>('/inspections/eligible-para-teachers')

export const createParaTeacherObservation = (
  targetTeacherId: string,
  classLevel: number,
  classDivisionId: string,
  topic: string,
  evidence: PhotoEvidenceInput,
) =>
  request<ObservationRecord>('/observations/para-teacher', {
    method: 'POST',
    body: photoEvidenceForm({
      target_teacher_id: targetTeacherId,
      class_level: String(classLevel),
      class_division_id: classDivisionId,
      topic,
    }, evidence),
  })

export const createSchoolTeacherObservation = (
  schoolTeacherId: string,
  classLevel: number,
  classDivisionId: string,
  subject: string,
  topic: string,
  evidence: PhotoEvidenceInput,
  sessionPlanItemId?: string,
) =>
  request<ObservationRecord>('/observations/school-teacher', {
    method: 'POST',
    body: photoEvidenceForm({
      school_teacher_id: schoolTeacherId,
      ...(sessionPlanItemId
        ? { session_plan_item_id: sessionPlanItemId }
        : {}),
      class_level: String(classLevel),
      class_division_id: classDivisionId,
      subject,
      topic,
    }, evidence),
  })

export const createInspection = (
  paraTeacherId: string,
  classDivisionId: string,
  topic: string,
  evidence: PhotoEvidenceInput,
) => {
  const fields: Record<string, string> = {
    para_teacher_id: paraTeacherId,
  }

  if (classDivisionId) {
    fields.class_division_id = classDivisionId
  }
  if (topic) {
    fields.topic = topic
  }

  return request<InspectionRecord>(
    '/inspections',
    {
      method: 'POST',
      body: photoEvidenceForm(fields, evidence),
    },
  )
}

export const uploadObservationReport = (recordId: string, file: File) =>
  request<ReportSubmission>(
    `/observations/${recordId}/report/upload`,
    { method: 'POST', body: reportFileForm(file) },
  )

export const submitObservationReportLink = (
  recordId: string,
  input: ReportLinkInput,
) =>
  request<ReportSubmission>(
    `/observations/${recordId}/report/link`,
    { method: 'POST', body: JSON.stringify(input) },
  )

export const uploadInspectionReport = (recordId: string, file: File) =>
  request<ReportSubmission>(
    `/inspections/${recordId}/report/upload`,
    { method: 'POST', body: reportFileForm(file) },
  )

export const submitInspectionReportLink = (
  recordId: string,
  input: ReportLinkInput,
) =>
  request<ReportSubmission>(
    `/inspections/${recordId}/report/link`,
    { method: 'POST', body: JSON.stringify(input) },
  )

export const correctObservationReport = (
  recordId: string,
  file: File,
  reason: string,
) =>
  request<ReportSubmission>(
    `/observations/${recordId}/report/admin`,
    { method: 'POST', body: reportFileForm(file, reason) },
  )

export const correctInspectionReport = (
  recordId: string,
  file: File,
  reason: string,
) =>
  request<ReportSubmission>(
    `/inspections/${recordId}/report/admin`,
    { method: 'POST', body: reportFileForm(file, reason) },
  )

async function getReport(
  path: string,
): Promise<Blob | ReportSubmission | null> {
  const response = await send(path)

  if (response.headers.get('content-type')?.includes('application/json')) {
    try {
      return await response.json() as ReportSubmission | null
    } catch {
      throw new ObservationServiceError(
        'The observations service returned an invalid report response.',
      )
    }
  }

  return response.blob()
}

export const getObservationReport = (recordId: string) =>
  getReport(`/observations/${recordId}/report`)

export const getInspectionReport = (recordId: string) =>
  getReport(`/inspections/${recordId}/report`)

async function getPhotoBlob(path: string): Promise<Blob> {
  const response = await send(path, {
    headers: { Accept: 'image/jpeg' },
  })
  return response.blob()
}

export const downloadObservationPhoto = (recordId: string) =>
  getPhotoBlob(`/observations/${recordId}/photo`)

export const downloadInspectionPhoto = (recordId: string) =>
  getPhotoBlob(`/inspections/${recordId}/photo`)

export const listPendingReportNotifications = () =>
  request<PendingReportNotification[]>('/notifications/pending')
