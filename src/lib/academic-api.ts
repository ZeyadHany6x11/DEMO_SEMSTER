export type AcademicStudentSummary = {
  student_id: string;
  display_name: string;
  display_name_ar: string;
  program_id: string;
  program_name: string;
  program_name_ar: string;
  academic_status: "active" | "academic_probation" | "graduated";
  current_level: number | null;
  current_semester: number | null;
  gpa: number | null;
};

export type AcademicCourseRequirementCheck = {
  course_code: string | null;
  name_en: string | null;
  name_ar: string | null;
  passed: boolean;
};

export type AcademicCourse = {
  course_id?: number | null;
  placement_id: number;
  course_code: string;
  name_en: string;
  name_ar: string | null;
  credit_hours: number | null;
  level_no: number;
  semester_no: number;
  attempt_number?: number;
  attempt_id?: number;
  academic_term?: string;
  letter_grade?: string;
  grade_points?: number;
  outcome?: "passed" | "failed";
  is_retake?: number;
  is_currently_enrolled?: boolean;
  is_placeholder?: number;
  is_elective_slot?: number;
  prerequisite_text_as_printed?: string | null;
  prerequisite_checks?: AcademicCourseRequirementCheck[];
  corequisite_checks?: AcademicCourseRequirementCheck[];
  prerequisite_status?:
    | "recorded_prerequisites_passed"
    | "recorded_prerequisites_not_all_passed"
    | "prerequisite_text_available_check_unresolved"
    | "no_prerequisite_rule_recorded";
};

export type AcademicStudentRecord = AcademicStudentSummary & {
  enrollment_year: number;
  last_level_completed: number | null;
  gpa_scale: number;
  gpa_source: string;
  graduation_year: number | null;
  scenario_key: string;
  scenario_notes: string;
  data_classification: string;
  passed_courses: AcademicCourse[];
  failed_courses: AcademicCourse[];
  course_attempts: AcademicCourse[];
  current_enrollments: AcademicCourse[];
  remaining_study_plan: AcademicCourse[];
  progress_counts: {
    passed_placements: number;
    failed_placements: number;
    current_enrollments: number;
    remaining_placements: number;
  };
};

export type StudentAuthResponse = {
  expires_in: number;
  must_change_password: boolean;
  student: AcademicStudentSummary;
};

async function readResponse<T>(response: Response): Promise<T> {
  const body = (await response.json().catch(() => ({}))) as { detail?: string };
  if (!response.ok)
    throw new Error(body.detail || "The student service could not complete your request.");
  return body as T;
}

export async function loginStudent(username: string, password: string) {
  const response = await fetch("/api/academic/auth/login", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  return readResponse<StudentAuthResponse>(response);
}

export async function changeStudentPassword(currentPassword: string, newPassword: string) {
  const response = await fetch("/api/academic/auth/change-password", {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
  return readResponse<StudentAuthResponse>(response);
}

export async function getMyAcademicRecord() {
  const response = await fetch("/api/academic/me", { credentials: "include" });
  return readResponse<AcademicStudentRecord>(response);
}

export async function logoutStudent() {
  const response = await fetch("/api/academic/auth/logout", {
    method: "POST",
    credentials: "include",
  });
  return readResponse<{ ok: boolean }>(response);
}
