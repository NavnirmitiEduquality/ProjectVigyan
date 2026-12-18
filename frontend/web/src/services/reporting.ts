import { getSessionToken } from './auth'

const apiBaseUrl = (
  import.meta.env.VITE_API_BASE_URL || '/api/v1'
).replace(/\/+$/, '')

function addSharedFilters(
  params: URLSearchParams,
  filters: ReportingFilters,
  options: {
    academicYear?: boolean
    dates?: boolean
    school?: boolean
    classDivision?: boolean
    paraTeacher?: boolean
  },
): void {
  if (options.academicYear && filters.academicYearId) {
    params.set('academic_year_id', filters.academicYearId)
  }
  if (options.dates && filters.startDate) {
    params.set('start_date', filters.startDate)
  }
  if (options.dates && filters.endDate) {
    params.set('end_date', filters.endDate)
  }
  if (options.school && filters.schoolId) {
    params.set('school_id', filters.schoolId)
  }
  if (options.classDivision && filters.classDivisionId) {
    params.set('class_division_id', filters.classDivisionId)
  }
  if (options.paraTeacher && filters.paraTeacherId) {
    params.set('para_teacher_id', filters.paraTeacherId)
  }
}

function buildReportExportParams(request: ReportExportRequest): URLSearchParams {
  const params = new URLSearchParams({ file_format: request.format })
  const { filters, reportType } = request

  if (reportType === 'assessment') {
    if (!request.assessmentId) {
      throw new Error('Select an assessment before exporting.')
    }
    params.set('assessment_id', request.assessmentId)
    return params
  }

  const filterOptions = {
    academicYear: true,
    dates: true,
    school: true,
    classDivision: false,
    paraTeacher: false,
  }

  if (
    reportType === 'sessions' ||
    reportType === 'delivery' ||
    reportType === 'engagement' ||
    reportType === 'tlm'
  ) {
    filterOptions.classDivision = true
    filterOptions.paraTeacher = true
  }

  if (
    reportType === 'attendance' ||
    reportType === 'evidence' ||
    reportType === 'classes' ||
    reportType === 'students'
  ) {
    filterOptions.classDivision = true
  }

  addSharedFilters(params, filters, filterOptions)

  if (
    (reportType === 'attendance' ||
      reportType === 'delivery' ||
      reportType === 'engagement' ||
      reportType === 'tlm') &&
    request.groupBy
  ) {
    params.set('group_by', request.groupBy)
  }

  return params
}

function responseFilename(contentDisposition: string | null): string | null {
  if (!contentDisposition) return null

  const extended = contentDisposition.match(
    /filename\*\s*=\s*UTF-8''([^;]+)/i,
  )
  const plain = contentDisposition.match(
    /filename\s*=\s*(?:"([^"]+)"|([^;]+))/i,
  )
  let filename = extended?.[1] ?? plain?.[1] ?? plain?.[2]
  if (!filename) return null

  try {
    filename = extended ? decodeURIComponent(filename) : filename.trim()
  } catch {
    return null
  }

  const basename = filename.split(/[\\/]/).pop()
  const safeFilename = basename
    ?.replace(/[<>:"|?*\u0000-\u001f\u007f]/g, '_')
    .trim()
  return safeFilename || null
}

async function exportErrorMessage(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json()
    if (
      typeof data === 'object' &&
      data !== null &&
      'detail' in data &&
      typeof data.detail === 'string'
    ) {
      return data.detail
    }
  } catch {
    // Keep the HTTP status as a useful fallback for non-JSON error responses.
  }
  return `Unable to export the report (HTTP ${response.status}).`
}

