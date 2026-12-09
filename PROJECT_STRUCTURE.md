# PROJECT_STRUCTURE — Amoozeshyar

Generated from the current Django checkout. This document describes inspected code, not intended behavior.

## Runtime and registered applications

- Django settings module: `config.settings`
- Database engine: `django.db.backends.sqlite3`
- Registered local apps:
  - `apps.core` (`/home/esmaeili/Projects/Amoozeshyar/apps/core`)
  - `apps.core.enrollment` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/enrollment`)
  - `apps.core.tuition` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/tuition`)
  - `apps.core.grading` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/grading`)
  - `apps.core.requests` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/requests`)
  - `apps.core.scheduling` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/scheduling`)
  - `apps.core.attendance` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/attendance`)
  - `apps.core.classroom` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/classroom`)
  - `apps.core.tickets` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/tickets`)
  - `apps.core.online_exam` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/online_exam`)
  - `apps.core.people` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/people`)
  - `apps.core.student_services` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/student_services`)
  - `apps.core.notifications` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/notifications`)
  - `apps.core.thesis` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/thesis`)
  - `apps.core.accounts` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/accounts`)
  - `apps.core.counseling` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/counseling`)
  - `apps.core.reports` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/reports`)
  - `apps.core.internship` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/internship`)
  - `apps.core.scholarships` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/scholarships`)
  - `apps.core.curriculum` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/curriculum`)
  - `apps.core.communication` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/communication`)
  - `apps.core.system_settings` (`/home/esmaeili/Projects/Amoozeshyar/apps/core/system_settings`)

## Domain models

All domain models are defined in `apps/core/models.py` as required by SSOT.

### `Constant`
- `constant_id` (AutoField), blank allowed
- `category` (CharField)
- `code` (CharField)
- `label` (CharField)
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed

### `Person`
- `id` (BigAutoField), blank allowed
- `password` (CharField)
- `last_login` (DateTimeField), nullable, blank allowed
- `is_superuser` (BooleanField)
- `username` (CharField)
- `is_staff` (BooleanField)
- `is_active` (BooleanField)
- `date_joined` (DateTimeField)
- `first_name` (CharField)
- `last_name` (CharField)
- `email` (EmailField)
- `national_id` (CharField)
- `birth_date` (DateField)
- `gender` (ForeignKey) → `Constant`, nullable, blank allowed
- `address` (CharField), blank allowed
- `profile_image_path` (CharField), blank allowed
- `preferred_language` (ForeignKey) → `Constant`, nullable, blank allowed
- `is_notification_enabled` (BooleanField)
- `birth_place` (CharField)
- `failed_login_count` (PositiveIntegerField)
- `locked_until` (DateTimeField), nullable, blank allowed
- `updated_at` (DateTimeField), blank allowed
- `groups` (ManyToManyField) → `Group`, blank allowed
- `user_permissions` (ManyToManyField) → `Permission`, blank allowed
- Relations: `gender` → `Constant`; `preferred_language` → `Constant`; `groups` → `Group`; `user_permissions` → `Permission`

### `Teacher`
- `id` (BigAutoField), blank allowed
- `person` (OneToOneField) → `Person`
- `teacher_code` (CharField)
- `department` (ForeignKey) → `Department`
- `academic_rank` (ForeignKey) → `Constant`, nullable, blank allowed
- `hire_date` (DateField)
- Relations: `person` → `Person`; `department` → `Department`; `academic_rank` → `Constant`

