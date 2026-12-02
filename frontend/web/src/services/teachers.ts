import { getSessionToken } from './auth'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '')

export interface ParaTeacherRole {
  id: string
  role_id: string
  is_active: boolean
  role: { id: string; name: string; code: string; description: string | null }
}

export interface ParaTeacher {
  id: string
  user_code: string
  account_category: string
  full_name: string
  status: 'ACTIVE' | 'DISABLED'
  data_origin: string
  user_roles: ParaTeacherRole[]
}

export interface UserPagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface ParaTeacherPage {
  data: ParaTeacher[]
  pagination: UserPagination
}

export interface SchoolTeacher {
  id: string
  full_name: string
  school_id: string
  status: 'ACTIVE' | 'INACTIVE'
  subjects: string[]
  subject_assignments: Array<{
    id: string
    subject: 'SCIENCE' | 'EVS'
    is_active: boolean
  }>
}

export interface School {
  id: string
  school_name: string
}

export interface ParaTeacherSchoolAssignment {
  teacher_id: string
  teacher_code: string
  teacher_name: string
  school_id: string
  school_name: string
}

export class TeacherServiceError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.status = status
    this.name = 'TeacherServiceError'
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getSessionToken()
  if (!token) throw new TeacherServiceError('Your session is missing. Please sign in again.')

  let response: Response
  try {
    const headers = new Headers(init.headers)
    headers.set('Authorization', `Bearer ${token}`)
    headers.set('Accept', 'application/json')
    if (init.body && !(init.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json')
    }

    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers,
    })
  } catch {
    throw new TeacherServiceError('Unable to reach the teachers service.')
  }

  if (response.status === 401) {
    throw new TeacherServiceError('Your session has expired. Please sign in again.', 401)
  }
  if (response.status === 403) {
    throw new TeacherServiceError('You do not have permission to access this teacher resource.', 403)
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string | { message?: string } } | null
    const detail = typeof body?.detail === 'string' ? body.detail : body?.detail?.message
    throw new TeacherServiceError(detail || `Unable to complete the request (HTTP ${response.status}).`, response.status)
  }

  if (response.status === 204) return undefined as T
  try {
    return await response.json() as T
  } catch {
    throw new TeacherServiceError('The teachers service returned an invalid response.')
  }
}

export async function listParaTeachers(): Promise<ParaTeacher[]> {
  const pageSize = 100
  const first = await request<ParaTeacherPage>(
    `/users?page=1&page_size=${pageSize}&role_code=PARA_TEACHER`,
  )
  const pages = [first.data]
  for (let page = 2; page <= first.pagination.total_pages; page += 1) {
    const result = await request<ParaTeacherPage>(
      `/users?page=${page}&page_size=${pageSize}&role_code=PARA_TEACHER`,
    )
    pages.push(result.data)
  }
  return pages.flat().filter(teacher =>
    teacher.account_category === 'PARA_TEACHER' &&
    teacher.user_roles.some(role => role.is_active && role.role.code === 'PARA_TEACHER'),
  )
}

export const listSchoolTeachers = () => request<SchoolTeacher[]>('/school-teachers')
export const listTeacherSchools = () => request<School[]>('/schools')

export const listParaTeacherSchoolAssignments = () =>
  request<ParaTeacherSchoolAssignment[]>('/users/para-teachers/school-assignments')

export const assignSchoolToParaTeacher = (teacherId: string, schoolId: string) =>
  request<ParaTeacherSchoolAssignment>(
    `/users/para-teachers/${encodeURIComponent(teacherId)}/school-assignments`,
    {
      method: 'POST',
      body: JSON.stringify({ school_id: schoolId }),
    },
  )

export const unassignSchoolFromParaTeacher = (teacherId: string, schoolId: string) =>
  request<void>(
    `/users/para-teachers/${encodeURIComponent(teacherId)}/school-assignments/${encodeURIComponent(schoolId)}`,
    { method: 'DELETE' },
  )

export const createSchoolTeacher = (input: { full_name: string; school_id: string }) =>
  request<SchoolTeacher>('/school-teachers', {
    method: 'POST',
    body: JSON.stringify(input),
  })

export const updateSchoolTeacherStatus = (teacherId: string, active: boolean) =>
  request<SchoolTeacher>(
    `/school-teachers/${encodeURIComponent(teacherId)}/status?active=${active}`,
    { method: 'PATCH' },
  )

export const addSchoolTeacherSubject = (
  teacherId: string,
  subject: 'SCIENCE' | 'EVS',
) =>
  request<{ id: string; subject: 'SCIENCE' | 'EVS'; is_active: boolean }>(
    `/school-teachers/${encodeURIComponent(teacherId)}/subjects`,
    {
      method: 'POST',
      body: JSON.stringify({ subject }),
    },
  )

export const updateSchoolTeacherSubject = (
  teacherId: string,
  subjectId: string,
  active: boolean,
) =>
  request<{ id: string; subject: 'SCIENCE' | 'EVS'; is_active: boolean }>(
    `/school-teachers/${encodeURIComponent(teacherId)}/subjects/${encodeURIComponent(subjectId)}?active=${active}`,
    { method: 'PATCH' },
  )