export async function exportReport(
  request: ReportExportRequest,
): Promise<ReportExportDownload> {
  const token = getSessionToken()
  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const params = buildReportExportParams(request)
  let response: Response
  try {
    response = await fetch(
      `${apiBaseUrl}/reporting/exports/${request.reportType}?${params.toString()}`,
      {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: '*/*',
        },
      },
    )
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to export reporting data.')
  }
  if (!response.ok) {
    throw new Error(await exportErrorMessage(response))
  }

  const contentType = response.headers.get('content-type') ?? ''
  const mediaType = contentType.split(';', 1)[0].trim().toLowerCase()
  const expectedMediaTypes: Record<ReportExportFormat, string> = {
    csv: 'text/csv',
    xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    pdf: 'application/pdf',
  }
  if (
    mediaType !== expectedMediaTypes[request.format] &&
    mediaType !== 'application/octet-stream'
  ) {
    throw new Error(
      'The reporting service returned an unexpected file type; the report was not downloaded.',
    )
  }

  let blob: Blob
  try {
    blob = await response.blob()
  } catch {
    throw new Error('Unable to read the exported report file.')
  }

  return {
    blob,
    filename: responseFilename(response.headers.get('content-disposition')),
    contentType: contentType || blob.type,
  }
}

export interface ReportingFilters {
  academicYearId: string
  startDate?: string
  endDate?: string
  schoolId?: string
  classDivisionId?: string
  paraTeacherId?: string
}

export type ReportExportType =
  | 'sessions'
  | 'attendance'
  | 'assessment'
  | 'tlm'
  | 'evidence'
  | 'schools'
  | 'classes'
  | 'students'
  | 'para_teachers'
  | 'delivery'
  | 'engagement'

export type ReportExportFormat = 'csv' | 'xlsx' | 'pdf'

export interface ReportExportRequest {
  reportType: ReportExportType
  format: ReportExportFormat
  filters: ReportingFilters
  groupBy?: ReportingGroup | AttendanceGroup
  assessmentId?: string
}

export interface ReportExportDownload {
  blob: Blob
  filename: string | null
  contentType: string
}

export type ReportingGroup =
  | 'project'
  | 'school'
  | 'class_division'
  | 'para_teacher'

export type AttendanceGroup =
  | 'project'
  | 'school'
  | 'class_division'
  | 'student'

export interface DeliveryReportItem {
  total_sessions: number
  planned_sessions: number
  upcoming_sessions: number
  in_progress_sessions: number
  completed_sessions: number
  cancelled_sessions: number
  completed_duration_minutes: number
  teaching_hours: number
  completed_sessions_with_duration: number
  average_completed_duration_minutes: number | null
  completion_percentage: number | null
  para_teacher_id?: string
  para_teacher_code?: string
  para_teacher_name?: string
  school_id?: string
  school_code?: string
  school_name?: string
  class_division_id?: string
  class_level?: number
  division?: string
}

export interface AttendanceReportItem {
  group_id?: string | null
  group_type?: string | null
  school_id?: string | null
  school_code?: string | null
  school_name?: string | null
  class_division_id?: string | null
  class_level?: number | null
  division?: string | null
  student_id?: string | null
  student_code?: string | null
  student_name?: string | null
  eligible_record_count: number
  present_record_count: number
  absent_record_count: number
  attendance_percentage: number
}

export interface AttendanceReportResponse {
  group_by: AttendanceGroup
  items: AttendanceReportItem[]
  total_groups: number
  offset: number
  limit: number
}

export interface StudentReportOption {
  student_id: string
  student_code: string
  student_name: string
}

export interface EngagementReportItem {
  session_count: number
  scored_session_count: number
  missing_engagement_count: number
  average_engagement: number | null
  distribution: Record<string, number>
  school_id?: string
  school_code?: string
  school_name?: string
  class_division_id?: string
  class_level?: number
  division?: string
  para_teacher_id?: string
  para_teacher_code?: string
  para_teacher_name?: string
}

export interface DeliveryTrendItem {
  month: string
  session_count: number
  completed_sessions: number
  completed_duration_minutes: number
}

export interface TlmReportItem {
  eligible_sessions: number
  sessions_with_tlm: number
  explicit_na_sessions: number
  missing_tlm_sessions: number
  distinct_tlms_used: number
  sessions_with_tlm_evidence: number
  usage_coverage_percentage: number
  recording_completeness_percentage: number
  school_id?: string
  school_code?: string
  school_name?: string
  class_division_id?: string
  class_level?: number
  division?: string
  para_teacher_id?: string
  para_teacher_code?: string
  para_teacher_name?: string
}

export interface AssessmentReportResult {
  student_id: string
  student_business_id: string
  aggregate_marks: number | null
  is_absent: boolean
  maximum_marks: number
  percentage: number | null
}