### `Student`
- `id` (BigAutoField), blank allowed
- `person` (ForeignKey) → `Person`
- `student_code` (CharField)
- `educational_level` (ForeignKey) → `Constant`, nullable, blank allowed
- `field` (ForeignKey) → `Field`
- `application_date` (DateField)
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- `admission_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `previous_term_gpa` (DecimalField), nullable, blank allowed
- `total_gpa` (DecimalField), nullable, blank allowed
- `passed_units` (PositiveIntegerField)
- `tuition_debt` (DecimalField)
- `completed_terms` (PositiveSmallIntegerField)
- Relations: `person` → `Person`; `educational_level` → `Constant`; `field` → `Field`; `status` → `Constant`; `admission_type` → `Constant`

### `Lesson`
- `id` (BigAutoField), blank allowed
- `lesson_code` (CharField)
- `title` (CharField)
- `practical_units` (PositiveSmallIntegerField)
- `theory_units` (PositiveSmallIntegerField)
- `lesson_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `department` (ForeignKey) → `Department`
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed
- Relations: `lesson_type` → `Constant`; `department` → `Department`

### `Term`
- `id` (BigAutoField), blank allowed
- `term_code` (CharField)
- `semester` (ForeignKey) → `Constant`, nullable, blank allowed
- `academic_year` (CharField)
- `start_date` (DateField)
- `end_date` (DateField)
- `registration_start` (DateTimeField)
- `registration_end` (DateTimeField)
- `add_drop_start` (DateTimeField)
- `add_drop_end` (DateTimeField)
- `emergency_drop_start` (DateTimeField)
- `emergency_drop_end` (DateTimeField)
- `is_active` (BooleanField)
- Relations: `semester` → `Constant`

### `Payment`
- `id` (BigAutoField), blank allowed
- `term` (ForeignKey) → `Term`
- `amount` (DecimalField)
- `payment_date` (DateTimeField)
- `tracking_code` (CharField)
- `student` (ForeignKey) → `Student`
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `term` → `Term`; `student` → `Student`; `status` → `Constant`

### `Exam`
- `id` (BigAutoField), blank allowed
- `offering` (ForeignKey) → `CourseOffering`
- `exam_date` (DateField)
- `exam_type` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `offering` → `CourseOffering`; `exam_type` → `Constant`

### `LessonGroups`
- `id` (BigAutoField), blank allowed
- `name` (CharField)
- `created_at` (DateTimeField), blank allowed
- `created_by` (ForeignKey) → `Person`
- `teacher` (ForeignKey) → `Teacher`
- `is_active` (BooleanField)
- `members` (ManyToManyField) → `Person`
- Relations: `created_by` → `Person`; `teacher` → `Teacher`; `members` → `Person`

### `ParkingPasses`
- `id` (BigAutoField), blank allowed
- `parking_pass_code` (CharField)
- `aquisition_date` (DateField), blank allowed
- `expiration_date` (DateField)
- `charge` (BigIntegerField)
- `owner` (OneToOneField) → `Person`
- Relations: `owner` → `Person`

### `Role`
- `id` (BigAutoField), blank allowed
- `role_name` (CharField)
- `description` (CharField), nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- `is_active` (BooleanField)

### `UserAccount`
- `id` (BigAutoField), blank allowed
- `person` (ForeignKey) → `Person`
- `role` (ForeignKey) → `Role`
- `username` (CharField)
- `password` (CharField)
- `created_at` (DateTimeField), blank allowed
- `is_active` (BooleanField)
- `failed_login_count` (PositiveIntegerField)
- `locked_until` (DateTimeField), nullable, blank allowed
- `last_login_at` (DateTimeField), nullable, blank allowed
- `last_activity_at` (DateTimeField), nullable, blank allowed
- `password_changed_at` (DateTimeField), nullable, blank allowed
- Relations: `person` → `Person`; `role` → `Role`