export interface AssessmentReport {
  assessment_id: string
  academic_year_id: string
  school_id: string
  assessment_type: 'BASELINE' | 'MIDLINE' | 'ENDLINE'
  sequence_no: number
  class_level: number | null
  name: string
  assessment_date: string | null
  maximum_marks: number
  status: string
  imported_rows: number
  mapped_rows: number
  valid_submitted_results: number
  absent_students: number
  warning_rows: number
  error_rows: number
  unresolved_warning_rows: number
  missing_import_students: number
  unmatched_student_rows: number
  eligible_students: number | null
  missing_students: number | null
  participation_percentage: number | null
  average_marks: number | null
  average_percentage: number | null
  results: AssessmentReportResult[]
}

export interface MidlineAssessmentReport {
  assessment_id: string
  class_level: number | null
  sequence_no: number
  name: string
  assessment_date: string | null
  maximum_marks: number
  status: string
  valid_submitted_results: number
  absent_students: number
  average_marks: number | null
  average_percentage: number | null
}

export interface AssessmentLongitudinalResult {
  student_id: string
  baseline_percentage: number
  endline_percentage: number
  percentage_point_change: number
}

export interface AssessmentLongitudinalReport {
  baseline_assessment_id: string | null
  endline_assessment_id: string | null
  midline_assessments: MidlineAssessmentReport[]
  matched_students: number
  baseline_only_students: number
  endline_only_students: number
  average_baseline_percentage: number | null
  average_endline_percentage: number | null
  average_percentage_point_change: number | null
  results: AssessmentLongitudinalResult[]
}

interface ReportResponse<T> {
  group_by: string
  items: T[]
}

async function getReport<T>(
  endpoint: string,
  filters: ReportingFilters,
  groupBy: ReportingGroup | AttendanceGroup = 'project',
  options: { studentId?: string; offset?: number; limit?: number } = {},
): Promise<ReportResponse<T>> {
  const token = getSessionToken()

  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const params = new URLSearchParams({
    group_by: groupBy,
    academic_year_id: filters.academicYearId,
  })

  if (options.studentId) params.set('student_id', options.studentId)
  if (options.offset !== undefined) params.set('offset', String(options.offset))
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  if (filters.startDate) params.set('start_date', filters.startDate)
  if (filters.endDate) params.set('end_date', filters.endDate)
  if (filters.schoolId) params.set('school_id', filters.schoolId)
  if (filters.classDivisionId) {
    params.set('class_division_id', filters.classDivisionId)
  }
  if (filters.paraTeacherId) {
    params.set('para_teacher_id', filters.paraTeacherId)
  }

  let response: Response

  try {
    response = await fetch(
      `${apiBaseUrl}/reporting/${endpoint}?${params.toString()}`,
      {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
        },
      },
    )
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }

  if (response.status === 403) {
    throw new Error('You do not have permission to view reporting data.')
  }

  if (!response.ok) {
    throw new Error(
      `Unable to load the ${endpoint.replaceAll('/', ' ')} report (HTTP ${response.status}).`,
    )
  }

  const data: unknown = await response.json()

  if (
    typeof data !== 'object' ||
    data === null ||
    !('items' in data) ||
    !Array.isArray(data.items)
  ) {
    throw new Error('The reporting service returned an invalid response.')
  }

  return data as ReportResponse<T>
}

export const getDeliveryReport = (
  filters: ReportingFilters,
  groupBy: ReportingGroup = 'project',
) => getReport<DeliveryReportItem>('delivery', filters, groupBy)

export const getAttendanceReport = async (
  filters: ReportingFilters,
  groupBy: AttendanceGroup = 'project',
  options: { studentId?: string; offset?: number; limit?: number } = {},
): Promise<AttendanceReportResponse> => {
  const attendanceFilters: ReportingFilters = {
    academicYearId: filters.academicYearId,
    startDate: filters.startDate,
    endDate: filters.endDate,
    schoolId: filters.schoolId,
    classDivisionId: filters.classDivisionId,
  }

  const result = await getReport<AttendanceReportItem>(
    'attendance',
    attendanceFilters,
    groupBy,
    options,
  )

  if (
    !['project', 'school', 'class_division', 'student'].includes(result.group_by) ||
    !('total_groups' in result) ||
    typeof result.total_groups !== 'number' ||
    !('offset' in result) ||
    typeof result.offset !== 'number' ||
    !('limit' in result) ||
    typeof result.limit !== 'number'
  ) {
    throw new Error('The reporting service returned an invalid attendance response.')
  }

  return {
    ...result,
    group_by: result.group_by as AttendanceGroup,
    total_groups: result.total_groups,
    offset: result.offset,
    limit: result.limit,
  }
}