### `Prerequisite`
- `prereq_id` (AutoField), blank allowed
- `lesson` (ForeignKey) → `Lesson`
- `prerequisite_lesson` (ForeignKey) → `Lesson`
- `prerequisite_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `lesson` → `Lesson`; `prerequisite_lesson` → `Lesson`; `prerequisite_type` → `Constant`

### `Classroom`
- `id` (BigAutoField), blank allowed
- `building_name` (TextField)
- `room_number` (TextField)
- `capacity` (IntegerField)
- `classroom_type` (TextField)

### `CourseOffering`
- `id` (BigAutoField), blank allowed
- `lesson` (ForeignKey) → `Lesson`
- `term` (ForeignKey) → `Term`
- `teacher` (ForeignKey) → `Teacher`
- `capacity` (PositiveIntegerField)
- `day_of_week` (ForeignKey) → `Constant`, nullable, blank allowed
- `start_time` (TimeField)
- `end_time` (TimeField)
- `classroom` (ForeignKey) → `Classroom`
- `exam_date` (DateField), nullable, blank allowed
- `exam_time` (TimeField), nullable, blank allowed
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed
- Relations: `lesson` → `Lesson`; `term` → `Term`; `teacher` → `Teacher`; `day_of_week` → `Constant`; `classroom` → `Classroom`

### `Enrollment`
- `EnrollmentId` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `offering` (ForeignKey) → `CourseOffering`
- `enrollment_date` (DateTimeField), blank allowed
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- `enrollment_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `drop_date` (DateField), nullable, blank allowed
- Relations: `student` → `Student`; `offering` → `CourseOffering`; `status` → `Constant`; `enrollment_type` → `Constant`

### `Grade`
- `id` (BigAutoField), blank allowed
- `enrollment` (ForeignKey) → `Enrollment`
- `score` (DecimalField), nullable, blank allowed
- Relations: `enrollment` → `Enrollment`

### `GradeAppeal`
- `id` (BigAutoField), blank allowed
- `enrollment` (ForeignKey) → `Enrollment`
- `appeal_reason` (TextField)
- `appeal_date` (DateTimeField)
- `appeal_status` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `enrollment` → `Enrollment`; `appeal_status` → `Constant`

### `Attendance`
- `id` (BigAutoField), blank allowed
- `enrollment` (ForeignKey) → `Enrollment`
- `session_number` (IntegerField)
- `session_date` (DateField)
- `attendance_status` (ForeignKey) → `Constant`, nullable, blank allowed
- `attendance_time` (TimeField)
- `description` (TextField)
- `recorded_by` (ForeignKey) → `UserAccount`
- `created_at` (DateTimeField), blank allowed
- Relations: `enrollment` → `Enrollment`; `attendance_status` → `Constant`; `recorded_by` → `UserAccount`

### `TicketCategory`
- `category_id` (AutoField), blank allowed
- `name` (CharField)
- `parent` (ForeignKey) → `TicketCategory`, nullable, blank allowed
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed
- Relations: `parent` → `TicketCategory`

### `Ticket`
- `id` (BigAutoField), blank allowed
- `creator` (ForeignKey) → `Person`
- `creator_role` (ForeignKey) → `Constant`, nullable, blank allowed
- `category` (ForeignKey) → `TicketCategory`
- `subject` (CharField)
- `content` (CharField)
- `parent` (ForeignKey) → `Ticket`, nullable, blank allowed
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- `assigned_to` (ForeignKey) → `Person`, nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- `updated_at` (DateTimeField), blank allowed
- Relations: `creator` → `Person`; `creator_role` → `Constant`; `category` → `TicketCategory`; `parent` → `Ticket`; `status` → `Constant`; `assigned_to` → `Person`

### `OnlineClass`
- `id` (BigAutoField), blank allowed
- `teacher` (ForeignKey) → `Teacher`
- `offering` (ForeignKey) → `CourseOffering`
- `start_at` (DateTimeField)
- `end_at` (DateTimeField)
- `title` (CharField)
- `meeting_link` (URLField)
- Relations: `teacher` → `Teacher`; `offering` → `CourseOffering`

### `TuitionReceipt`
- `tuition_receipt_key` (AutoField), blank allowed
- `receipt_serial_code` (CharField)
- `receipt_payment_link` (ForeignKey) → `Payment`
- `receipt_issued_on` (DateTimeField), blank allowed
- `receipt_document_uri` (CharField), blank allowed
- Relations: `receipt_payment_link` → `Payment`

### `RefundRequest`
- `refund_case_key` (AutoField), blank allowed
- `refund_payment_link` (ForeignKey) → `Payment`
- `refund_value_requested` (DecimalField)
- `refund_justification_text` (TextField)
- `refund_review_state` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `refund_payment_link` → `Payment`; `refund_review_state` → `Constant`

### `StudentServiceRequest`
- `student_service_case_key` (AutoField), blank allowed
- `service_requester` (ForeignKey) → `Student`
- `service_request_kind` (ForeignKey) → `Constant`, nullable, blank allowed
- `service_request_data` (TextField), blank allowed
- `service_decision_state` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `service_requester` → `Student`; `service_request_kind` → `Constant`; `service_decision_state` → `Constant`

### `ScholarshipApplication`
- `scholarship_application_key` (AutoField), blank allowed
- `scholarship_applicant` (ForeignKey) → `Student`
- `scholarship_type` (CharField)
- `scholarship_reason` (TextField)
- `scholarship_status` (ForeignKey) → `Constant`, nullable, blank allowed
- `scholarship_submitted_at` (DateTimeField), blank allowed
- Relations: `scholarship_applicant` → `Student`; `scholarship_status` → `Constant`

### `CounselingAppointment`
- `counseling_appointment_key` (AutoField), blank allowed
- `counseling_student_link` (ForeignKey) → `Student`
- `counseling_teacher_link` (ForeignKey) → `Teacher`
- `counseling_date` (DateTimeField)
- `counseling_topic` (CharField)
- `counseling_description` (TextField), blank allowed
- `counseling_status` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `counseling_student_link` → `Student`; `counseling_teacher_link` → `Teacher`; `counseling_status` → `Constant`

### `Proposal`
- `proposal_case_key` (AutoField), blank allowed
- `proposal_student_link` (ForeignKey) → `Student`
- `proposal_title` (CharField)
- `proposal_description` (TextField)
- `proposal_submitted_at` (DateTimeField), blank allowed
- `proposal_status` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `proposal_student_link` → `Student`; `proposal_status` → `Constant`

### `TransferRequest`
- `transfer_id` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `destination_university` (CharField)
- `review_status` (ForeignKey) → `Constant`, nullable, blank allowed
- `course_compatibility_result` (TextField), blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `student` → `Student`; `review_status` → `Constant`

### `GraduationAudit`
- `audit_id` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `curriculum` (ForeignKey) → `Curriculum`
- `graduation_status` (ForeignKey) → `Constant`, nullable, blank allowed
- `audit_date` (DateTimeField), blank allowed
- Relations: `student` → `Student`; `curriculum` → `Curriculum`; `graduation_status` → `Constant`

### `EducationalChangeLog`
- `log_id` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `change_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `changed_by` (ForeignKey) → `UserAccount`
- `changed_at` (DateTimeField), blank allowed
- `description` (TextField), blank allowed
- Relations: `student` → `Student`; `change_type` → `Constant`; `changed_by` → `UserAccount`

### `Curriculum`
- `curriculum_id` (AutoField), blank allowed
- `field` (ForeignKey) → `Field`
- `lesson` (ForeignKey) → `Lesson`
- `requirement_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `recommended_term` (IntegerField)
- `calculated_units` (IntegerField)
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed
- Relations: `field` → `Field`; `lesson` → `Lesson`; `requirement_type` → `Constant`

### `Communication`
- `communication_id` (AutoField), blank allowed
- `sender` (ForeignKey) → `UserAccount`
- `receiver` (ForeignKey) → `UserAccount`
- `subject` (CharField)
- `message_body` (TextField)
- `communication_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- `sent_at` (DateTimeField), blank allowed
- `is_read` (BooleanField)
- `read_at` (DateTimeField), nullable, blank allowed
- Relations: `sender` → `UserAccount`; `receiver` → `UserAccount`; `communication_type` → `Constant`; `status` → `Constant`

### `SystemSetting`
- `setting_id` (AutoField), blank allowed
- `setting_key` (CharField)
- `setting_value` (CharField)
- `data_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `description` (TextField), nullable, blank allowed
- `updated_at` (DateTimeField), blank allowed
- `updated_by` (ForeignKey) → `UserAccount`, nullable, blank allowed
- Relations: `data_type` → `Constant`; `updated_by` → `UserAccount`