export const searchReportStudents = async (
  filters: ReportingFilters,
  search: string,
): Promise<StudentReportOption[]> => {
  const token = getSessionToken()

  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const params = new URLSearchParams({
    academic_year_id: filters.academicYearId,
    search,
    offset: '0',
    limit: '100',
  })

  if (filters.startDate) params.set('start_date', filters.startDate)
  if (filters.endDate) params.set('end_date', filters.endDate)
  if (filters.schoolId) params.set('school_id', filters.schoolId)
  if (filters.classDivisionId) {
    params.set('class_division_id', filters.classDivisionId)
  }

  let response: Response

  try {
    response = await fetch(`${apiBaseUrl}/reporting/students?${params}`, {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'application/json',
      },
    })
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to view reporting data.')
  }
  if (!response.ok) {
    throw new Error(`Unable to search reporting students (HTTP ${response.status}).`)
  }

  const data: unknown = await response.json()

  if (
    typeof data !== 'object' ||
    data === null ||
    !('items' in data) ||
    !Array.isArray(data.items)
  ) {
    throw new Error('The reporting service returned an invalid student response.')
  }

  return data.items.map((item: unknown) => {
    if (
      typeof item !== 'object' ||
      item === null ||
      !('student_id' in item) ||
      typeof item.student_id !== 'string' ||
      !('student_code' in item) ||
      typeof item.student_code !== 'string' ||
      !('student_name' in item) ||
      typeof item.student_name !== 'string'
    ) {
      throw new Error('The reporting service returned an invalid student response.')
    }

    return {
      student_id: item.student_id,
      student_code: item.student_code,
      student_name: item.student_name,
    }
  })
}

export const getEngagementReport = (
  filters: ReportingFilters,
  groupBy: ReportingGroup = 'project',
) => getReport<EngagementReportItem>('engagement', filters, groupBy)

export const getDeliveryTrend = (
  filters: ReportingFilters,
  groupBy: ReportingGroup = 'project',
) => getReport<DeliveryTrendItem>('trends/delivery', filters, groupBy)

export const getTlmReport = (
  filters: ReportingFilters,
  groupBy: ReportingGroup = 'project',
) => getReport<TlmReportItem>('tlm', filters, groupBy)