### `CreditTransferRequest`
- `transfer_request_id` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `source_university` (CharField)
- `request_date` (DateTimeField), blank allowed
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `student` → `Student`; `status` → `Constant`

### `InternshipRequest`
- `internship_request_id` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `organization_name` (CharField)
- `start_date` (DateField)
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `student` → `Student`; `status` → `Constant`

### `ThesisProgressReport`
- `report_id` (AutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `teacher` (ForeignKey) → `Teacher`
- `report_content` (TextField)
- `review_status` (ForeignKey) → `Constant`, nullable, blank allowed
- Relations: `student` → `Student`; `teacher` → `Teacher`; `review_status` → `Constant`

### `Notification`
- `id` (BigAutoField), blank allowed
- `user` (ForeignKey) → `UserAccount`
- `title` (CharField)
- `message` (TextField)
- `related_exam` (ForeignKey) → `Exam`, nullable, blank allowed
- `notification_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `sent_at` (DateTimeField), nullable, blank allowed
- `is_read` (BooleanField)
- `read_at` (DateTimeField), nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `user` → `UserAccount`; `related_exam` → `Exam`; `notification_type` → `Constant`

### `TeacherSurvey`
- `id` (BigAutoField), blank allowed
- `enrollment` (ForeignKey) → `Enrollment`
- `overall_rating` (PositiveSmallIntegerField)
- `teaching_quality` (PositiveSmallIntegerField), nullable, blank allowed
- `behavior` (PositiveSmallIntegerField), nullable, blank allowed
- `submitted_at` (DateTimeField), blank allowed
- `comment` (TextField), blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `enrollment` → `Enrollment`

### `Internship`
- `id` (BigAutoField), blank allowed
- `student` (ForeignKey) → `Student`
- `request_type` (ForeignKey) → `Constant`, nullable, blank allowed
- `company_name` (CharField)
- `intern_start_date` (DateField)
- `duration_hours` (PositiveIntegerField)
- `status` (ForeignKey) → `Constant`, nullable, blank allowed
- `reviewed_by` (ForeignKey) → `UserAccount`, nullable, blank allowed
- `reviewed_at` (DateTimeField), nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `student` → `Student`; `request_type` → `Constant`; `status` → `Constant`; `reviewed_by` → `UserAccount`

### `Faculty`
- `id` (BigAutoField), blank allowed
- `faculty_name` (CharField)
- `faculty_code` (CharField)
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed

### `Department`
- `id` (BigAutoField), blank allowed
- `faculty` (ForeignKey) → `Faculty`
- `department_name` (CharField)
- `department_code` (CharField)
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed
- Relations: `faculty` → `Faculty`

### `Field`
- `id` (BigAutoField), blank allowed
- `department` (ForeignKey) → `Department`
- `field_name` (CharField)
- `field_code` (CharField)
- `is_active` (BooleanField)
- `created_at` (DateTimeField), blank allowed
- Relations: `department` → `Department`

### `AcademicManagementScope`
- `id` (BigAutoField), blank allowed
- `user_account` (OneToOneField) → `UserAccount`
- `faculty` (ForeignKey) → `Faculty`, nullable, blank allowed
- `department` (ForeignKey) → `Department`, nullable, blank allowed
- `created_at` (DateTimeField), blank allowed
- Relations: `user_account` → `UserAccount`; `faculty` → `Faculty`; `department` → `Department`

## Feature module inventory

### `apps/core/academic_structure/`
- `views.py` exists (1840 lines)
- `urls.py` exists (163 lines)
- `forms.py` absent
- `services.py` exists (288 lines)
- `tests.py` absent

### `apps/core/accounts/`
- `views.py` exists (88 lines)
- `urls.py` exists (11 lines)
- `forms.py` absent
- `services.py` exists (375 lines)
- `tests.py` absent

### `apps/core/attendance/`
- `views.py` exists (319 lines)
- `urls.py` exists (23 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/classroom/`
- `views.py` exists (291 lines)
- `urls.py` exists (26 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/communication/`
- `views.py` exists (251 lines)
- `urls.py` exists (22 lines)
- `forms.py` absent
- `services.py` exists (286 lines)
- `tests.py` absent

### `apps/core/counseling/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/curriculum/`
- `views.py` exists (417 lines)
- `urls.py` exists (40 lines)
- `forms.py` absent
- `services.py` exists (115 lines)
- `tests.py` absent

### `apps/core/enrollment/`
- `views.py` exists (67 lines)
- `urls.py` exists (9 lines)
- `forms.py` absent
- `services.py` exists (271 lines)
- `tests.py` absent

### `apps/core/frontend/`
- `views.py` exists (198 lines)
- `urls.py` absent
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/grading/`
- `views.py` exists (540 lines)
- `urls.py` exists (39 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/internship/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/management/`
- `views.py` absent
- `urls.py` absent
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/migrations/`
- `views.py` absent
- `urls.py` absent
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/notifications/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/online_exam/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/people/`
- `views.py` exists (589 lines)
- `urls.py` exists (41 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/reports/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/requests/`
- `views.py` exists (78 lines)
- `urls.py` exists (8 lines)
- `forms.py` absent
- `services.py` exists (182 lines)
- `tests.py` absent

### `apps/core/scheduling/`
- `views.py` exists (742 lines)
- `urls.py` exists (62 lines)
- `forms.py` absent
- `services.py` exists (800 lines)
- `tests.py` absent

### `apps/core/scholarships/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/student_services/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/system_settings/`
- `views.py` exists (217 lines)
- `urls.py` exists (20 lines)
- `forms.py` absent
- `services.py` exists (424 lines)
- `tests.py` absent

### `apps/core/templates/`
- `views.py` absent
- `urls.py` absent
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/thesis/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/tickets/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

### `apps/core/tuition/`
- `views.py` absent
- `urls.py` exists (2 lines)
- `forms.py` absent
- `services.py` absent
- `tests.py` absent

## API routing

Root URL configuration: `config/urls.py`; feature modules are included under `/api/<feature>/`.
The following modules currently declare empty `urlpatterns` and therefore expose no routes:

- `tuition`
- `student_services`
- `notifications`
- `online_exam`
- `scholarships`
- `tickets`
- `thesis`
- `counseling`
- `reports`
- `internship`

## Known product gaps and constraints

- The authoritative behavioral source is not stored in this repository. A local PDF was found under the user's Documents folder but contains only one page; an older LibreOffice backup workbook with the full requirements list was also found under the LibreOffice backup directory and inspected. Its source file has not been copied into the repository.
- `docs/SSOT.md` identifies missing dedicated concepts including waitlist/window, tuition account/installments/loan, generic administrative requests, meal reservation/dorm request, and audit/error logs.
- Existing nearby models must be reviewed before any new schema is introduced.
- The recovered workbook contains requirement descriptions and approval/deletion flags, but its age and backup location mean it must be confirmed as the current approved baseline before irreversible business-rule decisions. Use its explicit descriptions where they are unambiguous and flag conflicts/duplicates for reconciliation.
- Database and deployment limitations are tracked in `DATABASE_AUDIT.md` and `PROJECT_AUDIT.md`.

## Admin and tests

- Domain admin registrations: `apps/core/admin.py` (source of truth; inspect before modifying).
- Automated tests are distributed across feature modules and `apps/core` test files.
- Last verified full Django test run: 305 tests passed; JavaScript tests: 13 passed; frontend tests: 19 passed (see `PROJECT_AUDIT.md`).