async function getAssessmentReportData<T>(path: string): Promise<T> {
  const token = getSessionToken()
  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}/reporting/assessments/${path}`, {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'application/json',
      },
    })
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to view reporting data.')
  }
  if (response.status === 404) {
    throw new Error('The requested assessment report is not available.')
  }
  if (!response.ok) {
    throw new Error(`Unable to load assessment reporting data (HTTP ${response.status}).`)
  }

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error('The reporting service returned an invalid assessment response.')
  }
  if (typeof data !== 'object' || data === null) {
    throw new Error('The reporting service returned an invalid assessment response.')
  }

  return data as T
}

export const getAssessmentReport = (assessmentId: string) =>
  getAssessmentReportData<AssessmentReport>(
    encodeURIComponent(assessmentId),
  )

export const getAssessmentLongitudinalReport = (assessmentId: string) =>
  getAssessmentReportData<AssessmentLongitudinalReport>(
    `${encodeURIComponent(assessmentId)}/longitudinal`,
  )

export const getClassesReport = async (
  filters: ReportingFilters,
): Promise<ClassMonitoringResponse> => {
  const token = getSessionToken()

  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const params = new URLSearchParams({
    academic_year_id: filters.academicYearId,
  })

  if (filters.startDate) params.set('start_date', filters.startDate)
  if (filters.endDate) params.set('end_date', filters.endDate)
  if (filters.schoolId) params.set('school_id', filters.schoolId)
  if (filters.classDivisionId) {
    params.set('class_division_id', filters.classDivisionId)
  }

  let response: Response

  try {
    response = await fetch(
      `${apiBaseUrl}/reporting/classes?${params.toString()}`,
      {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
        },
      },
    )
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }

  if (response.status === 403) {
    throw new Error('You do not have permission to view reporting data.')
  }

  if (!response.ok) {
    throw new Error(
      `Unable to load class monitoring data (HTTP ${response.status}).`,
    )
  }

  const data: unknown = await response.json()

  if (
    typeof data !== 'object' ||
    data === null ||
    !('items' in data) ||
    !Array.isArray(data.items)
  ) {
    throw new Error(
      'The class monitoring service returned an invalid response.',
    )
  }

  return data as ClassMonitoringResponse
}

function monitoringDateParams(
  filters: ReportingFilters,
  includeSchool = false,
  includeClass = false,
): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.academicYearId) {
    params.set('academic_year_id', filters.academicYearId)
  }
  if (filters.startDate) params.set('start_date', filters.startDate)
  if (filters.endDate) params.set('end_date', filters.endDate)
  if (includeSchool && filters.schoolId) {
    params.set('school_id', filters.schoolId)
  }
  if (includeClass && filters.classDivisionId) {
    params.set('class_division_id', filters.classDivisionId)
  }
  return params
}

async function getMonitoringData<T>(
  endpoint: string,
  params = new URLSearchParams(),
): Promise<T> {
  const token = getSessionToken()
  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const query = params.toString()
  let response: Response
  try {
    response = await fetch(
      `${apiBaseUrl}/reporting/${endpoint}${query ? `?${query}` : ''}`,
      {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
        },
      },
    )
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to view reporting data.')
  }
  if (!response.ok) {
    throw new Error(
      `Unable to load ${endpoint.replaceAll('/', ' ')} monitoring data (HTTP ${response.status}).`,
    )
  }

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error('The reporting service returned an invalid response.')
  }
  if (
    typeof data !== 'object' ||
    data === null ||
    !('items' in data) ||
    !Array.isArray(data.items)
  ) {
    throw new Error('The reporting service returned an invalid monitoring response.')
  }
  return data as T
}

export const getSchoolMonitoring = (filters: ReportingFilters) =>
  getMonitoringData<SchoolMonitoringResponse>(
    'schools',
    monitoringDateParams(filters, true),
  )

export const getStudentMonitoring = (
  filters: ReportingFilters,
  options: { search?: string; offset?: number; limit?: number } = {},
) => {
  const params = monitoringDateParams(filters, true, true)
  if (options.search?.trim()) params.set('search', options.search.trim())
  if (options.offset !== undefined) params.set('offset', String(options.offset))
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  return getMonitoringData<StudentMonitoringResponse>('students', params)
}

export const getStudentMonitoringDetail = (
  studentId: string,
  filters: ReportingFilters,
) =>
  getMonitoringData<StudentMonitoringResponse>(
    `students/${encodeURIComponent(studentId)}`,
    monitoringDateParams(filters),
  )

export const getParaTeacherMonitoring = (filters: ReportingFilters) =>
  getMonitoringData<ParaTeacherMonitoringResponse>(
    'para-teachers',
    monitoringDateParams(filters, true),
  )

export interface MonthlyManagementRequest {
  year: number
  month: number
  academicYearId: string
  schoolId?: string
}

export interface MonthlyManagementExportRequest extends MonthlyManagementRequest {
  format: 'xlsx' | 'pdf'
}

export const exportMonthlyManagementReport = async (
  request: MonthlyManagementExportRequest,
): Promise<ReportExportDownload> => {
  const token = getSessionToken()
  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const params = new URLSearchParams({
    year: String(request.year),
    month: String(request.month),
    academic_year_id: request.academicYearId,
    file_format: request.format,
  })
  if (request.schoolId) params.set('school_id', request.schoolId)

  let response: Response
  try {
    response = await fetch(
      `${apiBaseUrl}/reporting/monthly-management/export?${params.toString()}`,
      {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: request.format === 'pdf'
            ? 'application/pdf'
            : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        },
      },
    )
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to export reporting data.')
  }
  if (!response.ok) {
    throw new Error(await exportErrorMessage(response))
  }

  const contentType = response.headers.get('content-type') ?? ''
  const mediaType = contentType.split(';', 1)[0].trim().toLowerCase()
  const expectedMediaType = request.format === 'pdf'
    ? 'application/pdf'
    : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  if (
    mediaType !== expectedMediaType &&
    mediaType !== 'application/octet-stream'
  ) {
    throw new Error(
      'The reporting service returned an unexpected file type; the report was not downloaded.',
    )
  }

  let blob: Blob
  try {
    blob = await response.blob()
  } catch {
    throw new Error('Unable to read the exported report file.')
  }

  return {
    blob,
    filename: responseFilename(response.headers.get('content-disposition')),
    contentType: contentType || blob.type,
  }
}

export const getMonthlyManagementReport = async (
  request: MonthlyManagementRequest,
): Promise<MonthlyManagementReport> => {
  const token = getSessionToken()
  if (!token) {
    throw new Error('Your session is missing. Please sign in again.')
  }

  const params = new URLSearchParams({
    year: String(request.year),
    month: String(request.month),
    academic_year_id: request.academicYearId,
  })
  if (request.schoolId) params.set('school_id', request.schoolId)

  let response: Response
  try {
    response = await fetch(
      `${apiBaseUrl}/reporting/monthly-management?${params.toString()}`,
      {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
        },
      },
    )
  } catch {
    throw new Error('Unable to reach the reporting service.')
  }

  if (response.status === 401) {
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to view reporting data.')
  }
  if (response.status === 404) {
    throw new Error('The selected academic year is not available.')
  }
  if (response.status === 422) {
    throw new Error('The selected month must fall entirely within the academic year.')
  }
  if (!response.ok) {
    throw new Error(
      `Unable to load the monthly management report (HTTP ${response.status}).`,
    )
  }

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error('The reporting service returned an invalid monthly report.')
  }

  const isRecord = (value: unknown): value is Record<string, unknown> =>
    typeof value === 'object' && value !== null
  const hasItems = (value: unknown): value is { items: unknown[] } =>
    isRecord(value) && Array.isArray(value.items)

  if (
    !isRecord(data) ||
    !isRecord(data.period) ||
    !isRecord(data.attendance) ||
    !isRecord(data.evidence) ||
    !hasItems(data.delivery) ||
    !hasItems(data.engagement) ||
    !hasItems(data.tlm) ||
    !hasItems(data.schools) ||
    !isRecord(data.assessments) ||
    !Array.isArray(data.assessments.events) ||
    (typeof data.assessments.message !== 'string' &&
      data.assessments.message !== null)
  ) {
    throw new Error('The reporting service returned an invalid monthly report.')
  }

  return data as unknown as MonthlyManagementReport
}

export interface ClassAssessmentRecord {
  assessment_id: string
  academic_year_id: string
  assessment_type: 'BASELINE' | 'MIDLINE' | 'ENDLINE'
  sequence_no: number
  class_level: number | null
  name: string
  assessment_date: string
  maximum_marks: number
  status: string
  result_scope: string
  result_count: number
  average_marks: number | null
  average_percentage: number | null
  assessment_import_scope: string
  assessment_import_class_divisions: Array<{
    class_division_id: string
    class_level: number
    division: string
  }>
}

export interface ClassLongitudinalAssessment {
  baseline_assessment_id: string
  endline_assessment_id: string
  matched_students: number
  average_baseline_percentage: number | null
  average_endline_percentage: number | null
  average_percentage_point_change: number | null
  result_scope: string
  results: Array<{
    student_id: string
    baseline_percentage: number
    endline_percentage: number
    percentage_point_change: number
  }>
}

export interface ClassMonitoringItem {
  class_division_id: string
  school_id: string
  school_code: string
  school_name: string
  class_level: number
  division: string
  status: 'ACTIVE' | 'INACTIVE'
  active_students: number
  para_teachers: number

  evidence: {
    eligible_completed_sessions: number
    sessions_with_evidence: number
    completeness_percentage: number | null
  }

  delivery: DeliveryReportItem | null

  delivery_trend: DeliveryTrendItem[]

  attendance: AttendanceReportItem | null

  engagement: EngagementReportItem | null

  tlm: TlmReportItem | null

  assessment: {
    latest: ClassAssessmentRecord | null
    baseline: ClassAssessmentRecord | null
    endline: ClassAssessmentRecord | null
    longitudinal: ClassLongitudinalAssessment | null
  }

  observations: MonitoringObservations

  attention: MonitoringAttentionFlag[]
}

export interface MonitoringObservations {
  classroom_observations: number
  classroom_reports_pending: number
  classroom_reports_complete: number
  stem_inspections: number
  stem_reports_pending: number
  stem_reports_complete: number
}

export interface MonitoringAttentionFlag {
  code: string
  scope: string
  count: number
}

export interface SchoolMonitoringItem {
  school_id: string
  school_code: string
  school_name: string
  active_students: number
  class_divisions: number
  para_teachers: number
  delivery: Partial<DeliveryReportItem>
  attendance: AttendanceReportItem
  engagement: Partial<EngagementReportItem>
  tlm: Partial<TlmReportItem>
  assessment: {
    latest: Pick<
      ClassAssessmentRecord,
      'assessment_id' | 'assessment_type' | 'sequence_no' | 'class_level' | 'name' | 'assessment_date' | 'maximum_marks' | 'status'
    > | null
    baseline: AssessmentReport | null
    endline: AssessmentReport | null
    longitudinal: AssessmentLongitudinalReport | null
  }
  observations: MonitoringObservations
  evidence: {
    eligible_completed_sessions: number
    sessions_with_evidence: number
    completeness_percentage: number | null
  }
}

export interface SchoolMonitoringResponse {
  items: SchoolMonitoringItem[]
  total_schools: number
}

export interface MonthlyManagementReport {
  period: {
    year: number
    month: number
    start_date: string
    end_date: string
    academic_year_id: string
    academic_year_name: string
  }
  delivery: ReportResponse<DeliveryReportItem>
  attendance: Pick<
    AttendanceReportItem,
    | 'eligible_record_count'
    | 'present_record_count'
    | 'absent_record_count'
    | 'attendance_percentage'
  >
  engagement: ReportResponse<EngagementReportItem>
  tlm: ReportResponse<TlmReportItem>
  evidence: {
    eligible_completed_sessions: number
    sessions_with_evidence: number
  }
  schools: SchoolMonitoringResponse
  assessments: {
    message: string | null
    events: AssessmentReport[]
  }
}

export interface ClassMonitoringResponse {
  items: ClassMonitoringItem[]
  total_class_divisions: number
}

export interface StudentMonitoringAssessment {
  assessment_id: string
  assessment_type: 'BASELINE' | 'MIDLINE' | 'ENDLINE'
  sequence_no: number
  name: string
  assessment_date: string | null
  aggregate_marks: number | null
  is_absent: boolean
  maximum_marks: number
  percentage: number | null
}

export interface StudentMonitoringItem {
  student_id: string
  student_code: string
  student_name: string
  status: 'ACTIVE' | 'INACTIVE'
  school_id: string
  school_code: string
  school_name: string
  class_division_id: string
  class_level: number
  division: string
  assessment: {
    latest: StudentMonitoringAssessment | null
    baseline: StudentMonitoringAssessment | null
    endline: StudentMonitoringAssessment | null
    percentage_point_change: number | null
  }
  attendance: AttendanceReportItem
}

export interface StudentMonitoringResponse {
  items: StudentMonitoringItem[]
  total_students: number
  offset: number
  limit: number
}

export interface ParaTeacherMonitoringItem extends Partial<
  Omit<DeliveryReportItem, 'para_teacher_code' | 'para_teacher_name'>
> {
  para_teacher_id: string
  para_teacher_code: string | null
  para_teacher_name: string | null
  school_id: string
  school_code: string
  school_name: string
  engagement: EngagementReportItem | null
  tlm: TlmReportItem | null
  observations: MonitoringObservations
}

export interface ParaTeacherMonitoringResponse {
  items: ParaTeacherMonitoringItem[]
  total_para_teachers: number
}
